"""Exercise the running Docker service and save every test HTTP exchange."""

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4
from zoneinfo import ZoneInfo

TOKENS = {"A": "pw6-test-alpha", "B": "pw6-test-beta", "invalid": "wrong-test-token"}


class Verification:
    def __init__(self, base_url, evidence):
        self.base_url = base_url.rstrip("/")
        self.evidence = evidence
        self.results = []
        self.check = "Environment"

    def request(self, method, path, tenant=None, payload=None, *, expected):
        headers = {"Accept": "application/json"}
        if tenant is not None:
            headers["Authorization"] = f"Bearer {TOKENS[tenant]}"
        data = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(payload).encode("utf-8")

        request = Request(self.base_url + path, data=data, headers=headers, method=method)
        try:
            response = urlopen(request, timeout=120)
        except HTTPError as error:
            response = error
        with response:
            status = response.code
            raw = response.read().decode("utf-8")
            try:
                body = json.loads(raw) if raw else None
            except json.JSONDecodeError:
                body = raw
        exchange = {
            "check": self.check,
            "request": {"method": method, "url": request.full_url, "headers": headers, "body": payload},
            "expected_status": expected,
            "response": {"status": status, "body": body},
        }
        self.evidence.write(json.dumps(exchange, ensure_ascii=False) + "\n")
        self.evidence.flush()
        require(status == expected, f"{method} {path}: expected HTTP {expected}, got {status}")
        return body

    def send(self, tenant, message, expected=201):
        return self.request("POST", "/chat", tenant, {"message": message}, expected=expected)

    def history(self, tenant):
        return self.request("GET", "/conversations", tenant, expected=200)

    def plan(self, tenant):
        return self.request("GET", "/subscription", tenant, expected=200)

    def result(self, expected, actual):
        self.results.append((self.check, expected, actual))


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def verify(run):
    health = run.request("GET", "/health", expected=200)
    model = health["model"]
    for rejected in (None, "invalid"):
        run.request("GET", "/subscription", rejected, expected=401)

    plans = {tenant: run.plan(tenant) for tenant in ("A", "B")}
    starting_counts = {tenant: len(run.history(tenant)) for tenant in plans}
    for tenant, name, limit in (("A", "Free", 10), ("B", "Pro", 100)):
        plan = plans[tenant]
        require(
            (plan["tenant_id"], plan["plan"], plan["daily_limit"], plan["used"], plan["in_flight"])
            == (tenant, name, limit, 0, 0)
            and starting_counts[tenant] == 0,
            f"Tenant {tenant} must start with an empty test database and its configured plan",
        )
    run.result("API is reachable. Missing and invalid tokens receive HTTP 401.", "Health returned HTTP 200. Both requests returned HTTP 401.")

    run.check = "Normal use"
    records = {}
    prompts = {
        "A": "Give one short tip about writing readable Python code.",
        "B": "Write a short slogan for a city bicycle shop.",
    }
    for tenant, prompt in prompts.items():
        created = run.send(tenant, prompt)
        require(created["message"] == prompt and bool(created["response"].strip()), "Generated record is invalid")
        path = f"/conversations/{created['id']}"
        require(run.request("GET", path, tenant, expected=200) == created, "Record differs from the create response")
        require(run.history(tenant) == [created], "History must contain only the tenant's own record")
        plan = run.plan(tenant)
        require(plan["used"] == 1 and plan["remaining"] == plan["daily_limit"] - 1, "First request must consume one unit")
        records[tenant] = created
    run.result(
        "Both tenants generate, store and retrieve a model response on their own credentials.",
        f"Both received HTTP 201 and retrieved identical records with HTTP 200. Model: `{model}`. Each used one request.",
    )

    run.check = "Tenant isolation"
    b_record = records["B"]
    b_path = f"/conversations/{b_record['id']}"
    rejected_read = run.request("GET", b_path, "A", expected=404)
    rejected_delete = run.request("DELETE", b_path, "A", expected=404)
    missing = run.request("GET", f"/conversations/{uuid4()}", "A", expected=404)
    require(rejected_read == rejected_delete == missing == {"detail": "Conversation not found"}, "A learned something about B's record")
    require(run.history("A") == [records["A"]], "B's record appears in A's history")
    require(run.request("GET", b_path, "B", expected=200) == b_record, "B's record changed")
    require(run.history("B") == [b_record], "B's history changed")
    run.result(
        "A cannot read or delete B's record. B can still read the same record.",
        "A received the same HTTP 404 for the foreign record and an unknown ID. A's history contained only its own record. B received HTTP 200 with the original record intact.",
    )

    run.check = "Plan limit"
    for number in range(2, 11):
        run.send("A", f"Reply with the number {number} only.")
    before = run.history("A")
    a_plan = run.plan("A")
    require(len(before) == 10 and a_plan["used"] == 10 and a_plan["remaining"] == 0, "A did not reach exactly 10 resources")
    denied = run.send("A", "Reply with the number 11 only.", expected=429)
    require(denied == {"detail": "Daily request limit reached"}, "Unexpected quota response")
    require(run.history("A") == before and run.plan("A") == a_plan, "A's resources or usage changed after rejection")
    for number in range(2, 12):
        run.send("B", f"Reply with the number {number} only.")
    b_count = len(run.history("B"))
    b_plan = run.plan("B")
    require(b_count == 11 and b_plan["used"] == 11 and b_plan["remaining"] == 89, "B did not reach 11 resources under Pro")
    run.result(
        "A creates 10 records and receives HTTP 429 on attempt 11, with its count unchanged. B creates record 11 under Pro.",
        f"A kept {len(before)} records and used 10 of 10. B's eleventh request returned HTTP 201, giving {b_count} records and {b_plan['remaining']} remaining requests.",
    )

    run.check = "Owner deletion"
    for tenant, record in records.items():
        path = f"/conversations/{record['id']}"
        run.request("DELETE", path, tenant, expected=204)
        run.request("GET", path, tenant, expected=404)
        count = 9 if tenant == "A" else 10
        require(len(run.history(tenant)) == count, "Owner deletion removed the wrong number of records")
    require(run.plan("A")["used"] == 10 and run.plan("B")["used"] == 11, "Deleting history refunded a request")
    run.result(
        "Each tenant deletes its own record. The daily usage count stays the same.",
        "Both deletes returned HTTP 204. Both follow-up reads returned HTTP 404. Usage stayed at 10 for A and 11 for B.",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8086")
    parser.add_argument("--output", type=Path, default=Path("docs"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with (args.output / "http-evidence.jsonl").open("w", encoding="utf-8") as evidence:
        run = Verification(args.url, evidence)
        verify(run)

    timestamp = datetime.now(UTC).astimezone(ZoneInfo("Europe/Moscow")).strftime("%Y-%m-%d %H:%M %Z")
    summary = [
        "# Practical Work 6 test results",
        "",
        f"Completed {timestamp} against `{args.url}`.",
        "",
        "The [HTTP evidence](http-evidence.jsonl) records the request method, URL, test credentials, payload, expected status and actual response for every call.",
        "",
        "| Check | Expected | Actual | Result |",
        "| --- | --- | --- | --- |",
    ]
    summary.extend(f"| {name} | {expected} | {actual} | Pass |" for name, expected, actual in run.results)
    (args.output / "test-results.md").write_text("\n".join(summary) + "\n", encoding="utf-8")
    print(f"Passed {len(run.results)} checks. Evidence saved to {args.output}.")


if __name__ == "__main__":
    main()
