# Codebase Architecture Map

## Directory Structure
- `backend/` — FastAPI app, SQLite schema/seeding, Cloud Firestore Enterprise dual-write sync (`firebase_service.py`), pricing engine, UPI order/verify flow, QR tickets, notifications, and ML inference wrapper.
- `static/` — Single-page UI (`index.html`), Warm Limestone Folio stylesheet (`css/style.css`), and SPA client controller (`js/app.js`).
- `ml/` — Training scripts, vectorized NumPy neural nets, and serialized model JSON weights (`saved_models/`).
- `dataset/` — Seed CSV datasets for events, students, feedback, and historical attendance.
- `tests/` — FastAPI `TestClient` suite (`verify_app.py`).
- `design-system/` — Warm Limestone Folio + `Schibsted Grotesk` / `JetBrains Mono` visual specification (`MASTER.md`, `pages/analytics.md`).

## Key Backend Files
- `backend/app.py`: API entrypoint, Bearer token & SQLite session resolver (`resolve_session_user`), RBAC middleware (`check_faculty_admin_permission`), domain rules (`validate_email_domain_for_role`), Hybrid Google verification (`google_auth_config`, `inspect_google_account`, `issue_google_verification_challenge`, `google_auth`), admin account management (`list_admin_accounts`, `create_admin_managed_account`, `delete_admin_managed_account`), per-user ticket limit validation (`_validate_event_ticket_bounds`, `_attach_event_slot_metrics`), ID verification image upload/retrieval (`upload_registration_id_document`, `get_registration_id_document`), live roster/check-in/export endpoints (`get_registration_roster`, `mark_roster_attendance`, `export_registration_roster`), event/booking/analytics endpoints, and `no-store` HTML SPA serving.
- `backend/database.py`: SQLite schema initialization with WAL mode, `busy_timeout=15000`, `REGISTRATION_LOCK`, and `PRAGMA foreign_keys = ON` (`users`, `admins`, `staff`, `students`, `events` with `min_tickets_per_user`/`max_tickets_per_user`, `created_by`, `joined_by`, `registration_slots`, `id_documents`, `sessions`, `app_settings`, `google_verifications`, `upi_orders`, `payments`, `registrations`, `notifications`, `feedback`, `sus_evaluations`), CSV seeding, shared validation helpers (`resolve_user_college`, `validate_user_ticket_quantity`, `validate_uploaded_id_for_user`), ER entity/relationship sync & backfill helpers, persistent `get_or_create_auth_secret()`, and passwordless Google sentinel locking.
- `backend/export_service.py`: Zero-dependency vector PDF 1.4 (`generate_roster_pdf`) and OOXML Word `.docx` (`generate_roster_docx`) roster exporters.

## Key Frontend Flows (`static/index.html`, `static/js/app.js`)
- Auth modal (`#auth-modal`) with 3 portal tabs (`student`, `faculty`, `participant`), live identifier lookup (`/api/auth/check-user`), and `#google-verify-panel` for interactive Google verification (`handleGoogleSignIn`, `inspectGoogleEmail`, `completeGoogleVerifyPassword`, `submitGoogleVerifiedChallenge`, `handleGoogleGsiCredential`).
- Admin event configuration (`#ce-min-tickets`, `#ce-max-tickets`) and booking modal (`#booking-modal`) with min/max ticket clamping, College field (`#booking-college-input`), and role-specific ID document upload (`#booking-id-upload-section`, `configureBookingIdUploadForRole`, `uploadSelectedIdDocument`).
- Dedicated Faculty/Admin **Registrations & Attendance** tab (`#tab-registrations`) showing Name, Email, College, No. of Members, and live check-in state (`loadRegistrationRoster`, `toggleRosterAttendance`, `downloadRegistrationRoster`, `BroadcastChannel` + 3s auto-sync).
- Unified `24x24` Lucide SVG system (`uiIcon`), `Escape`-key modal dismissal (`initModalKeyboardClose`), async loading skeletons, and Chart.js analytics dashboard (`loadAnalytics`).
