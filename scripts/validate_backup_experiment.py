"""Verify the saved API evidence and calculate the experiment's RTO/RPO."""

import json
from datetime import datetime
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / "docs"


def read_json(path):
    return json.loads((DOCS / path).read_text(encoding="utf-8"))


before = [json.loads(line) for line in (DOCS / "backup-records-before.jsonl").read_text().splitlines()]
seven = read_json("backup-records-seven.json")
restored = read_json("after-restore-five.json")
empty = read_json("after-failure-empty.json")
post_write = read_json("after-recovery-write.json")
new_record = read_json("recovery-write.json")
stamp = (DOCS / "backup-stamp.txt").read_text().strip()
manifest = Path(__file__).resolve().parents[1] / "backups" / f"pw78-{stamp}.sqlite3.json"
snapshot = json.loads(manifest.read_text())["snapshot_time_utc"]
failure = (DOCS / "failure-start.txt").read_text().strip()
recovered = (DOCS / "recovery-verified-at.txt").read_text().strip()

before_ids = {item["id"] for item in before}
restored_by_id = {item["id"]: item for item in restored}
pre_failure_ids = {item["id"] for item in seven}
assert len(before) == 5 and len(seven) == 7
assert len(restored) == 5 and set(restored_by_id) == before_ids
assert all(restored_by_id[item["id"]] == item for item in before)
assert empty == []
assert pre_failure_ids - before_ids == {item["id"] for item in seven if "Post-backup" in item["message"]}
assert new_record["id"] in {item["id"] for item in post_write}
assert len(post_write) == 6

parse = lambda value: datetime.fromisoformat(value.replace("Z", "+00:00"))
rto = parse(recovered) - parse(failure)
rpo = parse(failure) - parse(snapshot)
print(f"Evidence verified: 5 original, 7 before failure, empty after loss, 5 restored, 2 lost, new write/read passed")
print(f"Snapshot UTC: {snapshot}")
print(f"Failure UTC: {failure}")
print(f"Recovery read/write verified UTC: {recovered}")
print(f"Measured RTO: {rto.total_seconds():.3f} seconds")
print(f"Measured RPO window: {rpo.total_seconds():.3f} seconds; records lost: 2")
