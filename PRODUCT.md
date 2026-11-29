# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

- **Students (KLS VDIT):** Browse campus technical workshops, hackathons, seminars, cultural fests, and coding contests; reserve seats or pay tiered fees via UPI; retrieve verifiable QR entrance passes; rate completed events; and submit System Usability Scale (SUS) evaluations.
- **Faculty Coordinators & Administrators (CS&E / AI & ML):** Manage events and dynamic pricing/group-discount rules, run camera or manual QR check-in at venue doors, broadcast department-targeted notifications, simulate event turnout and catering capacity using historical models, and review registration and sentiment analytics.
- **External Participants:** Register via open email access for public events, reserve passes, and check in at campus venues.

## Product Purpose

KLS VDIT Campus Events centralizes college event discovery, seat registration, QR ticket check-in, and coordinator turnout planning for the Department of Computer Science & Engineering (KLS Vishwanathrao Deshpande Institute of Technology, Haliyal). Success means attendees can complete sign-in and pass retrieval frictionlessly while faculty retain strict role-based control over administrative, analytics, and gate operations.

## Positioning

Combines student event passes and door QR check-in with role-gated institutional portals (`@klsvdit.edu.in` domain validation for campus faculty/students vs. open guest access), dynamic group-tier UPI checkout, and campus-calibrated turnout/feedback tooling in one system.

## Operating Context

- **Primary use:** Academic showcase and campus evaluation demo running locally over FastAPI + SQLite (`http://127.0.0.1:8000/`).
- **Demo workflows:** Quick demo credentials in the sign-in modal, simulated UPI QR payment confirmation, Google OAuth demo provisioning, neural turnout/sentiment evaluators, and the built-in SUS questionnaire remain intentionally visible and accessible for evaluation.
- **Landing & pre-auth flow:** Unauthenticated visitors view the public landing hero and sample pass/schedule preview while all 6 main workspace tabs (`Dashboard`, `Events`, `Tickets`, `Admin`, `Turnout Simulator`, `Analytics`) stay hidden and server-guarded until authenticated.

## Capabilities and Constraints

- **Preserved tab architecture:** Keep all 6 role-gated workspace tabs (`dashboard`, `explore`, `tickets`, `admin`, `predictor`, `analytics`), existing DOM IDs (`#preauth-gate`, `#auth-modal`, `#main-nav-bar`, `#main-content`, modal/form IDs), and API routes (`/api/auth/*`, `/api/events/*`, `/api/pricing/*`, `/api/payments/upi/*`, `/api/ai/*`, `/api/analytics/*`, `/api/system/sus*`) intact.
- **RBAC rules:** `Dashboard`, `Admin`, `Turnout Simulator`, and `Analytics` are strictly restricted to `faculty` and `admin` roles both on the client and via FastAPI `HTTP 403` enforcement; unauthenticated API identity must resolve cleanly to `GUEST`.
- **Frontend stack:** Single-page HTML ([static/index.html](static/index.html)), CSS ([static/css/style.css](static/css/style.css)), vanilla JS ([static/js/app.js](static/js/app.js)), Tailwind CSS CDN, Chart.js, and `html5-qrcode`.

## Brand Commitments

- **Identity:** KLS VDIT — Department of Computer Science & Engineering, Haliyal (VTU Scheme 2022).
- **Seeded reality:** Event listings and pass previews use authentic campus events and venues from [dataset/events_dataset.csv](dataset/events_dataset.csv) (`Sir MV Seminar Hall`, `Main Auditorium`, `Central Computing Center`, `Sports Complex Ground`).

## Evidence on Hand

- Seeded campus dataset files under `dataset/` (`events_dataset.csv`, `students_dataset.csv`, `student_feedback_dataset.csv`).
- Automated end-to-end backend/RBAC verification script at [tests/verify_app.py](tests/verify_app.py) (`28` checks).
- No marketing testimonials, external production usage metrics, or live payment settlement exist; simulated/demo features are presented honestly as campus demo tools.

## Product Principles

1. **Preserve task completion and role separation:** Students and faculty see only the tools matching their permissions, with clear recovery when restricted paths are accessed.
2. **Use real campus artifacts:** Show concrete pass IDs, hall names, capacities, and schedule rows from seeded project data rather than filler numbers.
3. **Consistent, scannable density in workspace views:** Forms, ticket cards, and coordinator tables share predictable controls, typography, and surface contrast.
4. **Honest demo mechanics:** Quick demo accounts, simulated UPI handshakes, and academic evaluation tools (SUS, neural regressor) work end-to-end without cluttering first-run navigation.

## Accessibility & Inclusion

- Target WCAG AA text/control contrast, valid `<img>` sources/alt text, sequential heading hierarchy (`h1` -> `h2` -> `h3` -> `h4`), keyboard-accessible controls with visible focus rings, and `prefers-reduced-motion` support.
