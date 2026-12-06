# Chrono RAT

**Chrono Remote Administration Toolkit** — a transparent, consent-based Android device-management app.

This repository's canonical implementation is `android/` + `server/`. The older `cart3r-admin-starter/` directory is retained as historical prototype material and is not part of the build.

## Included in this test build

- Owner-initiated Android enrollment using a server-configured enrollment code.
- Random per-device credentials; only SHA-256 hashes are stored by the server.
- Manual, user-triggered health check-ins (device model, label and battery percentage).
- Authenticated administrator device registry and device revocation.
- Local disconnect control in the Android app.
- No hidden services, stealth, persistence, screen/audio capture, message access, location collection, file browsing, or arbitrary command execution.

## 1. Deploy the API

Use Python 3.11+ on a trusted host with HTTPS. From `server/`:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export CHRONO_ADMIN_KEY='use-a-long-random-admin-secret'
export CHRONO_ENROLLMENT_CODE='set-a-separate-enrollment-code'
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Set both environment variables in your hosting provider. Do not commit real secrets. Put the service behind HTTPS before enrolling a phone. The app refuses non-HTTPS URLs.

Health check: `GET /health`.

## 2. Build and install Android

Open `android/` in Android Studio, or build with Gradle 8.9+ and Android SDK 35:

```bash
gradle -p android assembleDebug
```

APK output: `android/app/build/outputs/apk/debug/app-debug.apk`.

Install the APK, enter your HTTPS API URL, device label and enrollment code, then tap **Enroll this device**. Check-ins are manual: tap **Send health check-in** when you want to send the battery reading.

## 3. Administrator API

Send the configured admin key in `X-Chrono-Admin-Key`.

- `GET /api/v1/admin/devices` — list enrolled devices.
- `POST /api/v1/admin/devices/{device_id}/revoke` — revoke a device credential.

Example:

```bash
curl -H "X-Chrono-Admin-Key: $CHRONO_ADMIN_KEY" \
  https://YOUR_API_HOST/api/v1/admin/devices
```

Revocation invalidates the device token immediately. Local disconnect removes the credential from that phone but does not delete the server-side record; use the administrator revoke endpoint for that.

## Security notes

- Use HTTPS only; never expose an unencrypted development server to the internet.
- Keep admin and enrollment secrets separate, long, and private.
- Use persistent storage for SQLite or replace it with a managed database before production.
- Configure rate limiting, backups, monitoring, secret rotation and a reverse proxy before real deployments.
- This is a test release, not a production security certification.

## Automated build

GitHub Actions builds the debug APK and runs API tests on pushes and pull requests. Download the APK from the workflow run's **Artifacts** section.
