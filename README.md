# AI Assistant Cloud · Practical Work 6

Multi-tenant HTTP API for generating text with Ollama and storing conversation history. Company Alpha (A) and Company Beta (B) use the same FastAPI service and keep separate records and daily usage counters in SQLite.

| Tenant | Organisation | Plan | Daily requests | Test bearer token |
| --- | --- | --- | ---: | --- |
| A | Company Alpha | Free | 10 | `pw6-test-alpha` |
| B | Company Beta | Pro | 100 | `pw6-test-beta` |

These credentials are for the local classroom demo. The Compose service publishes its API on loopback.

## Build and run locally

Install Docker with Docker Compose and Ollama. With Docker Desktop running, start Ollama on the host (open the Ollama app or run `ollama serve` in another terminal). Then run these commands from the repository root.

```sh
ollama pull llama3.2
docker compose up --build -d
curl --fail http://127.0.0.1:8086/health
```

Open Swagger UI at [localhost:8086/docs](http://127.0.0.1:8086/docs). Use **Authorize** and enter either test token. The health endpoint checks that the API is running. The first chat request can take longer while Ollama loads the model.

Compose expects Ollama at `http://host.docker.internal:11434` by default. On Linux, make Ollama listen on an address reachable from the Docker bridge, or set `OLLAMA_URL` to an Ollama endpoint reachable from the container. Keep Ollama reachable only from trusted local networks. The model can be changed with `OLLAMA_MODEL`, and the API port with `API_PORT`.

## Initialise test data

On startup the API creates its schema and seeds A and B with empty histories and zero usage on a new volume. Restarting retains records and usage. Requests in the next section create the first sample records.

To run the acceptance script on a fresh database while preserving the default demo, use a separate Compose project name and port. Choose a new project name for each independent run.

```sh
API_PORT=8087 docker compose -p pw6-verification up --build -d
curl --fail http://127.0.0.1:8087/health
python3 scripts/verify.py --url http://127.0.0.1:8087 --output /tmp/pw6-verification
API_PORT=8087 docker compose -p pw6-verification down
```

The verification script requires Python 3.11 or newer and writes Markdown results and raw HTTP exchanges to the chosen directory.

## Requests as each tenant

```sh
BASE=http://127.0.0.1:8086
TOKEN_A=pw6-test-alpha
TOKEN_B=pw6-test-beta

curl -i "$BASE/chat" \
  -H "Authorization: Bearer $TOKEN_A" -H "Content-Type: application/json" \
  -d '{"message":"Give one tip for writing readable Python code."}'

curl -i "$BASE/chat" \
  -H "Authorization: Bearer $TOKEN_B" -H "Content-Type: application/json" \
  -d '{"message":"Write a slogan for a city bicycle shop."}'

curl -i "$BASE/conversations" -H "Authorization: Bearer $TOKEN_A"
curl -i "$BASE/conversations" -H "Authorization: Bearer $TOKEN_B"
curl -i "$BASE/subscription" -H "Authorization: Bearer $TOKEN_A"
curl -i "$BASE/subscription" -H "Authorization: Bearer $TOKEN_B"

# Replace this placeholder with the id returned by B's POST /chat.
B_ID='paste-B-record-id-here'
curl -i "$BASE/conversations/$B_ID" -H "Authorization: Bearer $TOKEN_B"
curl -i "$BASE/conversations/$B_ID" -H "Authorization: Bearer $TOKEN_A"
curl -i -X DELETE "$BASE/conversations/$B_ID" -H "Authorization: Bearer $TOKEN_A"
curl -i "$BASE/conversations/$B_ID" -H "Authorization: Bearer $TOKEN_B"
curl -i -X DELETE "$BASE/conversations/$B_ID" -H "Authorization: Bearer $TOKEN_B"
```

| Endpoint | Result |
| --- | --- |
| `POST /chat` | `201` with the generated response and stored record. `429` when the daily allowance is exhausted. `502` on upstream generation failure. |
| `GET /conversations` | `200` with the authenticated tenant's history. |
| `GET /conversations/{id}` | `200` with the requested record or `404` for a missing or foreign record. |
| `DELETE /conversations/{id}` | `204` for an owned record or `404` for a missing or foreign record. |
| `GET /subscription` | `200` with the tenant's plan, used requests, pending requests, remaining allowance and next reset. |

All five operations return `401` on a missing or invalid bearer token. The server looks up the tenant by the hash of the verified token and scopes conversation queries to that tenant. The request body accepts only a message.

## Design brief and implementation changes

The original Practical Work 5 report is included in [docs/practical-work-5.docx](docs/practical-work-5.docx). Its introduction uses the names BRBRBR and RBRBRB. This implementation uses Company Alpha and Company Beta, as named in the workflow and acceptance checks.

- The API key is sent as a bearer token. Startup seeds two fixed test tenants and stores the token digests in SQLite.
- The API and SQLite run in Docker with a named data volume. The local Ollama runtime serves `llama3.2` on the host. See the [Ollama generation endpoint](https://docs.ollama.com/api/generate).
- Quota is reserved in a short SQLite write transaction before generation. A successful response stores the conversation and increments usage in one transaction. Failures release the reservation, and abandoned reservations expire automatically for quota purposes.
- Allowances reset at midnight UTC. Each request uses the UTC day on which its reservation was created. Deleting a conversation leaves its consumed request in daily usage.
- The quota check fills A from zero, rejects its eleventh request and verifies that B can create eleven records. The isolation check also attempts deletion with A's credentials and verifies that B's response is identical afterward.

## Verification evidence

- [Expected and actual test results](docs/test-results.md)
- [Recorded HTTP requests and responses](docs/http-evidence.jsonl)
