# AI Assistant Cloud · Practical Work 6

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

If a port is already in use, set a free port in `.env` and use that port in your browser and API requests. View container logs with `docker compose -p pw6-demo --profile ui logs -f api web`. If chat returns `502`, check that Ollama is running, that `ollama list` shows the configured model, and that the API container can reach `OLLAMA_URL`.

```sh
docker compose -p pw6-demo --profile ui down
```

The named SQLite volume retains conversation history and usage counters for the next run.

## Practical Works 7–8: Backup and recovery

The API database is `/data/assistant.sqlite3` in the Compose named volume. The reproducible local Docker experiment, SQLite Online Backup/restore commands, evidence capture steps, and RTO/RPO analysis are in [docs/backup-recovery.md](docs/backup-recovery.md). It uses a separate Compose project and writes snapshots under `backups/`, outside the data volume. `OLLAMA_MOCK=true` enables deterministic local responses for this exercise.

The completed run's [pre-failure seven-record response](docs/backup-records-seven.json), [empty response after volume loss](docs/after-failure-empty.json), [five restored records](docs/after-restore-five.json), and [new write/read response](docs/after-recovery-write.json) are saved as API evidence. Measured RTO was 45.956 seconds; the snapshot-to-failure interval was 28.944 seconds, with two post-snapshot records lost.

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
