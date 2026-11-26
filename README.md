# CLEARWAY MVP v0.3 — Telegram + GitHub Pages + Android

## Included
- Telegram bot launch button (aiogram webhook integrated with FastAPI).
- Static Telegram Mini App/PWA for GitHub Pages with Bosh sahifa, Xarita, Tarix and Profil navigation.
- Registration form collects full name, phone number and email; API validates formats and enforces unique phone/email.
- Incident history is associated with the registered profile ID.
- OpenStreetMap/Leaflet map displays active incidents with available GPS coordinates.
- FastAPI backend and SQLite database.
- Incident registration with GPS/time/unique ID.
- Evidence categories: 45-second general video, wheel marks, debris, four vehicle sides, close-up damage, driver statement.
- Client-side checklist and IndexedDB offline upload queue.
- 15-minute countdown started by a user after evidence collection, server-stored deadline, and acknowledgement.
- Nearby active incident warnings based on opt-in browser GPS and 5 km radius.
- Admin page (`admin.html`) for incident list/details, protected by `ADMIN_TOKEN`.
- Termux helper script and Dockerfile.

## Safety/legal limitations
CLEARWAY is an evidence-capture and driver-warning aid. It does not replace YPX, emergency services, insurers, or official procedures. For injury, fire, danger, or serious damage, call emergency services/YPX immediately. Do not delay help to collect evidence.

The 15-minute timer is a reminder only, not a legal deadline or authorization to move a vehicle. Move vehicles only when safe and consistent with YPX instructions and applicable law. The app does not automatically report violations or issue fines.

The MVP does not yet send Telegram push alerts to all nearby drivers. It provides nearby warnings when a user opens the app and grants GPS permission. Automated push notifications need opt-in Telegram chat registration, a reliable location-sharing policy, bot delivery and abuse controls. No government/YPX integration is present.

Browser recording duration cannot be reliably attested by this MVP. The UI provides a 45-second evidence requirement/checklist; verify recording duration manually. Uploaded media is not cryptographically sealed and is not legally certified. No guarantee of tamper-proof evidence.

Admin page is a starter panel. Use HTTPS, strong random admin token, authentication hardening, audit logs and restricted network access before public use. Current CORS is permissive for MVP and must be restricted to your deployed frontend domain before production.

## Local run
For local development, the API can run without a bot token. Telegram webhooks require a public HTTPS URL; they cannot deliver updates to `localhost`.
```bash
cd backend
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# Android/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Set BOT_TOKEN, WEBAPP_URL, ADMIN_TOKEN
uvicorn app.main:app --host 0.0.0.0 --port 8000
```
In another terminal, from `backend/`:
```bash
python -m app.bot
```
Frontend local preview:
```bash
python -m http.server 8080 --directory frontend
```
Set `frontend/config.js` `API_BASE` to your public HTTPS backend address.

## GitHub Pages
Publish the contents of `frontend/` to GitHub Pages. Main interface is `index.html`; admin panel is `admin.html`. GitHub Pages hosts static files only; it cannot run FastAPI, Telegram bot, or SQLite.

## Telegram bot on Render (webhook)
Create the bot using @BotFather. In Render environment variables set:
- `BOT_TOKEN`: token from @BotFather.
- `WEBAPP_URL`: public HTTPS GitHub Pages URL of the Mini App.
- `WEBHOOK_SECRET`: a random secret with at least 32 characters (letters, digits, `_`, `-`).
- `ADMIN_TOKEN`: a separate long random secret.

Render automatically provides `RENDER_EXTERNAL_URL`; FastAPI registers the Telegram webhook at `/telegram/webhook` during startup. The endpoint validates Telegram's `X-Telegram-Bot-Api-Secret-Token` header. Do not run `python -m app.bot` alongside this deployment; polling and webhook must not be used simultaneously for the same bot token.

Render Free may sleep after inactivity. A Telegram webhook request can trigger a cold start, but the first reply may be delayed and Telegram may retry delivery. This is not an always-on guarantee.

## Android server later (Termux)
Install Termux from official F-Droid/GitHub distribution. Then:
```bash
pkg update && pkg upgrade
pkg install python git
```
Copy project to phone, install backend requirements, configure `.env`, run API and bot in separate Termux sessions. Keep device powered, disable battery optimization for Termux and back up `backend/data/` and `backend/storage/`.

Mobile networks may use CGNAT; a phone may not accept inbound connections directly. Use a reputable HTTPS tunnel or domain/reverse proxy with access controls. Never expose the raw development server directly. Android is suitable for development/pilot only; production requires reliable hosting, monitoring, backups and storage.

## Registration and account limitations
The current registration endpoint stores a name, phone and email and associates submitted incidents with a generated profile ID. Phone/email OTP verification, password or Telegram initData authentication, and server-enforced per-user authorization are not implemented yet. Treat this as a controlled pilot build, not a public production account system; do not store sensitive personal information until authentication and privacy controls are completed.

## API
- `POST /api/users/register`
- `GET /api/users/{user_id}/incidents`
- `GET /health`
- `POST /api/incidents`
- `GET /api/incidents/active`
- `GET /api/incidents/{id}`
- `POST /api/incidents/{id}/evidence`
- `POST /api/incidents/{id}/participants`
- `POST /api/incidents/{id}/timer/start`
- `POST /api/incidents/{id}/timer/acknowledge`
- `GET /api/warnings/nearby?lat=...&lon=...&radius_km=5`
- `GET /api/admin/incidents` (X-Admin-Token)
- `GET /api/admin/incidents/{id}` (X-Admin-Token)
- `GET /api/admin/evidence/{evidence_id}` (X-Admin-Token)

## Before real launch
Implement Telegram Mini App initData verification, per-user authorization, Telegram location opt-in and nearby push delivery, rate limiting, file type/content validation, malware scanning, secure evidence hashing/signing, encrypted backups, retention policy, audit trail, HTTPS, restricted CORS and legal review.


## Render Free storage warning
This v0.3 build uses local SQLite and local evidence files. On Render Free, local filesystem data is ephemeral and can be lost on restart, redeploy or instance replacement. Use test data only until persistent database and object storage are configured.
