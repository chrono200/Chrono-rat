from __future__ import annotations

import hashlib
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, HTTPException, status
from pydantic import BaseModel, Field

APP_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.getenv("CHRONO_DATABASE", str(APP_DIR.parent / "chrono.db")))
ADMIN_KEY = os.getenv("CHRONO_ADMIN_KEY", "")
ENROLLMENT_CODE = os.getenv("CHRONO_ENROLLMENT_CODE", "")

app = FastAPI(
    title="Chrono RAT API",
    version="0.1.0",
    description="Consent-based Android device enrollment and health check-ins.",
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


@contextmanager
def database() -> Iterator[sqlite3.Connection]:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    try:
        yield connection
        connection.commit()
    finally:
        connection.close()


def initialize() -> None:
    with database() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS devices (
                id TEXT PRIMARY KEY,
                label TEXT NOT NULL,
                model TEXT NOT NULL,
                token_hash TEXT NOT NULL UNIQUE,
                enrolled_at TEXT NOT NULL,
                last_seen TEXT,
                battery_percent INTEGER,
                revoked INTEGER NOT NULL DEFAULT 0
            )
        """)


@app.on_event("startup")
def on_startup() -> None:
    initialize()


class EnrollmentRequest(BaseModel):
    enrollment_code: str = Field(min_length=1, max_length=128)
    label: str = Field(min_length=1, max_length=80)
    model: str = Field(min_length=1, max_length=120)


class HeartbeatRequest(BaseModel):
    battery_percent: int = Field(ge=0, le=100)


def require_admin(x_chrono_admin_key: str = Header(default="")) -> None:
    if not ADMIN_KEY:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Administrator authentication is not configured.",
        )
    if not secrets.compare_digest(x_chrono_admin_key, ADMIN_KEY):
        raise HTTPException(status_code=401, detail="Invalid administrator credential.")


def require_device(x_chrono_device_token: str = Header(default="")) -> sqlite3.Row:
    if not x_chrono_device_token:
        raise HTTPException(status_code=401, detail="Device token required.")
    with database() as db:
        row = db.execute(
            "SELECT * FROM devices WHERE token_hash = ? AND revoked = 0",
            (token_hash(x_chrono_device_token),),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=401, detail="Device credential invalid or revoked.")
    return row


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "chrono-rat-api", "version": "0.1.0"}


@app.post("/api/v1/devices/enroll", status_code=201)
def enroll(payload: EnrollmentRequest) -> dict[str, str]:
    """Enroll only after explicit owner action and a configured one-time/shared enrollment code."""
    if not ENROLLMENT_CODE:
        raise HTTPException(status_code=503, detail="Device enrollment is not configured.")
    if not secrets.compare_digest(payload.enrollment_code, ENROLLMENT_CODE):
        raise HTTPException(status_code=403, detail="Invalid enrollment code.")
    device_id = str(uuid4())
    token = secrets.token_urlsafe(32)
    with database() as db:
        db.execute(
            """INSERT INTO devices
               (id, label, model, token_hash, enrolled_at, last_seen)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (device_id, payload.label.strip(), payload.model.strip(),
             token_hash(token), utc_now(), utc_now()),
        )
    # The plaintext token is returned once and is never stored by the server.
    return {"device_id": device_id, "device_token": token}


@app.post("/api/v1/devices/heartbeat")
def heartbeat(
    payload: HeartbeatRequest,
    device: sqlite3.Row = Depends(require_device),
) -> dict[str, str]:
    with database() as db:
        db.execute(
            "UPDATE devices SET last_seen = ?, battery_percent = ? WHERE id = ?",
            (utc_now(), payload.battery_percent, device["id"]),
        )
    return {"status": "accepted", "device_id": device["id"]}


@app.get("/api/v1/admin/devices", dependencies=[Depends(require_admin)])
def list_devices() -> list[dict[str, object]]:
    with database() as db:
        rows = db.execute(
            """SELECT id, label, model, enrolled_at, last_seen,
                      battery_percent, revoked
               FROM devices ORDER BY enrolled_at DESC"""
        ).fetchall()
    return [dict(row) for row in rows]


@app.post(
    "/api/v1/admin/devices/{device_id}/revoke",
    dependencies=[Depends(require_admin)],
)
def revoke_device(device_id: str) -> dict[str, str]:
    with database() as db:
        cursor = db.execute(
            "UPDATE devices SET revoked = 1 WHERE id = ?",
            (device_id,),
        )
    if cursor.rowcount == 0:
        raise HTTPException(status_code=404, detail="Device not found.")
    return {"status": "revoked", "device_id": device_id}
