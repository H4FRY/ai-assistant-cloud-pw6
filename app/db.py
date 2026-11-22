import os
import sqlite3
from contextlib import closing, contextmanager
from hashlib import sha256
from pathlib import Path

DB_PATH = Path(os.getenv("DB_PATH", "data/assistant.sqlite3"))
TEST_TENANTS = (
    ("A", "Company Alpha", "Free", 10, "pw6-test-alpha"),
    ("B", "Company Beta", "Pro", 100, "pw6-test-beta"),
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS tenants (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    plan TEXT NOT NULL,
    daily_limit INTEGER NOT NULL CHECK (daily_limit > 0),
    token_hash TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    message TEXT NOT NULL,
    response TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS conversations_by_tenant
    ON conversations(tenant_id, created_at DESC, id DESC);

CREATE TABLE IF NOT EXISTS daily_usage (
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    day TEXT NOT NULL,
    used INTEGER NOT NULL CHECK (used >= 0),
    PRIMARY KEY (tenant_id, day)
);
CREATE TABLE IF NOT EXISTS reservations (
    id TEXT PRIMARY KEY,
    tenant_id TEXT NOT NULL REFERENCES tenants(id),
    day TEXT NOT NULL,
    expires_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS reservations_by_tenant_day
    ON reservations(tenant_id, day);
"""


def token_digest(token: str) -> str:
    return sha256(token.encode("utf-8")).hexdigest()


def connect() -> sqlite3.Connection:
    db = sqlite3.connect(DB_PATH, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


@contextmanager
def transaction():
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        yield db


def initialize() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with closing(connect()) as db:
        db.execute("PRAGMA journal_mode = WAL")
        db.executescript(SCHEMA)
    with transaction() as db:
        db.executemany(
            "INSERT INTO tenants VALUES (?, ?, ?, ?, ?) ON CONFLICT(id) DO NOTHING",
            [
                (tenant_id, name, plan, daily_limit, token_digest(token))
                for tenant_id, name, plan, daily_limit, token in TEST_TENANTS
            ],
        )


def usage(db: sqlite3.Connection, tenant_id: str, day: str, now: float):
    used = db.execute(
        "SELECT used FROM daily_usage WHERE tenant_id = ? AND day = ?",
        (tenant_id, day),
    ).fetchone()
    reserved = db.execute(
        """SELECT COUNT(*) FROM reservations
           WHERE tenant_id = ? AND day = ? AND expires_at > ?""",
        (tenant_id, day, now),
    ).fetchone()[0]
    return used["used"] if used else 0, reserved
