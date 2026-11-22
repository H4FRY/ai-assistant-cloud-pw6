from contextlib import asynccontextmanager, closing
from datetime import UTC, datetime, time, timedelta
from sqlite3 import Row
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field

from app import ollama
from app.db import connect, initialize, token_digest, transaction, usage

RECORD_COLUMNS = "id, message, response, created_at"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    initialize()
    yield


app = FastAPI(title="AI Assistant Cloud", version="1.0.0", lifespan=lifespan)
bearer = HTTPBearer(auto_error=False)


def authenticate(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
):
    if credentials:
        with closing(connect()) as db:
            tenant = db.execute(
                "SELECT id, name, plan, daily_limit FROM tenants WHERE token_hash = ?",
                (token_digest(credentials.credentials),),
            ).fetchone()
        if tenant:
            return tenant
    raise HTTPException(
        status_code=401,
        detail="Invalid or missing API token",
        headers={"WWW-Authenticate": "Bearer"},
    )


Tenant = Annotated[Row, Depends(authenticate)]


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    message: str = Field(min_length=1, max_length=4000)


class Conversation(BaseModel):
    id: UUID
    message: str
    response: str
    created_at: datetime


class Subscription(BaseModel):
    tenant_id: str
    name: str
    plan: str
    daily_limit: int
    used: int
    in_flight: int
    remaining: int
    resets_at: datetime


def next_midnight(now: datetime) -> datetime:
    return datetime.combine(now.date() + timedelta(days=1), time.min, tzinfo=UTC)


@app.get("/health")
def health():
    return {"status": "ok", "model": ollama.MODEL}


@app.get("/subscription", response_model=Subscription)
def subscription(tenant: Tenant):
    now = datetime.now(UTC)
    with closing(connect()) as db, db:
        db.execute("BEGIN")
        used, reserved = usage(db, tenant["id"], now.date().isoformat(), now.timestamp())
    return {
        "tenant_id": tenant["id"],
        "name": tenant["name"],
        "plan": tenant["plan"],
        "daily_limit": tenant["daily_limit"],
        "used": used,
        "in_flight": reserved,
        "remaining": tenant["daily_limit"] - used - reserved,
        "resets_at": next_midnight(now),
    }


@app.post("/chat", status_code=201, response_model=Conversation)
def chat(payload: ChatRequest, tenant: Tenant):
    record_id = str(uuid4())
    tenant_id = tenant["id"]
    with transaction() as db:
        now = datetime.now(UTC)
        day = now.date().isoformat()
        db.execute("DELETE FROM reservations WHERE expires_at <= ?", (now.timestamp(),))
        used, reserved = usage(db, tenant_id, day, now.timestamp())
        if used + reserved >= tenant["daily_limit"]:
            raise HTTPException(status_code=429, detail="Daily request limit reached")
        db.execute(
            "INSERT INTO reservations VALUES (?, ?, ?, ?)",
            (record_id, tenant_id, day, now.timestamp() + ollama.TIMEOUT + 30),
        )

    try:
        answer = ollama.generate(payload.message)
        completed = datetime.now(UTC)
        with transaction() as db:
            reservation = db.execute(
                "DELETE FROM reservations WHERE id = ? AND tenant_id = ? AND expires_at > ?",
                (record_id, tenant_id, datetime.now(UTC).timestamp()),
            )
            if not reservation.rowcount:
                raise HTTPException(status_code=503, detail="Request reservation expired")
            db.execute(
                "INSERT INTO conversations VALUES (?, ?, ?, ?, ?)",
                (record_id, tenant_id, payload.message, answer, completed.isoformat()),
            )
            db.execute(
                """INSERT INTO daily_usage VALUES (?, ?, 1)
                   ON CONFLICT(tenant_id, day) DO UPDATE SET used = used + 1""",
                (tenant_id, day),
            )
    except Exception as exc:
        with transaction() as db:
            db.execute(
                "DELETE FROM reservations WHERE id = ? AND tenant_id = ?",
                (record_id, tenant_id),
            )
        if isinstance(exc, ollama.GenerationError):
            raise HTTPException(status_code=502, detail="AI generation failed") from exc
        raise

    return {
        "id": record_id,
        "message": payload.message,
        "response": answer,
        "created_at": completed,
    }


@app.get("/conversations", response_model=list[Conversation])
def list_conversations(tenant: Tenant):
    with closing(connect()) as db:
        records = db.execute(
            f"SELECT {RECORD_COLUMNS} FROM conversations WHERE tenant_id = ? "
            "ORDER BY created_at DESC, id DESC",
            (tenant["id"],),
        ).fetchall()
    return [dict(record) for record in records]


@app.get("/conversations/{record_id}", response_model=Conversation)
def get_conversation(record_id: UUID, tenant: Tenant):
    with closing(connect()) as db:
        record = db.execute(
            f"SELECT {RECORD_COLUMNS} FROM conversations WHERE id = ? AND tenant_id = ?",
            (str(record_id), tenant["id"]),
        ).fetchone()
    if record is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return dict(record)


@app.delete("/conversations/{record_id}", status_code=204)
def delete_conversation(record_id: UUID, tenant: Tenant):
    with transaction() as db:
        result = db.execute(
            "DELETE FROM conversations WHERE id = ? AND tenant_id = ?",
            (str(record_id), tenant["id"]),
        )
        if not result.rowcount:
            raise HTTPException(status_code=404, detail="Conversation not found")
    return Response(status_code=204)
