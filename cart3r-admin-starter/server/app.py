import os, secrets, sqlite3, json, time, hashlib
from contextlib import contextmanager
from typing import Literal
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

DB = os.getenv("CARTER_DB", "carter.db")
ADMIN_TOKEN = os.getenv("CARTER_ADMIN_TOKEN", "")
ENROLLMENT_CODE = os.getenv("CARTER_ENROLLMENT_CODE", "")
if not ADMIN_TOKEN or not ENROLLMENT_CODE:
    raise RuntimeError("Set CARTER_ADMIN_TOKEN and CARTER_ENROLLMENT_CODE before startup")

app = FastAPI(title="CART3R Android Admin API", version="0.1.0")

@contextmanager
def db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()

def init_db():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS devices(
          id TEXT PRIMARY KEY, name TEXT NOT NULL, model TEXT NOT NULL,
          token_hash TEXT NOT NULL, created_at INTEGER NOT NULL,
          last_seen INTEGER, telemetry_json TEXT
        );
        CREATE TABLE IF NOT EXISTS tasks(
          id TEXT PRIMARY KEY, device_id TEXT NOT NULL, kind TEXT NOT NULL,
          payload_json TEXT NOT NULL, status TEXT NOT NULL,
          created_at INTEGER NOT NULL, result_json TEXT,
          FOREIGN KEY(device_id) REFERENCES devices(id)
        );
        CREATE TABLE IF NOT EXISTS audit(
          id INTEGER PRIMARY KEY AUTOINCREMENT, actor TEXT NOT NULL,
          action TEXT NOT NULL, device_id TEXT, created_at INTEGER NOT NULL
        );
        """)
init_db()

def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()

def device_auth(authorization: str | None):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Device bearer token required")
    token = authorization[7:]
    with db() as c:
        row = c.execute("SELECT id FROM devices WHERE token_hash=?", (digest(token),)).fetchone()
    if not row:
        raise HTTPException(401, "Invalid or revoked device token")
    return row["id"]

def admin_auth(authorization: str | None):
    supplied = authorization.removeprefix("Bearer ") if authorization else ""
    if not secrets.compare_digest(supplied, ADMIN_TOKEN):
        raise HTTPException(403, "Admin authorization required")

class Enroll(BaseModel):
    enrollment_code: str
    device_name: str = Field(min_length=1, max_length=80)
    model: str = Field(min_length=1, max_length=120)

class Telemetry(BaseModel):
    battery_percent: int = Field(ge=0, le=100)
    charging: bool
    android_version: str = Field(max_length=40)
    app_version: str = Field(max_length=40)

class QueueTask(BaseModel):
    kind: Literal["refresh_status", "show_notice"]
    message: str | None = Field(default=None, max_length=180)

class TaskResult(BaseModel):
    status: Literal["completed", "rejected", "failed"]
    detail: str = Field(default="", max_length=300)

@app.get("/health")
def health():
    return {"status": "ok", "service": "carter-admin-api"}

@app.post("/v1/enroll")
def enroll(body: Enroll):
    if not secrets.compare_digest(body.enrollment_code, ENROLLMENT_CODE):
        raise HTTPException(403, "Invalid enrollment code")
    device_id = secrets.token_urlsafe(12)
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    with db() as c:
        c.execute(
            "INSERT INTO devices(id,name,model,token_hash,created_at) VALUES(?,?,?,?,?)",
            (device_id, body.device_name.strip(), body.model.strip(), digest(token), now)
        )
        c.execute("INSERT INTO audit(actor,action,device_id,created_at) VALUES(?,?,?,?)",
                  ("device", "enrolled", device_id, now))
    return {"device_id": device_id, "device_token": token}

@app.post("/v1/heartbeat")
def heartbeat(body: Telemetry, authorization: str | None = Header(default=None)):
    device_id = device_auth(authorization)
    now = int(time.time())
    with db() as c:
        c.execute("UPDATE devices SET last_seen=?, telemetry_json=? WHERE id=?",
                  (now, body.model_dump_json(), device_id))
    return {"accepted": True, "server_time": now}

@app.get("/v1/tasks")
def get_tasks(authorization: str | None = Header(default=None)):
    device_id = device_auth(authorization)
    with db() as c:
        rows = c.execute(
            "SELECT id,kind,payload_json FROM tasks WHERE device_id=? AND status='queued' ORDER BY created_at LIMIT 10",
            (device_id,)
        ).fetchall()
        for row in rows:
            c.execute("UPDATE tasks SET status='delivered' WHERE id=?", (row["id"],))
    return [{"id": r["id"], "kind": r["kind"], "payload": json.loads(r["payload_json"])} for r in rows]

@app.post("/v1/tasks/{task_id}/result")
def task_result(task_id: str, body: TaskResult, authorization: str | None = Header(default=None)):
    device_id = device_auth(authorization)
    with db() as c:
        cur = c.execute(
            "UPDATE tasks SET status=?,result_json=? WHERE id=? AND device_id=? AND status='delivered'",
            (body.status, body.model_dump_json(), task_id, device_id)
        )
        if cur.rowcount != 1:
            raise HTTPException(404, "Task not found or no longer active")
    return {"accepted": True}

@app.get("/v1/admin/devices")
def list_devices(authorization: str | None = Header(default=None)):
    admin_auth(authorization)
    with db() as c:
        rows = c.execute(
            "SELECT id,name,model,created_at,last_seen,telemetry_json FROM devices ORDER BY created_at DESC"
        ).fetchall()
    return [dict(r) for r in rows]

@app.post("/v1/admin/devices/{device_id}/tasks")
def queue_task(device_id: str, body: QueueTask, authorization: str | None = Header(default=None)):
    admin_auth(authorization)
    if body.kind == "show_notice" and not body.message:
        raise HTTPException(400, "show_notice requires a message")
    task_id = secrets.token_urlsafe(12)
    payload = {"message": body.message} if body.kind == "show_notice" else {}
    now = int(time.time())
    with db() as c:
        if not c.execute("SELECT 1 FROM devices WHERE id=?", (device_id,)).fetchone():
            raise HTTPException(404, "Device not found")
        c.execute("INSERT INTO tasks(id,device_id,kind,payload_json,status,created_at) VALUES(?,?,?,?,?,?)",
                  (task_id, device_id, body.kind, json.dumps(payload), "queued", now))
        c.execute("INSERT INTO audit(actor,action,device_id,created_at) VALUES(?,?,?,?)",
                  ("admin", f"queued:{body.kind}", device_id, now))
    return {"task_id": task_id, "status": "queued"}

@app.delete("/v1/admin/devices/{device_id}")
def revoke_device(device_id: str, authorization: str | None = Header(default=None)):
    admin_auth(authorization)
    with db() as c:
        cur = c.execute("DELETE FROM devices WHERE id=?", (device_id,))
        c.execute("DELETE FROM tasks WHERE device_id=?", (device_id,))
        c.execute("INSERT INTO audit(actor,action,device_id,created_at) VALUES(?,?,?,?)",
                  ("admin", "device_revoked", device_id, int(time.time())))
    if cur.rowcount != 1:
        raise HTTPException(404, "Device not found")
    return {"revoked": True}
