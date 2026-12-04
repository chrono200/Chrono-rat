# Chrono RAT

**Chrono Remote Administration Toolkit** — a consent-based Android device-management project.

Chrono RAT is designed for devices whose owners knowingly install the app and explicitly enroll them. The initial release provides device enrollment, authenticated health check-ins, an administrator device registry, and revocation.

## Security and scope

This project is **not** a covert remote-access trojan. It does not hide itself, persist secretly, capture screens, record audio, read messages, collect location, browse personal files, or execute arbitrary shell commands.

- Enrollment is initiated by the device owner in the visible Android app.
- The app displays the configured server URL and enrollment action.
- Device credentials are random, stored as hashes on the server, and sent only over HTTPS in production.
- Administrators authenticate with a separately configured API key.
- Device access can be revoked.
- Only explicitly implemented, allowlisted management operations may be added in future releases.

## Architecture

- **Android:** Kotlin, Jetpack Compose, AndroidX.
- **Backend:** Python 3.11+, FastAPI, SQLite.
- **Transport:** HTTPS in production; localhost HTTP is suitable only for development.

## Repository layout

```
android/       Android application
server/        FastAPI service
```

## Run the server

```bash
cd server
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export CHRONO_ADMIN_KEY='replace-with-a-long-random-secret'
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

The API documentation is available at `/docs` while the server is running. Do not expose the development server directly to the internet. Put it behind a properly configured HTTPS reverse proxy and firewall.

## Android setup

Open the `android/` directory in Android Studio. Set the server URL in `android/app/build.gradle.kts` under `BuildConfig.API_BASE_URL`. Use an HTTPS URL for deployed environments. Build and install the app, review the displayed server address, and tap **Enroll this device** to register.

## API overview

- `POST /api/v1/devices/enroll` — create an owner-initiated enrollment.
- `POST /api/v1/devices/heartbeat` — authenticated device check-in.
- `GET /api/v1/admin/devices` — list enrolled devices (admin key required).
- `POST /api/v1/admin/devices/{device_id}/revoke` — revoke a device (admin key required).

## Configuration

- `CHRONO_ADMIN_KEY`: required administrator secret.
- `CHRONO_DATABASE`: optional SQLite path (default: `chrono.db`).

## Development status

Initial foundation: consent-based enrollment, hashed device tokens, heartbeat, admin listing, and revocation. This is a starter implementation, not a production security certification. Add TLS, secret rotation, rate limiting, backups, audit logging, and deployment hardening before real-world use.

## License

MIT
