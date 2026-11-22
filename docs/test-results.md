# Practical Work 6 test results

Completed 2026-11-23 00:20 MSK against `http://127.0.0.1:8086`.

The API ran in Docker container `pythonproject32-api-1` from locally built image `pythonproject32-api:latest` (image ID `2305c48caffa`). Ollama ran on the macOS host.

The [HTTP evidence](http-evidence.jsonl) records the request method, URL, test credentials, payload, expected status and actual response for every call.

| Check | Expected | Actual | Result |
| --- | --- | --- | --- |
| Environment | API is reachable. Missing and invalid tokens receive HTTP 401. | Health returned HTTP 200. Both requests returned HTTP 401. | Pass |
| Normal use | Both tenants generate, store and retrieve a model response on their own credentials. | Both received HTTP 201 and retrieved identical records with HTTP 200. Model: `llama3.2`. Each used one request. | Pass |
| Tenant isolation | A cannot read or delete B's record. B can still read the same record. | A received the same HTTP 404 for the foreign record and an unknown ID. A's history contained only its own record. B received HTTP 200 with the original record intact. | Pass |
| Plan limit | A creates 10 records and receives HTTP 429 on attempt 11, with its count unchanged. B creates record 11 under Pro. | A kept 10 records and used 10 of 10. B's eleventh request returned HTTP 201, giving 11 records and 89 remaining requests. | Pass |
| Owner deletion | Each tenant deletes its own record. The daily usage count stays the same. | Both deletes returned HTTP 204. Both follow-up reads returned HTTP 404. Usage stayed at 10 for A and 11 for B. | Pass |
