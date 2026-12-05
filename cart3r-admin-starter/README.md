# CART3R Android Admin Starter (Consent-Based)

Standalone reference scaffold generated for the CART3R build session. This is a transparent device-management prototype, not a covert RAT.

The Android app is visible and user-enrolled. It reports basic diagnostics only after the user presses the check-in button. It has no hidden persistence, shell execution, camera/microphone access, SMS access, keylogging, stealth, or arbitrary file extraction.

## Architecture
- Android: Kotlin + Jetpack Compose
- Control plane: Python FastAPI + SQLite
- Transport: HTTPS in production; per-device bearer tokens
- Admin operations: authenticated device inventory and allowlisted task queue
- Consent: explicit enrollment and local disconnect

## Run the server
Python 3.10+:

```bash
cd server
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export CARTER_ADMIN_TOKEN='replace-with-a-long-random-admin-secret'
export CARTER_ENROLLMENT_CODE='replace-with-a-one-time-enrollment-secret'
uvicorn app:app --host 127.0.0.1 --port 8000
```

Keep the service bound to localhost behind a TLS reverse proxy. Do not expose the development server directly to the public internet. The shared enrollment code is bootstrap-only; production should use expiring, one-time enrollment codes.

## API
- `POST /v1/enroll` — exchange enrollment code for a device token
- `POST /v1/heartbeat` — submit user-triggered diagnostics
- `GET /v1/tasks` — fetch allowlisted tasks
- `POST /v1/tasks/{task_id}/result` — acknowledge a task
- `GET /v1/admin/devices` — list enrolled devices
- `POST /v1/admin/devices/{device_id}/tasks` — queue an allowlisted task
- `DELETE /v1/admin/devices/{device_id}` — revoke a device

## Android
Open `android/` in Android Studio. Configure `BASE_URL` in `MainActivity.kt` with your HTTPS endpoint. Enroll only a device you own or are explicitly authorized to manage.

This starter does not implement background monitoring or task polling in the Android UI yet. The task API is a server-side scaffold and must not be represented as a working remote-control feature until a visible, consent-based client flow is implemented and tested.

## Production hardening
Add expiring enrollment codes, token rotation/revocation, admin MFA/RBAC, rate limits, protected audit logs, data-retention controls, backups, and deployment tests before real-world use.
