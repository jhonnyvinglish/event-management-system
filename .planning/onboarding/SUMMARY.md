# Onboarding Summary

- **Project:** KLS VDIT Event Management System (`c:\Users\vedan\event-management-system`)
- **Primary Docs Created:**
  - `.planning/PROJECT.md`
  - `.planning/codebase/ARCHITECTURE.md`
- **Verification Command:** `python tests/verify_app.py` (all `41` checks run against FastAPI `TestClient` + SQLite DB + Firestore dual-write mock)
- **Syntax & UI Audits:**
  - `node --check static/js/app.js`
  - `python -m py_compile backend/database.py backend/pricing_engine.py backend/upi_service.py backend/export_service.py backend/app.py tests/verify_app.py`
  - `impeccable detect --json static/index.html static/css/style.css`
- **Runtime Notes:**
  - Local dev server runs on `http://127.0.0.1:8000` via `python -m uvicorn backend.app:app --host 127.0.0.1 --port 8000`.
  - Optional environment variables in `.env`: `GOOGLE_CLIENT_ID` (enables live Google Identity Services ID-token verification), `SMTP_HOST`/`SMTP_PORT`/`SMTP_USER`/`SMTP_PASSWORD`/`SMTP_FROM` (enables SMTP delivery of OTP verification codes instead of local sandbox display), and `AUTH_SECRET_KEY`.
