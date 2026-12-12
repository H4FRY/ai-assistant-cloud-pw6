# AI Assistant Cloud · Practical Works 6–8

AI Assistant Cloud is a multi-tenant SaaS demo for two test organisations. The React interface provides AI chat, conversation history, and daily usage information. FastAPI identifies each tenant from its bearer token, enforces the tenant's request limit, and stores its history in SQLite. Ollama generates responses locally with `llama3.2`.

## Quick start

Install Docker with Docker Compose and Ollama. On macOS and Windows, you can use Docker Desktop. [Install Docker Compose](https://docs.docker.com/compose/install/) · [Download Ollama](https://ollama.com/download)

1. Start Docker and Ollama. Open the Ollama app or run `ollama serve` in a separate terminal if the server is not already running.
2. Run these commands from the project root, where `compose.yaml` is located.

   ```sh
   ollama pull llama3.2
   docker compose -p pw6-demo --profile ui up --build -d
   docker compose -p pw6-demo --profile ui ps
   ```

3. Open the [React interface on port 8085](http://127.0.0.1:8085/) or [Swagger UI on port 8086](http://127.0.0.1:8086/docs). The [API health endpoint](http://127.0.0.1:8086/health) confirms that the API is running.

Compose builds the API and React images from source. Nginx forwards browser requests to FastAPI. The first chat request may take longer while Ollama loads the model. For frontend development with Vite, see the [frontend README](frontend/README.md).

### Connecting Ollama on Linux

The API container connects to Ollama at `http://host.docker.internal:11434` by default. With Docker Engine on Linux, set `OLLAMA_HOST` so Ollama listens on an interface the container can reach. If Ollama runs as a systemd service, set the variable in the service configuration and restart it. If Ollama listens at a different address, set `OLLAMA_URL` for Compose. [Ollama network configuration](https://docs.ollama.com/faq#how-can-i-expose-ollama-on-my-network)

### Configuration and shutdown

To override the defaults, create a `.env` file next to `compose.yaml`.

| Variable | Default |
| --- | --- |
| `FRONTEND_PORT` | `8085` |
| `API_PORT` | `8086` |
| `OLLAMA_URL` | `http://host.docker.internal:11434` |
| `OLLAMA_MODEL` | `llama3.2` |
| `OLLAMA_MOCK` | `false` |

If a port is already in use, set a free port in `.env` and use that port in your browser and API requests. View container logs with `docker compose -p pw6-demo --profile ui logs -f api web`. If chat returns `502`, check that Ollama is running, that `ollama list` shows the configured model, and that the API container can reach `OLLAMA_URL`.

```sh
docker compose -p pw6-demo --profile ui down
```

The named SQLite volume retains conversation history and usage counters for the next run.

## Practical Works 7–8: Backup and recovery

This section reproduces the local Docker experiment completed on 12 December 2026. The API stores conversations, tenant information, usage counters, and request reservations in SQLite at `/data/assistant.sqlite3`. Compose mounts the named volume `pw78-report_data` at `/data`. There is no separate file store. The backup script uses SQLite's Online Backup API and writes the database copy and its JSON timestamp manifest to `backups/` on the host. This directory is mounted as `/backups` in the API container and is separate from the working data volume.

The recorded run contained **five Alpha conversations at the snapshot**, followed by **one more Alpha conversation and two Beta conversations**. There were eight records before the simulated failure. Restoring the snapshot recovered five records and lost the three created later. The assignment's example calls for seven records and two later records. This README reports the observed eight and three so that the steps match the saved API evidence.

### Start the isolated project and local model

Run the commands from the repository root in one shell. Ports `8087` and `8088` keep this project separate from the Practical Work 6 demo. Ollama runs in a separate container on the same Docker network. A fresh project starts with empty Alpha and Beta histories.

```bash
mkdir -p backups
export API_PORT=8087 FRONTEND_PORT=8088
export OLLAMA_MOCK=false OLLAMA_MODEL=llama3.2
export OLLAMA_URL=http://pw78-report-ollama:11434

docker compose -p pw78-report --profile ui up --build -d
docker run -d --name pw78-report-ollama \
  --network pw78-report_default \
  -v pw78-report-models:/root/.ollama \
  ollama/ollama
docker exec pw78-report-ollama ollama pull llama3.2
docker exec pw78-report-ollama ollama list
```

During the recorded run, a DNS proxy returned a non-public address for the model download. In that environment, the pull succeeded with `docker exec pw78-report-ollama ollama pull --insecure llama3.2`. Open the [report-run interface](http://127.0.0.1:8088/) and use the [report-run API](http://127.0.0.1:8087/docs). The first model response may take longer while Ollama loads it.

### Practical Work 7: Create the backup

Create five distinct conversations in the Alpha account through the interface or `POST /chat`. Save their IDs, messages, and responses before taking the snapshot:

```bash
curl -fsS http://127.0.0.1:8087/conversations \
  -H 'Authorization: Bearer pw6-test-alpha' > docs/pw7-five.json
```

Create a consistent SQLite backup and keep its filename for restoration:

```bash
BACKUP="pw78-report-$(date -u +%Y%m%dT%H%M%SZ).sqlite3"
printf '%s\n' "$BACKUP" > docs/pw7-backup-name.txt
docker compose -p pw78-report exec -T api \
  python scripts/storage.py backup "/backups/$BACKUP"
ls -lh "backups/$BACKUP" "backups/$BACKUP.json"
cat "backups/$BACKUP.json"
```

The recorded backup is [pw78-report-20261212T150147Z.sqlite3](backups/pw78-report-20261212T150147Z.sqlite3), with a [manifest](backups/pw78-report-20261212T150147Z.sqlite3.json) giving the snapshot time **2026-12-12 15:01:47.967076 UTC**. After the backup, create one more Alpha record and two Beta records. Each tenant sees only its own history. Save both API responses and count them together:

| Phase | Tenant | Record ID | Message |
| --- | --- | --- | --- |
| Before backup | Alpha | `30dd6b41-1aa2-48c5-9375-c94214aecd18` | `как твои дела` |
| Before backup | Alpha | `dba7c293-ce9a-46bb-89a8-1a729ca21744` | `в чем смысл жизни` |
| Before backup | Alpha | `6a27ec89-22ae-464a-be25-64bf08e8911e` | `что делаешь` |
| Before backup | Alpha | `2a7c221f-8e7e-43d8-abb8-d543ffef11c4` | `причем тут я` |
| Before backup | Alpha | `69e56070-c1e9-424f-8349-d04fc132c6ae` | `фу фу` |
| After backup | Alpha | `6876d98b-758c-45eb-8cbc-e76fe459f098` | `как твои дела` |
| After backup | Beta | `9db25b42-b169-49a5-85fd-c30338df8eb9` | `как твои дела` |
| After backup | Beta | `fb0a2b9b-2cdd-46d9-b5af-281ed796614c` | `что да как` |

The saved [five-record API response](docs/pw7-five.json) contains the original Alpha records and their generated responses.

```bash
curl -fsS http://127.0.0.1:8087/conversations \
  -H 'Authorization: Bearer pw6-test-alpha' > docs/pw8-before-alpha.json
curl -fsS http://127.0.0.1:8087/conversations \
  -H 'Authorization: Bearer pw6-test-beta' > docs/pw8-before-beta.json
python3 -c 'import json; a=json.load(open("docs/pw8-before-alpha.json")); b=json.load(open("docs/pw8-before-beta.json")); print("Alpha:",len(a),"Beta:",len(b),"Total:",len(a)+len(b))'
```

The recorded output was **Alpha 6, Beta 2, total 8**. The [Alpha records](docs/pw8-before-alpha.json) and [Beta records](docs/pw8-before-beta.json) include IDs, messages, responses, and creation times.

### Practical Work 8: Simulate loss and restore

Check that `backups/$BACKUP` exists before removing the working volume. Record the failure start immediately before stopping the project. The Ollama container must be disconnected from the Compose network so that `down -v` can remove the network and the working data volume. The model volume `pw78-report-models` is separate.

```bash
BACKUP=$(cat docs/pw7-backup-name.txt)
ls -lh "backups/$BACKUP" "backups/$BACKUP.json"
python3 -c 'from datetime import datetime,timezone; print(datetime.now(timezone.utc).isoformat())' \
  | tee docs/pw8-failure-start.txt
docker network disconnect pw78-report_default pw78-report-ollama
docker compose -p pw78-report --profile ui down -v
docker compose -p pw78-report --profile ui up -d
docker network connect pw78-report_default pw78-report-ollama
curl -fsS --retry 20 --retry-all-errors --retry-delay 1 \
  http://127.0.0.1:8087/health
```

The new volume is empty. Query both histories to demonstrate that the previous records are unavailable:

```bash
curl -fsS http://127.0.0.1:8087/conversations \
  -H 'Authorization: Bearer pw6-test-alpha' | tee docs/pw8-empty-alpha.json
curl -fsS http://127.0.0.1:8087/conversations \
  -H 'Authorization: Bearer pw6-test-beta' | tee docs/pw8-empty-beta.json
```

Both recorded responses were `[]` for [Alpha](docs/pw8-empty-alpha.json) and [Beta](docs/pw8-empty-beta.json). Stop the API, restore the saved SQLite file into the clean volume, and start the API again:

```bash
docker compose -p pw78-report stop api
docker compose -p pw78-report run --rm --no-deps api \
  python scripts/storage.py restore "/backups/$BACKUP"
docker compose -p pw78-report --profile ui up -d api
curl -fsS --retry 20 --retry-all-errors --retry-delay 1 \
  http://127.0.0.1:8087/health
```

The restore command checks `PRAGMA integrity_check` and prints `integrity_check=ok` before installing the database file. Save both restored histories and compare each original ID, message, and response with the snapshot. The recorded results are [five Alpha records](docs/pw8-restored-alpha.json) and an [empty Beta history](docs/pw8-restored-beta.json):

```bash
curl -fsS http://127.0.0.1:8087/conversations \
  -H 'Authorization: Bearer pw6-test-alpha' > docs/pw8-restored-alpha.json
curl -fsS http://127.0.0.1:8087/conversations \
  -H 'Authorization: Bearer pw6-test-beta' > docs/pw8-restored-beta.json
python3 - <<'PY'
import json
import sqlite3
from pathlib import Path

backup = Path('docs/pw7-backup-name.txt').read_text().strip()
before = json.loads(Path('docs/pw8-before-alpha.json').read_text())
before += json.loads(Path('docs/pw8-before-beta.json').read_text())
alpha = json.loads(Path('docs/pw8-restored-alpha.json').read_text())
beta = json.loads(Path('docs/pw8-restored-beta.json').read_text())
with sqlite3.connect(Path('backups') / backup) as db:
    snapshot = {row[0]: (row[1], row[2]) for row in db.execute(
        'SELECT id, message, response FROM conversations')}
assert len(snapshot) == len(alpha) == 5 and len(beta) == 0
assert all(snapshot[row['id']] == (row['message'], row['response']) for row in alpha)
lost = {row['id'] for row in before} - {row['id'] for row in alpha}
print('Restored:', len(alpha), 'Lost:', len(lost))
PY
```

Verify that the recovered service can accept and read a new Beta record. Record the recovery completion time only after the returned record matches the creation response:

```bash
curl -fsS -o docs/pw8-new-created.json -w 'Create HTTP %{http_code}\n' \
  http://127.0.0.1:8087/chat \
  -H 'Authorization: Bearer pw6-test-beta' \
  -H 'Content-Type: application/json' \
  -d '{"message":"Recovery write check: what is 2 + 2?"}'
NEW_ID=$(python3 -c 'import json; print(json.load(open("docs/pw8-new-created.json"))["id"])')
curl -fsS -o docs/pw8-new-read.json -w 'Read HTTP %{http_code}\n' \
  "http://127.0.0.1:8087/conversations/$NEW_ID" \
  -H 'Authorization: Bearer pw6-test-beta'
python3 -c 'import json; a=json.load(open("docs/pw8-new-created.json")); b=json.load(open("docs/pw8-new-read.json")); assert a==b; print("Read/write verified:",b["id"])'
python3 -c 'from datetime import datetime,timezone; print(datetime.now(timezone.utc).isoformat())' \
  | tee docs/pw8-recovered-at.txt
```

The recorded [creation response](docs/pw8-new-created.json) and [read response](docs/pw8-new-read.json) have the same ID and content. The experiment used `9e757a6b-d509-4f57-9013-52596b0030fd` as the new record ID.

### Results and RTO/RPO

| Measure | Recorded value | Proposed target | Result |
| --- | --- | --- | --- |
| Snapshot time | 2026-12-12 15:01:47.967076 UTC | — | Saved in backup manifest |
| Failure start | 2026-12-12 15:12:18.911470 UTC | — | Saved before volume removal |
| Read and write verified | 2026-12-12 15:23:41.711171 UTC | — | New record created and read |
| Records before failure | 8: 6 Alpha, 2 Beta | Assignment scenario: 7 | Actual count reported |
| Records recovered | 5 Alpha, 0 Beta | 5 original records | IDs and content match snapshot |
| Records lost | 3: 1 Alpha, 2 Beta | Assignment scenario: 2 | All were created after snapshot |
| Recovery time (measured RTO) | 11 min 22.799701 s | 15 min | Met |
| Potential data loss window (measured RPO) | 10 min 30.944394 s | 24 h | Met |

RTO is measured from the recorded failure start to the successful read/write verification. The potential loss window is measured from the snapshot timestamp to the failure start. The snapshot contains exactly five conversations because it was created after those five Alpha records and before the three later writes. More frequent backups reduce the maximum time span of possible data loss; the number of lost records depends on how many writes occur between snapshots. The [report document](CC_PZ78_Cheshev_N4251c_revised.docx) includes screenshots of the procedure and results.

## Test accounts

On startup with a fresh volume, the API creates the database and both test accounts. Each account starts with an empty history and its full daily allowance. These tokens are for the local demo.

| Tenant | Organisation | Plan | Requests per day | Bearer token |
| --- | --- | --- | ---: | --- |
| A | Company Alpha | Free | 10 | `pw6-test-alpha` |
| B | Company Beta | Pro | 100 | `pw6-test-beta` |

In React, select **Alpha** or **Beta** in the sidebar and send a message. In Swagger UI, select **Authorize** and enter the token. Daily allowances reset at **00:00 UTC**. Deleting a record keeps its request counted towards the daily allowance.

## API requests

The examples use Bash or Zsh. If you change `API_PORT`, update `BASE`.

```sh
BASE=http://127.0.0.1:8086
TOKEN_A=pw6-test-alpha
TOKEN_B=pw6-test-beta

curl -i "$BASE/chat" \
  -H "Authorization: Bearer $TOKEN_A" -H "Content-Type: application/json" \
  -d '{"message":"Give one tip for writing readable Python code."}'

curl -i "$BASE/chat" \
  -H "Authorization: Bearer $TOKEN_B" -H "Content-Type: application/json" \
  -d '{"message":"Write a short slogan for a city bicycle shop."}'

curl -i "$BASE/conversations" -H "Authorization: Bearer $TOKEN_A"
curl -i "$BASE/conversations" -H "Authorization: Bearer $TOKEN_B"
curl -i "$BASE/subscription" -H "Authorization: Bearer $TOKEN_A"
curl -i "$BASE/subscription" -H "Authorization: Bearer $TOKEN_B"
```

Copy the `id` from B's chat response into `B_ID`. B receives `200`, A receives `404`, and B's follow-up request returns the original record.

```sh
B_ID='paste-B-record-id-here'
curl -i "$BASE/conversations/$B_ID" -H "Authorization: Bearer $TOKEN_B"
curl -i "$BASE/conversations/$B_ID" -H "Authorization: Bearer $TOKEN_A"
curl -i "$BASE/conversations/$B_ID" -H "Authorization: Bearer $TOKEN_B"
```

To demonstrate the same check in React, open a record as **Beta**, copy its ID, and paste it into the access check panel. Run the check as Beta, then switch to **Alpha** and check the same ID.

| Endpoint | Response |
| --- | --- |
| `POST /chat` | `201` with the saved record and model response, `429` when the daily allowance is exhausted, or `502` if generation fails. |
| `GET /conversations` | Conversation history for the authenticated tenant. |
| `GET /conversations/{id}` | The requested record or `404` if it is missing or belongs to another tenant. |
| `DELETE /conversations/{id}` | `204` after deleting an owned record or `404` if it is missing or belongs to another tenant. |
| `GET /subscription` | The current plan, usage, remaining allowance, and next reset time. |

These endpoints return `401` for a missing or invalid token. The server looks up the tenant by the token's hash and uses the resulting tenant ID for all history operations.

## Acceptance tests

The verification script checks the main workflow for both tenants, tenant isolation, and daily limit enforcement. Run it against an empty database. The commands below start a separate Compose project on port `8087` with its own database and quotas. The script requires Bash, Python 3.11 or later, and system time zone data. On Windows, you can run it in WSL with Docker access.

```bash
CHECK_PROJECT="pw6-check-$(date +%s)"
API_PORT=8087 docker compose -p "$CHECK_PROJECT" up --build -d api

curl --fail --retry 10 --retry-all-errors http://127.0.0.1:8087/health
python3 scripts/verify.py --url http://127.0.0.1:8087 --output "/tmp/$CHECK_PROJECT"

API_PORT=8087 docker compose -p "$CHECK_PROJECT" down
```

The script writes expected and actual outcomes to `test-results.md` and records the HTTP requests and responses in `http-evidence.jsonl`.

- [Docker test results](docs/test-results.md)
- [Evidence from 55 HTTP exchanges](docs/http-evidence.jsonl)
