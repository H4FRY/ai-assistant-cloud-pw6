"""Create and restore a consistent SQLite backup for the Docker demo."""

import argparse
import json
import os
import shutil
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

DB = Path(os.environ.get("DB_PATH", "/data/assistant.sqlite3"))


def backup(destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC)
    with sqlite3.connect(DB) as source, sqlite3.connect(destination) as target:
        source.backup(target)
    manifest = {
        "snapshot_time_utc": stamp.isoformat(),
        "database": DB.name,
        "backup_file": destination.name,
    }
    destination.with_suffix(destination.suffix + ".json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(manifest))


def restore(source: Path) -> None:
    if not source.is_file():
        raise SystemExit(f"Backup not found: {source}")
    DB.parent.mkdir(parents=True, exist_ok=True)
    temporary = DB.with_suffix(DB.suffix + ".restore")
    shutil.copy2(source, temporary)
    with sqlite3.connect(temporary) as db:
        result = db.execute("PRAGMA integrity_check").fetchone()[0]
        if result != "ok":
            temporary.unlink(missing_ok=True)
            raise SystemExit(f"Backup integrity check failed: {result}")
    os.replace(temporary, DB)
    print(f"Restored {source} to {DB}; integrity_check=ok")


parser = argparse.ArgumentParser(description=__doc__)
commands = parser.add_subparsers(dest="command", required=True)
backup_parser = commands.add_parser("backup")
backup_parser.add_argument("destination", type=Path)
restore_parser = commands.add_parser("restore")
restore_parser.add_argument("source", type=Path)
args = parser.parse_args()
if args.command == "backup":
    backup(args.destination)
else:
    restore(args.source)
