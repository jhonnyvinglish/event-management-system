"""
Comprehensive Automated Verification Script for KLS VDIT Event Management System
Tests all endpoints, neural network inferences, and authentication flows.
"""

import os
import sys
import uuid
import time
import io
import zipfile
import xml.etree.ElementTree as ET
import zlib
import struct
from datetime import datetime, timedelta

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from fastapi.testclient import TestClient
from backend.app import app
from backend.database import get_connection

client = TestClient(app)


def _make_sample_png_bytes(doc_type: str = "college_id") -> bytes:
    """Create a realistic sample ID card PNG payload matching `doc_type` for ID verification tests."""
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new("RGB", (760, 460), (245, 245, 240))
    draw = ImageDraw.Draw(img)
    try:
        f_lg = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 26)
        f_sm = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 22)
    except Exception:
        f_lg = f_sm = ImageFont.load_default()
    dtype = (doc_type or "college_id").lower()
    if dtype == "aadhaar":
        draw.text((40, 30), "GOVERNMENT OF INDIA", font=f_lg, fill=(0, 0, 0))
        draw.text((40, 80), "Unique Identification Authority of India", font=f_sm, fill=(180, 40, 20))
        draw.text((40, 150), "Name: Test Participant", font=f_sm, fill=(0, 0, 0))
        draw.text((40, 200), "DOB: 12/05/2004  Male", font=f_sm, fill=(0, 0, 0))
        draw.text((40, 260), "4321 8765 1098", font=f_lg, fill=(0, 0, 0))
    elif dtype == "pan":
        draw.text((40, 30), "INCOME TAX DEPARTMENT  GOVT. OF INDIA", font=f_lg, fill=(10, 40, 110))
        draw.text((40, 85), "Permanent Account Number Card", font=f_sm, fill=(0, 0, 0))
        draw.text((40, 160), "ABCDE1234F", font=f_lg, fill=(0, 0, 0))
    elif dtype == "govt_id":
        draw.text((40, 30), "ELECTION COMMISSION OF INDIA", font=f_lg, fill=(10, 40, 110))
        draw.text((40, 85), "ELECTOR PHOTO IDENTITY CARD", font=f_sm, fill=(0, 0, 0))
        draw.text((40, 160), "ABC1234567  DOB: 10/04/2001", font=f_sm, fill=(0, 0, 0))
    else:
        draw.text((30, 30), "KLS VDIT HALIYAL", font=f_lg, fill=(20, 30, 80))
        draw.text((30, 80), "STUDENT IDENTITY CARD", font=f_lg, fill=(160, 20, 20))
        draw.text((30, 150), "Name: Test Student", font=f_sm, fill=(0, 0, 0))
        draw.text((30, 200), "USN: 2VD24CI059  Department: CSE", font=f_sm, fill=(0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


SAMPLE_PNG_BYTES = _make_sample_png_bytes("college_id")


def upload_test_id(
    auth_headers: dict,
    doc_type: str = "college_id",
    filename: str = "id_card.png",
    is_other_member: bool = False,
) -> str:
    """Upload a valid sample ID PNG via /api/registrations/upload-id and return doc_id."""
    form_data = {"doc_type": doc_type}
    if is_other_member:
        form_data["isOtherMember"] = "true"
        form_data["member_index"] = "2"
    res = client.post(
        "/api/registrations/upload-id",
        data=form_data,
        files={"file": (filename, _make_sample_png_bytes(doc_type), "image/png")},
        headers=auth_headers,
    )
    assert res.status_code == 200, f"ID upload failed ({doc_type}): {res.text}"
    return res.json()["doc_id"]

def run_tests():
    print("=" * 70)
    print("RUNNING AUTOMATED VERIFICATION TESTS")
    print("KLS VDIT CSE(AI & ML) - EVENT MANAGEMENT SYSTEM")
    print("=" * 70)

    # 1. Real-time User Signup
    random_usn = f"2VD24AI{uuid.uuid4().hex[:4].upper()}"
    signup_payload = {
        "name": "Test Student",
        "usn": random_usn,
        "email": f"test_{random_usn.lower()}@klsvdit.edu.in",
        "password": "mypassword123",
        "department": "AI & ML",
        "year": 2,
        "role": "student",
        "interests": "Python;AI;Web Dev"
    }
    res = client.post("/api/auth/signup", json=signup_payload)
    assert res.status_code == 200, f"Signup failed: {res.text}"
    signup_data = res.json()
    assert signup_data["success"] is True
    student_token = signup_data["token"]
    print(f"[PASS] 1. Dynamic User Signup: Successfully registered {signup_payload['name']} ({random_usn})")

    # 2. Real-time User Login
    login_payload = {
        "identifier": random_usn,
        "password": "mypassword123"
    }
    res = client.post("/api/auth/login", json=login_payload)
    assert res.status_code == 200, f"Login failed: {res.text}"
    login_data = res.json()
    assert login_data["success"] is True
    student_token = login_data["token"]
    print(f"[PASS] 2. User Authentication Login: Session token issued: {student_token[:12]}...")

    # 3. Authenticated Session Info
    headers = {"Authorization": f"Bearer {student_token}"}
    res = client.get("/api/auth/me", headers=headers)
    assert res.status_code == 200
    user_me = res.json()
    assert user_me["usn"] == random_usn
    print(f"[PASS] 3. Token Verification (/api/auth/me): Validated identity for {user_me['name']}")

    # 4. List Events with Lifecycle Priority Ordering (Ongoing -> Newer Upcoming -> Completed at bottom)
    res = client.get("/api/events", headers=headers)
    assert res.status_code == 200
    events = res.json()
    assert len(events) > 0, "No events returned"
    status_tiers = {"ongoing": 0, "upcoming": 1, "completed": 2}
    observed_tiers = [status_tiers.get((e.get("status") or "Upcoming").lower(), 1) for e in events]
    assert observed_tiers == sorted(observed_tiers), f"Events not sorted by Ongoing -> Upcoming -> Completed: {[(e['event_id'], e['status']) for e in events]}"
    for tier_val in (0, 1, 2):
        tier_dates = [e.get("date", "") for e in events if status_tiers.get((e.get("status") or "Upcoming").lower(), 1) == tier_val]
        assert tier_dates == sorted(tier_dates, reverse=True), f"Events within tier {tier_val} not ordered newest-date-first: {tier_dates}"
    print(f"[PASS] 4. Events Exploration & Priority Ordering ({len(events)} events loaded: Ongoing/Newer first, Completed last)")
    top_event = events[0]
    print(f"       Top Event: '{top_event['title']}' [{top_event.get('status')}] ({top_event['date']}, {top_event.get('ai_match_score', 0)}% Match)")

    # Pre-authenticate Admin for restricted Turnout Simulator / Analytics / Attendance checks
    admin_login = client.post("/api/auth/login", json={"identifier": "ADMIN01", "password": "admin123"})
    assert admin_login.status_code == 200
    admin_token = admin_login.json()["token"]
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    # 5. AI Turnout Predictor (Faculty/Admin only)
    turnout_payload = {
        "category": "Technical Workshop",
        "venue_capacity": 180,
        "registered_count": 160,
        "duration_hours": 4,
        "fee": 100,
        "day_of_week": "Friday",
        "speaker_tier": "Industry Expert (MNC)"
    }
    res = client.post("/api/ai/predict-turnout", json=turnout_payload, headers=admin_headers)
    assert res.status_code == 200
    pred = res.json()
    print("[PASS] 5. Deep Neural Turnout Predictor (Faculty/Admin):")
    print(f"       Predicted Turnout: {pred['predicted_turnout_pct']}% | Expected Attendance: {pred['expected_attendance']} students")
    print(f"       Catering Units Buffer: {pred['recommended_catering_units']} | Utilization: {pred['capacity_utilization_pct']}%")

    # 6. Live Neural Sentiment Analysis
    res = client.post("/api/ai/analyze-feedback", json={"text": "The hands-on workshop on PyTorch was exceptional! Great instructor."})
    assert res.status_code == 200
    sent = res.json()
    print("[PASS] 6. NLP Feedback Sentiment Neural Network:")
    print(f"       Detected Sentiment: {sent['sentiment']} (Confidence: {sent['confidence']*100:.1f}%) | Aspect: {sent['aspect']}")
    assert sent["sentiment"] == "Positive", f"Expected Positive sentiment, got {sent['sentiment']}"

    # Provision an active upcoming paid event for live registration & checkout verification
    active_evt_res = client.post("/api/events", json={
        "title": "Active Paid AI Symposium",
        "category": "Technical Workshop",
        "department": "AI & ML",
        "venue": "Main Auditorium",
        "venue_capacity": 300,
        "start_date": (datetime.now() + timedelta(days=7)).strftime("%Y-%m-%d"),
        "time": "10:00 AM",
        "duration_hours": 6,
        "fee": 120.0,
        "status": "Upcoming"
    }, headers=admin_headers)
    assert active_evt_res.status_code == 200, f"Active test event setup failed: {active_evt_res.text}"
    active_eid = active_evt_res.json()["event_id"]

    # 7. Event Registration & Digital QR Ticket Pass (with required student College ID upload)
    stu_primary_doc_id = upload_test_id(headers, "college_id", "test_student_clg.png")
    res = client.post(f"/api/events/{active_eid}/register", json={"idDocumentId": stu_primary_doc_id}, headers=headers)
    assert res.status_code == 200
    reg = res.json()
    assert "reg_id" in reg or "registration" in reg
    reg_id = reg.get("reg_id") or reg["registration"]["reg_id"]
    qr_token = reg.get("qr_token") or reg["registration"]["qr_token"]
    print(f"[PASS] 7. Event Registration & QR Ticket Generation: Pass ID {reg_id}")

    # 8. Admin Door QR Attendance Check-In
    res = client.post("/api/attendance/scan", json={"qr_token": qr_token}, headers=admin_headers)
    assert res.status_code == 200
    scan = res.json()
    print(f"[PASS] 8. QR Attendance Verification Terminal: Status: {scan.get('status')} | Message: {scan.get('message')}")

    # 9. Data Visualization Analytics (Faculty/Admin only)
    res = client.get("/api/analytics/dashboard", headers=admin_headers)
    assert res.status_code == 200
    dash = res.json()
    print("[PASS] 9. Data Visualization Analytics Engine:")
    print(f"       Total Events: {dash['summary']['total_events']} | Registrations: {dash['summary']['total_registrations']}")
    print(f"       Attendance Rate: {dash['summary']['attendance_rate']}% | Revenue: Rs.{dash['summary']['total_revenue']}")

    # 10. System Usability Scale (SUS) Evaluation
    sus_payload = {"answers": [5, 1, 5, 1, 5, 1, 5, 1, 5, 1]}  # Ideal ratings
    res = client.post("/api/system/sus", json=sus_payload, headers=headers)
    assert res.status_code == 200
    sus = res.json()
    print(f"[PASS] 10. System Usability Scale (SUS) Evaluator: Score: {sus['sus_score']}/100 | Grade: {sus['grade']}")
    assert sus["sus_score"] == 100.0

    # 11. Student Notifications
    res = client.get("/api/notifications", headers=headers)
    assert res.status_code == 200
    notifs = res.json()
    print(f"[PASS] 11. Campus Notifications: {len(notifs)} alerts in student inbox")

    # 12. User Logout
    res = client.post("/api/auth/logout", headers=headers)
    assert res.status_code == 200
    print("[PASS] 12. Authentication Logout Successful")

    # 13. RBAC TEST: Role-Based Domain Validation Endpoint
    sso_fac_valid = client.post("/api/auth/sso/validate-domain", json={"email": "prof.sharma@klsvdit.edu.in", "role": "faculty"})
    assert sso_fac_valid.status_code == 200 and sso_fac_valid.json()["valid"] is True
    sso_fac_invalid = client.post("/api/auth/sso/validate-domain", json={"email": "prof.sharma@gmail.com", "role": "faculty"})
    assert sso_fac_invalid.status_code == 200 and sso_fac_invalid.json()["valid"] is False
    sso_part_valid = client.post("/api/auth/sso/validate-domain", json={"email": "guest@external.com", "role": "participant"})
    assert sso_part_valid.status_code == 200 and sso_part_valid.json()["valid"] is True
    print("[PASS] 13. SSO Domain Validation API: Enforces institutional domain requirements per role")

    # 14. RBAC TEST: Faculty Domain Restriction on Signup
    bad_fac = client.post("/api/auth/signup", json={
        "name": "Unauthorized Faculty",
        "email": "hacker@gmail.com",
        "password": "pass",
        "department": "CSE",
        "role": "faculty"
    })
    assert bad_fac.status_code == 400
    print("[PASS] 14. RBAC Signup Guard: Blocked faculty signup with non-institutional email (HTTP 400)")

    # 15. RBAC TEST: Valid Faculty Signup & Login
    fac_usn = f"FAC{uuid.uuid4().hex[:6].upper()}"
    fac_signup = client.post("/api/auth/signup", json={
        "name": "Dr. Ramesh H",
        "usn": fac_usn,
        "email": f"ramesh_{fac_usn.lower()}@klsvdit.edu.in",
        "password": "facultypass123",
        "department": "CSE",
        "role": "faculty"
    })
    assert fac_signup.status_code == 200, f"Faculty signup failed: {fac_signup.status_code} {fac_signup.text}"
    fac_token = fac_signup.json()["token"]
    fac_headers = {"Authorization": f"Bearer {fac_token}"}
    print(f"[PASS] 15. Faculty Institutional Provisioning: Created faculty profile with role='faculty'")

    # 16. RBAC TEST: Participant Portal Signup & Open Domain
    part_signup = client.post("/api/auth/signup", json={
        "name": "Guest Attendee",
        "email": f"guest_{uuid.uuid4().hex[:5]}@gmail.com",
        "password": "guestpassword123",
        "department": "External Guest",
        "role": "participant"
    })
    assert part_signup.status_code == 200
    part_token = part_signup.json()["token"]
    part_headers = {"Authorization": f"Bearer {part_token}"}
    print("[PASS] 16. Participant Portal: Open domain registration verified with role='participant'")

    # 17. RBAC TEST: Cross-Portal Role Mismatch Guard
    # Student attempting to log into Faculty Portal
    student_into_fac = client.post("/api/auth/login", json={
        "identifier": random_usn,
        "password": "mypassword123",
        "role": "faculty"
    })
    assert student_into_fac.status_code == 403, f"Expected 403 Forbidden, got {student_into_fac.status_code}"
    print("[PASS] 17. Portal Guard: Student blocked from logging into Faculty Portal (HTTP 403 Forbidden)")

    # 18. RBAC TEST: Server-Side Route Guarding (403 Forbidden for Non-Faculty)
    # Student attempting to access attendance scan endpoint
    student_scan_attempt = client.post("/api/attendance/scan", json={"qr_token": "TICKET:TEST"}, headers=headers)
    assert student_scan_attempt.status_code == 403, f"Expected 403 for student scan, got {student_scan_attempt.status_code}"
    
    # Student attempting to create event
    student_create_event = client.post("/api/events", json={
        "title": "Unauthorized Event", "category": "Hackathon", "venue": "Hall", "venue_capacity": 100,
        "date": "2026-12-01", "time": "10:00 AM", "department": "CSE"
    }, headers=headers)
    assert student_create_event.status_code == 403, f"Expected 403 for student create event, got {student_create_event.status_code}"

    # Student attempting to broadcast alert
    student_broadcast = client.post("/api/notifications/broadcast", json={
        "title": "Alert", "message": "Test message", "target_department": "All"
    }, headers=headers)
    assert student_broadcast.status_code == 403, f"Expected 403 for student broadcast, got {student_broadcast.status_code}"

    # Non-faculty & guest blocked from Dashboard Analytics, SUS Summary, and Turnout Simulator
    for check_headers in (headers, part_headers, {}):
        r_dash = client.get("/api/analytics/dashboard", headers=check_headers)
        assert r_dash.status_code == 403, f"Expected 403 on analytics/dashboard, got {r_dash.status_code}"
        r_sus = client.get("/api/system/sus/summary", headers=check_headers)
        assert r_sus.status_code == 403, f"Expected 403 on system/sus/summary, got {r_sus.status_code}"
        r_pred = client.post("/api/ai/predict-turnout", json=turnout_payload, headers=check_headers)
        assert r_pred.status_code == 403, f"Expected 403 on ai/predict-turnout, got {r_pred.status_code}"

    print("[PASS] 18. Server-Side RBAC Middleware: Blocked non-faculty/guest from Admin, Dashboard Analytics, SUS Summary, & Turnout Simulator (HTTP 403)")

    # 19. RBAC & VERIFICATION TEST: Participant-Only Google Sign-In (Blocked for Student & Faculty)
    # A. Student and Faculty portals must reject Google Sign-In across OAuth login and ID-token auth (HTTP 403)
    for blocked_role, sample_email in [
        ("student", f"stu.blocked.{uuid.uuid4().hex[:4]}@klsvdit.edu.in"),
        ("faculty", f"fac.blocked.{uuid.uuid4().hex[:4]}@klsvdit.edu.in"),
        ("admin", "faculty@klsvdit.edu.in"),
        ("staff", "coordinator@klsvdit.edu.in"),
    ]:
        r_login = client.get(f"/api/auth/google/login?role={blocked_role}", follow_redirects=False)
        assert r_login.status_code == 403, f"Expected 403 on google/login for {blocked_role}, got {r_login.status_code}"
        r_auth = client.post("/api/auth/google", json={"email": sample_email, "name": "Blocked User", "role": blocked_role})
        assert r_auth.status_code == 403, f"Expected 403 on google auth for {blocked_role}, got {r_auth.status_code}"

    # B. Local Mode endpoints & password/OTP bypasses must be completely removed
    assert client.post("/api/auth/google/inspect", json={"email": "guest@gmail.com", "role": "participant"}).status_code == 404
    assert client.post("/api/auth/google/challenge", json={"email": "guest@gmail.com", "role": "participant"}).status_code == 404
    assert client.post("/api/auth/google", json={
        "email": f"part.unverified.{uuid.uuid4().hex[:4]}@gmail.com",
        "name": "Unverified Guest",
        "role": "participant",
        "password": "anypassword"
    }).status_code == 401

    # C. Predetermined DB-only credentials still authenticate via standard credential login (/api/auth/login)
    assert client.post("/api/auth/login", json={"identifier": "faculty@klsvdit.edu.in", "password": "wrongpassword", "role": "faculty"}).status_code == 401
    fac_cred_ok = client.post("/api/auth/login", json={"identifier": "faculty@klsvdit.edu.in", "password": "admin@01", "role": "faculty"})
    assert fac_cred_ok.status_code == 200 and fac_cred_ok.json()["user"]["role"] == "admin"
    stu_cred_ok = client.post("/api/auth/login", json={"identifier": "2vd24ci059@klsvdit.edu.in", "password": "vedak2547", "role": "student"})
    assert stu_cred_ok.status_code == 200 and stu_cred_ok.json()["user"]["role"] == "student"

    # Ensure predetermined DB-only credentials/emails, student/faculty Google options, and Local Mode prompt are NOT exposed in website HTML/JS
    home_html = client.get("/").text
    app_js = client.get("/static/js/app.js").text
    for sensitive in (
        "admin@01",
        "vedak2547",
        "faculty@klsvdit.edu.in",
        "2vd24ci059@klsvdit.edu.in",
        "Continue with Google (Student)",
        "Continue with Google (Faculty)",
        "Local Mode",
        "Verify Ownership & Sign In",
        "goog-step-password",
    ):
        assert sensitive not in home_html, f"Disallowed text '{sensitive}' found in index.html!"
        assert sensitive not in app_js, f"Disallowed text '{sensitive}' found in app.js!"
    assert 'id="google-auth-section"' in home_html and "Continue with Google (Participant)" in home_html

    # Public website demo faculty account works for demo button
    demo_fac = client.post("/api/auth/login", json={"identifier": "coordinator@klsvdit.edu.in", "password": "faculty123", "role": "faculty"})
    assert demo_fac.status_code == 200 and demo_fac.json()["user"]["role"] == "faculty"

    # D. Real Google OAuth 2.0 Authorization Code Flow + ngrok/localhost callback URI + ID-token verification
    import time as _time
    import urllib.parse as _up
    import backend.app as _app_mod
    orig_client_id = os.environ.get("GOOGLE_CLIENT_ID")
    orig_client_secret = os.environ.get("GOOGLE_CLIENT_SECRET")
    orig_app_base = os.environ.get("APP_BASE_URL")
    orig_fetcher = _app_mod._fetch_google_tokeninfo
    orig_exchanger = _app_mod._exchange_google_auth_code
    try:
        os.environ["GOOGLE_CLIENT_ID"] = "test-client-id.apps.googleusercontent.com"
        os.environ["GOOGLE_CLIENT_SECRET"] = "test-client-secret"
        os.environ.pop("APP_BASE_URL", None)

        # 1) Config supports both localhost and ngrok forwarded headers
        cfg_local = client.get("/api/auth/google/config")
        assert cfg_local.status_code == 200 and cfg_local.json()["oauth_enabled"] is True
        assert cfg_local.json()["mode"] == "google_oauth"
        cfg_ngrok = client.get(
            "/api/auth/google/config",
            headers={"X-Forwarded-Host": "scholar-afloat-overlay.ngrok-free.dev", "X-Forwarded-Proto": "https"}
        )
        assert cfg_ngrok.status_code == 200
        assert cfg_ngrok.json()["redirect_uri"] == "https://scholar-afloat-overlay.ngrok-free.dev/api/auth/google/callback"

        # 2) /api/auth/google/login redirects to Google OAuth 2.0 consent screen with ngrok callback & state cookie
        login_res = client.get(
            "/api/auth/google/login?role=participant",
            headers={"X-Forwarded-Host": "scholar-afloat-overlay.ngrok-free.dev", "X-Forwarded-Proto": "https"},
            follow_redirects=False,
        )
        assert login_res.status_code == 302
        loc = login_res.headers.get("location", "")
        assert loc.startswith("https://accounts.google.com/o/oauth2/v2/auth?"), f"Unexpected redirect: {loc}"
        parsed_q = _up.parse_qs(_up.urlparse(loc).query)
        assert parsed_q["client_id"][0] == "test-client-id.apps.googleusercontent.com"
        assert parsed_q["redirect_uri"][0] == "https://scholar-afloat-overlay.ngrok-free.dev/api/auth/google/callback"
        oauth_state = parsed_q["state"][0]

        # 3) /api/auth/google/callback exchanges code, verifies id_token, creates Participant session without password
        oauth_part_email = f"oauth.guest.{uuid.uuid4().hex[:5]}@gmail.com"
        fake_claims = {
            "aud": "test-client-id.apps.googleusercontent.com",
            "iss": "https://accounts.google.com",
            "email": oauth_part_email,
            "email_verified": "true",
            "name": "OAuth Verified Participant",
            "sub": "google-sub-12345",
            "exp": str(int(_time.time()) + 300)
        }
        _app_mod._fetch_google_tokeninfo = lambda _tok: dict(fake_claims)
        _app_mod._exchange_google_auth_code = lambda _code, _ruri: {"id_token": "hdr.pay.sig", "access_token": "ya29.mock"}

        cb_res = client.get(
            f"/api/auth/google/callback?code=mock-auth-code&state={_up.quote(oauth_state)}",
            cookies=login_res.cookies,
            follow_redirects=False,
        )
        assert cb_res.status_code == 302
        cb_loc = cb_res.headers.get("location", "")
        assert cb_loc.startswith("/?google_auth_success=1#auth_token="), f"Unexpected callback redirect: {cb_loc}"
        issued_tok = _up.unquote(cb_loc.split("#auth_token=", 1)[1])
        me_oauth = client.get("/api/auth/me", headers={"Authorization": f"Bearer {issued_tok}"})
        assert me_oauth.status_code == 200
        goog_user = me_oauth.json()
        assert goog_user["email"] == oauth_part_email and goog_user["role"] == "participant" and goog_user["auth_provider"] == "google"

        # 4) Existing campus Student/Faculty accounts cannot sign in via Google OAuth callback or POST /api/auth/google
        for campus_email in ("faculty@klsvdit.edu.in", "2vd24ci059@klsvdit.edu.in", "coordinator@klsvdit.edu.in"):
            _app_mod._fetch_google_tokeninfo = lambda _tok, em=campus_email: {**fake_claims, "email": em}
            assert client.post("/api/auth/google", json={"credential": "hdr.pay.sig", "role": "participant"}).status_code == 403

        # 5) POST /api/auth/google with verified credential signs in existing Participant without password
        _app_mod._fetch_google_tokeninfo = lambda _tok: dict(fake_claims)
        post_ok = client.post("/api/auth/google", json={"credential": "hdr.pay.sig", "role": "participant"})
        assert post_ok.status_code == 200 and post_ok.json()["user"]["email"] == oauth_part_email

        # Static sentinel password login must fail
        static_pw_login = client.post("/api/auth/login", json={
            "identifier": oauth_part_email,
            "password": "google_oauth_verified"
        })
        assert static_pw_login.status_code == 401
    finally:
        _app_mod._fetch_google_tokeninfo = orig_fetcher
        _app_mod._exchange_google_auth_code = orig_exchanger
        for k, orig in [("GOOGLE_CLIENT_ID", orig_client_id), ("GOOGLE_CLIENT_SECRET", orig_client_secret), ("APP_BASE_URL", orig_app_base)]:
            if orig is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = orig

    print(f"[PASS] 19. Participant-Only Google OAuth 2.0 & RBAC Guards: Verified real OAuth flow (ngrok + localhost) & Local Mode removal (uid={goog_user['uid']})")

    # 20. Real-time Session Destruction & Invalidation Test
    fac_login_res = client.post("/api/auth/login", json={"identifier": fac_usn, "password": "facultypass123", "role": "faculty"})
    assert fac_login_res.status_code == 200
    active_token = fac_login_res.json()["token"]

    res_before = client.get("/api/auth/me", headers={"Authorization": f"Bearer {active_token}"})
    assert res_before.json()["role"] == "faculty"

    logout_res = client.post("/api/auth/logout", headers={"Authorization": f"Bearer {active_token}"})
    assert logout_res.status_code == 200
    assert logout_res.json()["success"] is True

    from backend.app import ACTIVE_SESSIONS
    assert active_token not in ACTIVE_SESSIONS, "Token was not destroyed from ACTIVE_SESSIONS!"

    res_after = client.get("/api/auth/me", headers={"Authorization": f"Bearer {active_token}"})
    assert res_after.json()["usn"] == "GUEST"
    print("[PASS] 20. Real-Time Session Destruction: Token purged from ACTIVE_SESSIONS and cookies expired")

    # =====================================================================
    # DELIVERABLE 1, 2, 3: STANDARD PRICING & UPI GATEWAY HANDSHAKE
    # =====================================================================

    # 21. Standard Event Fee Calculation (Fixed Pricing, No Dynamic Tiers)
    pricing_res = client.post("/api/pricing/calculate", json={
        "eventId": "EVT-001",
        "quantity": 1,
        "ticketType": "Standard"
    })
    assert pricing_res.status_code == 200, f"Pricing calculation failed: {pricing_res.text}"
    pdata = pricing_res.json()
    assert pdata["success"] is True
    assert pdata["event_id"] == "EVT-001"
    assert pdata["tier_applied"] == "Standard"
    assert pdata["unit_price"] > 0
    assert pdata["group_discount_applied"] is False
    assert pdata["total_amount"] == pdata["unit_price"]
    print(f"[PASS] 21. Standard Fixed Pricing Engine: '{pdata['tier_applied']}' unit price Rs.{pdata['unit_price']:.2f}")

    # 22. Multi-Ticket Standard Calculation (No Bulk / Group Discount Applied)
    group_pricing_res = client.post("/api/pricing/calculate", json={
        "eventId": "EVT-001",
        "quantity": 4,
        "ticketType": "Standard"
    })
    assert group_pricing_res.status_code == 200
    gpdata = group_pricing_res.json()
    assert gpdata["quantity"] == 4
    assert gpdata["group_discount_applied"] is False, "Bulk discount should not apply after removal!"
    assert gpdata["group_discount_pct"] == 0.0
    assert gpdata["group_discount_amount"] == 0.0
    assert gpdata["total_amount"] == gpdata["subtotal"] == round(gpdata["unit_price"] * 4, 2)
    print(f"[PASS] 22. Fixed Multi-Ticket Calculation (No Bulk Discount): Subtotal Rs.{gpdata['subtotal']:.2f} == Final Rs.{gpdata['total_amount']:.2f}")

    # 23. UPI Integration Handshake: Dynamic Locked QR Generation
    # Login student to get authorization headers
    student_login = client.post("/api/auth/login", json={
        "identifier": random_usn,
        "password": "mypassword123",
        "role": "student"
    })
    assert student_login.status_code == 200
    st_token = student_login.json()["token"]
    st_headers = {"Authorization": f"Bearer {st_token}"}

    # Wait out student anti-crash registration cooldown from Test 7 before creating UPI order
    time.sleep(3.1)

    # Group booking (quantity=3) must require 2 other-member ID proofs in addition to student's own College ID
    assert client.post("/api/payments/upi/create-order", json={
        "eventId": active_eid,
        "quantity": 3,
        "ticketType": "Standard",
        "idDocumentId": stu_primary_doc_id
    }, headers=st_headers).status_code == 400

    stu_m2_doc_id = upload_test_id(st_headers, "aadhaar", "stu_member2_aadhaar.png", is_other_member=True)
    stu_m3_doc_id = upload_test_id(st_headers, "pan", "stu_member3_pan.png", is_other_member=True)

    time.sleep(3.1)
    upi_order_res = client.post("/api/payments/upi/create-order", json={
        "eventId": active_eid,
        "quantity": 3,
        "ticketType": "Standard",
        "idDocumentId": stu_primary_doc_id,
        "memberDocIds": [stu_m2_doc_id, stu_m3_doc_id],
    }, headers=st_headers)
    assert upi_order_res.status_code == 200, f"UPI Order failed: {upi_order_res.text}"
    order_data = upi_order_res.json()
    assert order_data["success"] is True
    assert order_data["order_id"].startswith("UPI-ORD-")
    assert "upi://pay?" in order_data["upi_intent_uri"]
    assert "pa=klsvdit.events@upi" in order_data["upi_intent_uri"]
    assert f"&am={order_data['total_amount']:.2f}" in order_data["upi_intent_uri"], "Locked &am= parameter missing from UPI intent URI!"
    assert order_data["qr_data_uri"].startswith("data:image/png;base64,")
    assert order_data["gateway_handshake"]["razorpay"]["amount"] == int(round(order_data["total_amount"] * 100))
    print(f"[PASS] 23. UPI Gateway Handshake: Generated locked QR for Order {order_data['order_id']} (Locked Amount: Rs.{order_data['total_amount']:.2f})")

    # 24. UPI Verification Handshake & Pass Fulfillment
    verify_res = client.post("/api/payments/upi/verify", json={
        "orderId": order_data["order_id"],
        "simulateSuccess": True
    }, headers=st_headers)
    assert verify_res.status_code == 200, f"Verification failed: {verify_res.text}"
    vdata = verify_res.json()
    assert vdata["payment_status"] == "SUCCESS"
    assert len(vdata["registrations"]) == 3
    print(f"[PASS] 24. Instant UPI Gateway Verification: Confirmed UTR {vdata['utr_number']} and issued 3 passes")

    # 25. Dynamic Pricing & Bulk Discount Rules Complete Removal Check
    assert "admin-pricing-rules-table" not in home_html
    assert "admin-pricing-event-select" not in home_html
    assert "booking-tiers-container" not in home_html
    assert "calc-discount-row" not in home_html
    assert "handleCreatePricingRule" not in app_js
    assert "loadAdminPricingRules" not in app_js
    assert "selectTicketTier" not in app_js

    assert client.get("/api/events/EVT-001/pricing-rules").status_code == 404
    assert client.post("/api/events/EVT-001/pricing-rules", json={
        "tierName": "Blocked Tier", "basePrice": 10.0, "startDate": "2026-01-01T00:00:00", "endDate": "2026-12-31T23:59:59"
    }, headers=fac_headers).status_code == 404
    assert client.delete("/api/pricing-rules/PRULE-EVT-001-STD", headers=fac_headers).status_code == 404

    conn = get_connection()
    cur = conn.cursor()
    assert cur.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='pricing_rules'").fetchone()[0] == 0
    conn.close()
    print("[PASS] 25. Dynamic Pricing & Bulk Discount Removal: UI, API routes (404), and DB table cleanly removed")

    # =====================================================================
    # 26. SMART CREDENTIALS STORE & NEW VS EXISTING USER ROUTING
    # =====================================================================
    # A. Check existing user (registered in Test 1)
    check_existing = client.post("/api/auth/check-user", json={
        "identifier": random_usn,
        "role": "student"
    })
    assert check_existing.status_code == 200
    ex_data = check_existing.json()
    assert ex_data["exists"] is True
    assert ex_data["suggested_action"] == "login"
    assert ex_data["user"]["usn"] == random_usn
    assert ex_data["role_mismatch"] is False

    # B. Check existing user through wrong portal (role mismatch check)
    check_mismatch = client.post("/api/auth/check-user", json={
        "identifier": random_usn,
        "role": "faculty"
    })
    assert check_mismatch.status_code == 200
    assert check_mismatch.json()["role_mismatch"] is True

    # C. Check brand-new, unregistered identifier (must ask to create account)
    new_user_ident = f"new_applicant_{uuid.uuid4().hex[:6]}@klsvdit.edu.in"
    check_new = client.post("/api/auth/check-user", json={
        "identifier": new_user_ident,
        "role": "student"
    })
    assert check_new.status_code == 200
    new_data = check_new.json()
    assert new_data["exists"] is False
    assert new_data["suggested_action"] == "signup"
    assert new_data["user"] is None

    # D. Attempting direct login with new credentials indicates account not found
    bad_login_res = client.post("/api/auth/login", json={
        "identifier": new_user_ident,
        "password": "random_password"
    })
    assert bad_login_res.status_code == 401
    assert bad_login_res.headers.get("X-User-Exists") == "false"

    # E. New user registers, and subsequent check immediately confirms existing user
    new_usn = f"2VD24AI{uuid.uuid4().hex[:4].upper()}"
    new_signup_res = client.post("/api/auth/signup", json={
        "name": "Newly Onboarded Student",
        "usn": new_usn,
        "email": new_user_ident,
        "password": "securepassword123",
        "department": "AI & ML",
        "year": 1,
        "role": "student",
        "interests": "Deep Learning;Robotics"
    })
    assert new_signup_res.status_code == 200
    
    # Now check user again: should exist and guide to direct login
    recheck_res = client.post("/api/auth/check-user", json={"identifier": new_user_ident})
    assert recheck_res.status_code == 200
    recheck_data = recheck_res.json()
    assert recheck_data["exists"] is True
    assert recheck_data["suggested_action"] == "login"
    assert recheck_data["user"]["usn"] == new_usn

    # Direct login succeeds for this user
    direct_login_res = client.post("/api/auth/login", json={
        "identifier": new_user_ident,
        "password": "securepassword123"
    })
    assert direct_login_res.status_code == 200
    assert direct_login_res.json()["user"]["usn"] == new_usn
    persisted_token = direct_login_res.json()["token"]
    print("[PASS] 26. Smart Credentials Store & User Detection: Successfully detects new vs existing users & auto-routes to signup/login")

    # =====================================================================
    # 27. SESSION ISOLATION & SQLITE RELOAD PERSISTENCE
    # =====================================================================
    # Unauthenticated request must return GUEST (never auto-login as fallback student)
    anon_me = client.get("/api/auth/me")
    assert anon_me.status_code == 200
    assert anon_me.json()["usn"] == "GUEST", f"Expected GUEST when unauthenticated, got {anon_me.json()}"

    # Invalid/revoked Bearer token must strictly resolve to GUEST
    bad_me = client.get("/api/auth/me", headers={"Authorization": "Bearer invalid_revoked_token_999"})
    assert bad_me.status_code == 200
    assert bad_me.json()["usn"] == "GUEST"

    # Token must survive in-memory ACTIVE_SESSIONS wipe via SQLite sessions table
    ACTIVE_SESSIONS.pop(persisted_token, None)
    reloaded_me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {persisted_token}"})
    assert reloaded_me.status_code == 200
    assert reloaded_me.json()["usn"] == new_usn, f"Session did not persist across RAM cache wipe: {reloaded_me.json()}"
    print("[PASS] 27. Session Isolation & Persistence: Unauthenticated stays GUEST; active tokens survive cache reload via SQLite")

    # =====================================================================
    # 28. DEMO ACCOUNTS & TIMEZONE-AWARE ISO BOOKING DATE PRICING
    # =====================================================================
    # Verify Campus Email Demo button account works
    demo_stu = client.post("/api/auth/login", json={"identifier": "student@klsvdit.edu.in", "password": "pass123", "role": "student"})
    assert demo_stu.status_code == 200, f"Demo student login failed: {demo_stu.text}"

    # Verify JS-style UTC 'Z' ISO bookingDate works in pricing calculation without naive/aware TypeError
    tz_pricing = client.post("/api/pricing/calculate", json={
        "eventId": "EVT-001",
        "quantity": 2,
        "ticketType": "Standard",
        "bookingDate": "2026-11-26T09:48:00.123Z"
    })
    assert tz_pricing.status_code == 200, f"Timezone-aware pricing failed: {tz_pricing.text}"
    assert tz_pricing.json()["total_amount"] > 0
    print("[PASS] 28. Demo Credentials & TZ-Aware Pricing Engine: Campus demo login + UTC 'Z' bookingDate verified")

    # =====================================================================
    # 29. ADMIN EVENT EDIT / DELETE CRUD + RBAC + SIMULATOR REMOVAL FROM UI
    # =====================================================================
    # Verify Turnout Simulator UI was cleanly removed from website HTML & JS
    assert "tab-predictor" not in home_html and "tab-btn-predictor" not in home_html, "Turnout Simulator section/button still in index.html!"
    assert "runTurnoutPrediction" not in app_js and "tab-btn-predictor" not in app_js, "Turnout Simulator logic still in app.js!"

    # Re-login as Admin (ADMIN01)
    admin_relogin = client.post("/api/auth/login", json={"identifier": "ADMIN01", "password": "admin123"})
    assert admin_relogin.status_code == 200
    assert admin_relogin.json()["user"]["role"] == "admin"
    admin_crud_headers = {"Authorization": f"Bearer {admin_relogin.json()['token']}"}

    # Create temporary event via POST /api/events (real-time future date -> Upcoming)
    rt_now = datetime.now()
    future_date_str = (rt_now + timedelta(days=5)).strftime("%Y-%m-%d")
    create_evt_res = client.post("/api/events", json={
        "title": "Temp Lifecycle Audit Event",
        "category": "Technical Workshop",
        "department": "AI & ML",
        "venue": "Lab 101",
        "venue_capacity": 80,
        "date": future_date_str,
        "time": "10:00 AM",
        "duration_hours": 4,
        "fee": 50.0,
        "status": "Upcoming",
        "tags": "Python;ML",
        "description": "Initial audit description"
    }, headers=admin_crud_headers)
    assert create_evt_res.status_code == 200, f"Create event failed: {create_evt_res.text}"
    temp_eid = create_evt_res.json()["event_id"]

    # Non-admin student blocked from editing or deleting event (HTTP 403)
    stu_edit_block = client.put(f"/api/events/{temp_eid}", json={
        "title": "Hacked Title", "category": "Hackathon", "department": "CSE",
        "venue": "Main Auditorium", "venue_capacity": 200, "date": future_date_str, "status": "Ongoing"
    }, headers=st_headers)
    assert stu_edit_block.status_code == 403
    stu_del_block = client.delete(f"/api/events/{temp_eid}", headers=st_headers)
    assert stu_del_block.status_code == 403

    # Admin updates event via PUT /api/events/{event_id} to active window (started 1h ago, 4h duration -> Ongoing)
    ongoing_start = rt_now - timedelta(hours=1)
    ongoing_date_str = ongoing_start.strftime("%Y-%m-%d")
    ongoing_time_str = ongoing_start.strftime("%I:%M %p")
    edit_evt_res = client.put(f"/api/events/{temp_eid}", json={
        "title": "Updated Lifecycle Audit Workshop",
        "category": "Hackathon",
        "department": "CSE",
        "venue": "Main Auditorium",
        "venue_capacity": 220,
        "date": ongoing_date_str,
        "time": ongoing_time_str,
        "duration_hours": 4,
        "fee": 120.0,
        "status": "Ongoing",
        "tags": "Python;FastAPI;SQLite",
        "description": "Updated by admin"
    }, headers=admin_crud_headers)
    assert edit_evt_res.status_code == 200, f"Edit event failed: {edit_evt_res.text}"
    updated_evt = edit_evt_res.json()["event"]
    assert updated_evt["title"] == "Updated Lifecycle Audit Workshop"
    assert updated_evt["status"] == "Ongoing"
    assert updated_evt["day_of_week"] == ongoing_start.strftime("%A")
    assert updated_evt["venue_capacity"] == 220
    assert updated_evt["fee"] == 120.0

    # Admin deletes event via DELETE /api/events/{event_id}
    del_evt_res = client.delete(f"/api/events/{temp_eid}", headers=admin_crud_headers)
    assert del_evt_res.status_code == 200, f"Delete event failed: {del_evt_res.text}"
    get_deleted = client.get(f"/api/events/{temp_eid}", headers=admin_crud_headers)
    assert get_deleted.status_code == 404, "Deleted event should return 404"
    print(f"[PASS] 29. Admin Event Edit & Delete CRUD + Simulator UI Removal: Created, edited, verified RBAC 403 guard, & deleted {temp_eid}")

    # =====================================================================
    # 30. ER DIAGRAM SCHEMA, ENTITIES, CREATED-BY & JOINED-BY RELATIONSHIPS
    # =====================================================================
    er_sum_res = client.get("/api/database/er-summary", headers=admin_crud_headers)
    assert er_sum_res.status_code == 200, f"ER summary endpoint failed: {er_sum_res.text}"
    er_sum = er_sum_res.json()
    assert er_sum["fk_integrity_ok"] is True, f"FK integrity violation: {er_sum['foreign_key_violations']}"
    assert er_sum["entities"]["admins"] >= 2
    assert er_sum["entities"]["staff"] >= 1
    assert er_sum["entities"]["students"] >= 1
    assert er_sum["entities"]["created_by"] >= er_sum["entities"]["events"]
    assert er_sum["entities"]["joined_by"] >= er_sum["entities"]["registrations"]

    # Create a student and a staff user with ER attributes (DOB, Address, Post)
    er_stu_res = client.post("/api/auth/signup", json={
        "name": "ER Schema Student",
        "email": "er.student@klsvdit.edu.in",
        "password": "erpass123",
        "department": "CSE",
        "year": 2,
        "role": "student",
        "dob": "2005-04-12",
        "address": "12th Cross, Hubballi"
    })
    assert er_stu_res.status_code == 200, f"ER student signup failed: {er_stu_res.text}"
    er_stu_usn = er_stu_res.json()["user"]["usn"]
    er_stu_headers = {"Authorization": f"Bearer {er_stu_res.json()['token']}"}

    er_staff_res = client.post("/api/auth/signup", json={
        "name": "ER Schema Staff",
        "email": "er.staff@klsvdit.edu.in",
        "password": "erstaff123",
        "department": "AI & ML",
        "year": 0,
        "role": "staff",
        "post": "Lab Instructor",
        "address": "Faculty Quarters, Haliyal"
    })
    assert er_staff_res.status_code == 200, f"ER staff signup failed: {er_staff_res.text}"
    er_staff_id = er_staff_res.json()["user"]["usn"]
    er_staff_headers = {"Authorization": f"Bearer {er_staff_res.json()['token']}"}

    # Verify Admin, Staff, Student ER entity tables in SQLite
    conn = get_connection()
    cur = conn.cursor()
    adm_row = cur.execute("SELECT admin_id, name, password, post FROM admins WHERE admin_id = 'FACULTY01'").fetchone()
    assert adm_row and adm_row["password"] == "admin@01" and adm_row["post"]
    evt1_row = cur.execute("SELECT start_date, end_date, event_duration, duration_hours, created_by_admin_id FROM events WHERE event_id = 'EVT-001'").fetchone()
    assert evt1_row and evt1_row["event_duration"] == evt1_row["duration_hours"] and evt1_row["start_date"] and evt1_row["end_date"] and evt1_row["created_by_admin_id"]
    evt5_row = cur.execute("SELECT start_date, end_date, event_duration FROM events WHERE event_id = 'EVT-005'").fetchone()
    assert evt5_row and evt5_row["event_duration"] == 24 and evt5_row["end_date"] == "2026-09-01", f"Expected 24h EVT-005 end_date 2026-09-01, got {dict(evt5_row) if evt5_row else None}"
    stf_row = cur.execute("SELECT staff_id, name, post, address FROM staff WHERE staff_id = ?", (er_staff_id,)).fetchone()
    assert stf_row and stf_row["post"] == "Lab Instructor" and stf_row["address"] == "Faculty Quarters, Haliyal"
    stu_row = cur.execute("SELECT usn, name, year, dob, address FROM students WHERE usn = ?", (er_stu_usn,)).fetchone()
    assert stu_row and stu_row["year"] == 2 and stu_row["dob"] == "2005-04-12" and stu_row["address"] == "12th Cross, Hubballi"
    conn.close()

    # Create Event using ER fields (start_date, end_date, event_duration) -> Created by Admin
    er_start_str = (rt_now + timedelta(days=12)).strftime("%Y-%m-%d")
    er_end_str = (rt_now + timedelta(days=14)).strftime("%Y-%m-%d")
    er_evt_res = client.post("/api/events", json={
        "title": "ER Relationship Hackathon",
        "category": "Hackathon",
        "department": "CSE",
        "venue": "Main Seminar Hall",
        "venue_capacity": 100,
        "start_date": er_start_str,
        "end_date": er_end_str,
        "event_duration": 48,
        "fee": 0.0,
        "status": "Upcoming"
    }, headers=admin_crud_headers)
    assert er_evt_res.status_code == 200, f"ER event creation failed: {er_evt_res.text}"
    er_eid = er_evt_res.json()["event_id"]
    assert er_evt_res.json()["start_date"] == er_start_str
    assert er_evt_res.json()["end_date"] == er_end_str
    assert er_evt_res.json()["event_duration"] == 48
    assert er_evt_res.json()["created_by_admin_id"] == "ADMIN01"

    # Have Student (with College ID upload), Staff, and Admin each join the event -> populates Joined by relationship
    er_stu_doc_id = upload_test_id(er_stu_headers, "college_id", "er_student_clg.png")
    assert client.post(f"/api/events/{er_eid}/register", json={"idDocumentId": er_stu_doc_id}, headers=er_stu_headers).status_code == 200
    assert client.post(f"/api/events/{er_eid}/register", headers=er_staff_headers).status_code == 200
    assert client.post(f"/api/events/{er_eid}/register", headers=admin_crud_headers).status_code == 200

    conn = get_connection()
    cur = conn.cursor()
    cb_row = cur.execute("SELECT event_id, admin_id FROM created_by WHERE event_id = ?", (er_eid,)).fetchone()
    assert cb_row and cb_row["admin_id"] == "ADMIN01"
    jb_rows = cur.execute(
        "SELECT participant_type, student_usn, staff_id, admin_id FROM joined_by WHERE event_id = ?",
        (er_eid,)
    ).fetchall()
    jb_by_type = {r["participant_type"]: dict(r) for r in jb_rows}
    assert jb_by_type["Student"]["student_usn"] == er_stu_usn
    assert jb_by_type["Staff"]["staff_id"] == er_staff_id
    assert jb_by_type["Admin"]["admin_id"] == "ADMIN01"
    conn.close()

    # Deleting the ER event removes created_by and joined_by links, then clean up temp ER test users
    assert client.delete(f"/api/events/{er_eid}", headers=admin_crud_headers).status_code == 200
    conn = get_connection()
    cur = conn.cursor()
    assert cur.execute("SELECT COUNT(*) FROM joined_by WHERE event_id = ?", (er_eid,)).fetchone()[0] == 0
    assert cur.execute("SELECT COUNT(*) FROM created_by WHERE event_id = ?", (er_eid,)).fetchone()[0] == 0
    for tmp_usn in (er_stu_usn, er_staff_id):
        cur.execute("DELETE FROM notifications WHERE usn = ?", (tmp_usn,))
        cur.execute("DELETE FROM sessions WHERE usn = ?", (tmp_usn,))
        cur.execute("DELETE FROM students WHERE usn = ?", (tmp_usn,))
        cur.execute("DELETE FROM staff WHERE staff_id = ?", (tmp_usn,))
        cur.execute("DELETE FROM users WHERE usn = ?", (tmp_usn,))
    assert cur.execute("PRAGMA foreign_key_check").fetchall() == []
    conn.commit()
    conn.close()
    print(f"[PASS] 30. ER Schema & Relationships: Verified Event/Admin/Staff/Student attributes, Created-by, Joined-by (Student/Staff/Admin), & cascade cleanup ({er_eid})")

    # =====================================================================
    # 31. REAL-TIME CALENDAR, CLOCK TIME & DURATION LIFECYCLE ENFORCEMENT
    # =====================================================================
    assert 'id="ce-duration"' in home_html and 'id="explore-realtime-clock"' in home_html, "Missing real-time clock or duration UI"
    assert "getRealtimeEventStatus" in app_js and "updateCreateModalRealtimeStatus" in app_js, "Missing frontend real-time status logic"

    rt_temp_ids = []
    try:
        # 1) Previous year (2025) even if requesting Upcoming -> must become Completed
        r_prev_year = client.post("/api/events", json={
            "title": "Past Year Event", "category": "Technical Workshop", "department": "CSE",
            "venue": "Lab 1", "venue_capacity": 50,
            "start_date": "2025-05-10", "time": "10:00 AM", "duration_hours": 4, "status": "Upcoming"
        }, headers=admin_crud_headers)
        assert r_prev_year.status_code == 200
        rt_temp_ids.append(r_prev_year.json()["event_id"])
        assert r_prev_year.json()["status"] == "Completed", f"Previous year event not Completed: {r_prev_year.json()}"

        # 2) Previous month -> must become Completed
        prev_month_dt = rt_now - timedelta(days=35)
        r_prev_month = client.post("/api/events", json={
            "title": "Past Month Event", "category": "Seminar / Guest Lecture", "department": "CSE",
            "venue": "Seminar Hall", "venue_capacity": 60,
            "start_date": prev_month_dt.strftime("%Y-%m-%d"), "time": "10:00 AM", "duration_hours": 6, "status": "Upcoming"
        }, headers=admin_crud_headers)
        assert r_prev_month.status_code == 200
        rt_temp_ids.append(r_prev_month.json()["event_id"])
        assert r_prev_month.json()["status"] == "Completed"

        # 3) Previous day with completed duration -> Completed
        prev_day_ended = rt_now - timedelta(hours=30)
        r_prev_day_done = client.post("/api/events", json={
            "title": "Past Day Ended Event", "category": "Coding Contest", "department": "CSE",
            "venue": "Lab 2", "venue_capacity": 60,
            "start_date": prev_day_ended.strftime("%Y-%m-%d"),
            "time": prev_day_ended.strftime("%I:%M %p"),
            "duration_hours": 4, "status": "Ongoing"
        }, headers=admin_crud_headers)
        assert r_prev_day_done.status_code == 200
        rt_temp_ids.append(r_prev_day_done.json()["event_id"])
        assert r_prev_day_done.json()["status"] == "Completed"

        # 4) Previous day start whose multi-hour duration is STILL active now -> Ongoing
        prev_day_active = rt_now - timedelta(hours=20)
        r_prev_day_live = client.post("/api/events", json={
            "title": "Multi-Day Still Ongoing Hackathon", "category": "Hackathon", "department": "AI & ML",
            "venue": "Main Auditorium", "venue_capacity": 200,
            "start_date": prev_day_active.strftime("%Y-%m-%d"),
            "time": prev_day_active.strftime("%I:%M %p"),
            "duration_hours": 36, "status": "Upcoming"
        }, headers=admin_crud_headers)
        assert r_prev_day_live.status_code == 200
        rt_temp_ids.append(r_prev_day_live.json()["event_id"])
        assert r_prev_day_live.json()["status"] == "Ongoing", f"Unexpired multi-day duration should be Ongoing: {r_prev_day_live.json()}"

        # 5) Same-day or recent window that ended 1 hour ago -> Completed
        ended_recent = rt_now - timedelta(hours=3)
        r_ended_recent = client.post("/api/events", json={
            "title": "Recently Finished Session", "category": "Webinar", "department": "ECE",
            "venue": "Online", "venue_capacity": 100,
            "start_date": ended_recent.strftime("%Y-%m-%d"),
            "time": ended_recent.strftime("%I:%M %p"),
            "duration_hours": 2, "status": "Ongoing"
        }, headers=admin_crud_headers)
        assert r_ended_recent.status_code == 200
        rt_temp_ids.append(r_ended_recent.json()["event_id"])
        assert r_ended_recent.json()["status"] == "Completed"

        # Verify GET /api/events reflects real-time status & places Ongoing before Upcoming before Completed
        live_list = client.get("/api/events", headers=admin_crud_headers).json()
        live_map = {item["event_id"]: item for item in live_list}
        assert live_map[r_prev_day_live.json()["event_id"]]["status"] == "Ongoing"
        assert live_map[r_prev_year.json()["event_id"]]["status"] == "Completed"
        assert live_map[r_prev_month.json()["event_id"]]["status"] == "Completed"
        assert live_map[r_ended_recent.json()["event_id"]]["status"] == "Completed"
        # Existing past events EVT-001..EVT-021 (before 2026-11-28) must be Completed now
        for eid in ("EVT-007", "EVT-008", "EVT-018", "EVT-019"):
            if eid in live_map:
                assert live_map[eid]["status"] == "Completed", f"Past event {eid} should be Completed: {live_map[eid]}"
    finally:
        for tmp_eid in rt_temp_ids:
            client.delete(f"/api/events/{tmp_eid}", headers=admin_crud_headers)

    print("[PASS] 31. Real-Time Calendar & Duration Lifecycle: Past year/month/day duration elapsed -> Completed; active multi-day duration -> Ongoing")

    # =====================================================================
    # 32. SECURITY, OWNERSHIP, INPUT BOUNDS & COLLISION HARDENING
    # =====================================================================
    # 1) Block unauthenticated and student calls to /api/users/switch and /api/users/list
    assert client.post("/api/users/switch", json={"usn": "ADMIN01"}).status_code == 403
    assert client.post("/api/users/switch", json={"usn": "ADMIN01"}, headers=st_headers).status_code == 403
    assert client.get("/api/users/list").status_code == 403
    assert client.get("/api/users/list", headers=st_headers).status_code == 403
    assert client.get("/api/users/list", headers=admin_crud_headers).status_code == 200

    # 2) Block public self-registration as admin
    admin_reg_attempt = client.post("/api/auth/signup", json={
        "name": "Fake Admin", "email": "fake.admin@klsvdit.edu.in",
        "password": "password123", "department": "CSE", "year": 0, "role": "admin"
    })
    assert admin_reg_attempt.status_code == 403

    # 3) Ticket pass ownership / IDOR protection
    assert client.get(f"/api/tickets/{reg_id}").status_code == 401
    other_stu_login = client.post("/api/auth/login", json={
        "identifier": "student@klsvdit.edu.in", "password": "pass123", "role": "student"
    })
    assert other_stu_login.status_code == 200
    other_stu_headers = {"Authorization": f"Bearer {other_stu_login.json()['token']}"}
    assert client.get(f"/api/tickets/{reg_id}", headers=other_stu_headers).status_code == 403
    assert client.get(f"/api/tickets/{reg_id}", headers=st_headers).status_code == 200
    assert client.get(f"/api/tickets/{reg_id}", headers=admin_crud_headers).status_code == 200

    # 4) UPI verification auth, cross-user guard, simulateSuccess=False enforcement, & capacity guard
    assert client.post("/api/payments/upi/verify", json={"orderId": order_data["order_id"], "simulateSuccess": True}).status_code == 401
    time.sleep(3.1)
    decline_order_res = client.post("/api/payments/upi/create-order", json={
        "eventId": active_eid, "quantity": 1, "ticketType": "Standard", "idDocumentId": stu_primary_doc_id
    }, headers=st_headers)
    assert decline_order_res.status_code == 200
    decline_oid = decline_order_res.json()["order_id"]
    assert client.get(f"/api/payments/upi/order/{decline_oid}").status_code == 401
    assert client.get(f"/api/payments/upi/order/{decline_oid}", headers=other_stu_headers).status_code == 403
    assert client.post("/api/payments/upi/verify", json={
        "orderId": decline_oid, "simulateSuccess": True
    }, headers=other_stu_headers).status_code == 403
    decline_verify = client.post("/api/payments/upi/verify", json={
        "orderId": decline_oid, "simulateSuccess": False
    }, headers=st_headers)
    assert decline_verify.status_code == 400
    assert client.get(f"/api/payments/upi/order/{decline_oid}", headers=st_headers).json()["payment_status"] == "FAILED"

    # Over-capacity UPI order blocked on a 1-seat event when quantity=2 is requested
    cap_evt_res = client.post("/api/events", json={
        "title": "Single Seat Audit", "category": "Webinar", "department": "CSE",
        "venue": "Desk 1", "venue_capacity": 1,
        "start_date": (rt_now + timedelta(days=3)).strftime("%Y-%m-%d"), "time": "10:00 AM", "duration_hours": 2, "fee": 50.0
    }, headers=admin_crud_headers)
    assert cap_evt_res.status_code == 200
    cap_eid = cap_evt_res.json()["event_id"]
    try:
        cap_stu_doc_id = upload_test_id(other_stu_headers, "college_id", "cap_student_clg.png")
        cap_block = client.post("/api/payments/upi/create-order", json={
            "eventId": cap_eid, "quantity": 2, "ticketType": "Standard", "idDocumentId": cap_stu_doc_id
        }, headers=other_stu_headers)
        assert cap_block.status_code == 400
    finally:
        client.delete(f"/api/events/{cap_eid}", headers=admin_crud_headers)

    # 5) Notifications mark-read auth, SUS range bounds, pricing bounds, feedback collision/bounds
    assert client.post("/api/notifications/mark-read/1").status_code == 401
    assert client.post("/api/system/sus", json={"answers": [9, 1, 5, 1, 5, 1, 5, 1, 5, 1]}, headers=st_headers).status_code == 400
    assert client.post("/api/pricing/calculate", json={"eventId": "EVT-001", "quantity": 0}).status_code == 422
    assert client.post("/api/events", json={
        "title": "Neg Fee", "category": "Webinar", "department": "CSE",
        "venue": "Hall", "venue_capacity": 50, "start_date": future_date_str, "fee": -25.0
    }, headers=admin_crud_headers).status_code == 400
    assert client.post("/api/events/EVT-999/feedback", json={"rating": 5, "review_text": "Missing event"}, headers=st_headers).status_code == 404
    assert client.post("/api/events/EVT-001/feedback", json={"rating": 99, "review_text": "Bad rating"}, headers=st_headers).status_code == 400

    # Ensure escapeHtml covers all card/ticket/notification templates in static/js/app.js
    with open(os.path.join(BASE_DIR, "static", "js", "app.js"), "r", encoding="utf-8") as f:
        latest_app_js = f.read()
    assert "${escapeHtml(e.title)}" in latest_app_js and "openFeedbackModalFromBtn" in latest_app_js

    print("[PASS] 32. Security & Validation Hardening: Auth/IDOR guards, signup admin block, UPI decline/capacity, feedback/SUS bounds, & XSS escaping verified")

    # 33. Admin Account Provisioning Inside Admin & Login Create-Account Removal
    with open(os.path.join(BASE_DIR, "static", "index.html"), "r", encoding="utf-8") as f:
        latest_index_html = f.read()
    assert 'id="admin-open-create-account-btn"' in latest_index_html
    assert 'id="create-account-modal"' in latest_index_html
    assert 'id="auth-mode-switcher"' in latest_index_html
    assert 'id="auth-toggle-row"' in latest_index_html
    assert "openCreateAccountModal" in latest_app_js and "handleAdminCreateAccount" in latest_app_js
    assert 'currentAuthPortal === "faculty"' in latest_app_js

    assert client.get("/api/admin/accounts").status_code == 403
    assert client.get("/api/admin/accounts", headers=st_headers).status_code == 403
    assert client.post("/api/admin/accounts", json={
        "role": "admin", "name": "Blocked Student", "email": "blocked_stu@klsvdit.edu.in", "password": "password123"
    }, headers=st_headers).status_code == 403
    assert client.post("/api/admin/accounts", json={
        "role": "admin", "name": "Blocked Faculty", "email": "blocked_fac@klsvdit.edu.in", "password": "password123"
    }, headers=fac_headers).status_code == 403

    new_adm_id = f"ADM-{uuid.uuid4().hex[:6].upper()}"
    new_adm_email = f"{new_adm_id.lower()}@klsvdit.edu.in"
    create_adm_res = client.post("/api/admin/accounts", json={
        "role": "admin",
        "name": "Provisioned Lab Admin",
        "usn": new_adm_id,
        "email": new_adm_email,
        "password": "admintest99",
        "department": "CSE",
        "post": "Lab Admin Lead"
    }, headers=admin_crud_headers)
    assert create_adm_res.status_code == 200, f"Admin creation inside Admin failed: {create_adm_res.text}"
    create_adm_json = create_adm_res.json()
    assert create_adm_json["success"] is True
    assert create_adm_json["user"]["usn"] == new_adm_id
    assert create_adm_json["user"]["role"] == "admin"
    assert "password" not in create_adm_json["user"]

    list_adm_res = client.get("/api/admin/accounts", headers=admin_crud_headers)
    assert list_adm_res.status_code == 200
    list_adm_json = list_adm_res.json()
    listed_usns = [a["usn"] for a in list_adm_json["accounts"]]
    assert new_adm_id in listed_usns
    assert "FACULTY01" not in listed_usns and "2VD24CI059" not in listed_usns
    assert all("password" not in a for a in list_adm_json["accounts"])
    assert list_adm_json["summary"]["admins"] >= 1

    adm_login_res = client.post("/api/auth/login", json={
        "identifier": new_adm_email,
        "password": "admintest99",
        "role": "faculty"
    })
    assert adm_login_res.status_code == 200, f"Provisioned admin login failed: {adm_login_res.text}"
    assert adm_login_res.json()["user"]["usn"] == new_adm_id
    assert adm_login_res.json()["user"]["role"] == "admin"

    conn = get_connection()
    cur = conn.cursor()
    try:
        adm_er = cur.execute("SELECT admin_id, post FROM admins WHERE admin_id = ?", (new_adm_id,)).fetchone()
        assert adm_er and adm_er["post"] == "Lab Admin Lead"
    finally:
        cur.execute("DELETE FROM sessions WHERE usn = ?", (new_adm_id,))
        cur.execute("DELETE FROM notifications WHERE usn = ?", (new_adm_id,))
        cur.execute("DELETE FROM admins WHERE admin_id = ?", (new_adm_id,))
        cur.execute("DELETE FROM users WHERE usn = ?", (new_adm_id,))
        assert cur.execute("PRAGMA foreign_key_check").fetchall() == []
        conn.commit()
        conn.close()

    print(f"[PASS] 33. Admin Account Provisioning Inside Admin & Login Create-Account Removal ({new_adm_id})")

    # 34. Admin Account Deletion & Cascade RBAC Guards
    with open(os.path.join(BASE_DIR, "static", "index.html"), "r", encoding="utf-8") as f:
        latest_index_html = f.read()
    with open(os.path.join(BASE_DIR, "static", "js", "app.js"), "r", encoding="utf-8") as f:
        latest_app_js_34 = f.read()
    assert 'id="delete-account-modal"' in latest_index_html
    assert 'id="da-confirm-btn"' in latest_index_html
    assert 'id="admin-accounts-role-filter"' in latest_index_html
    assert 'id="admin-accounts-search"' in latest_index_html
    assert '/static/js/app.js?v=20261129a' in latest_index_html
    assert 'id="tab-btn-registrations"' in latest_index_html and 'id="tab-registrations"' in latest_index_html
    assert 'id="booking-college-input"' in latest_index_html
    assert 'id="ce-min-tickets"' in latest_index_html and 'id="ce-max-tickets"' in latest_index_html
    assert 'id="booking-id-upload-section"' in latest_index_html and 'id="booking-id-doc-type"' in latest_index_html
    assert 'id="slots-full-modal"' not in latest_index_html
    assert "loadRegistrationRoster" in latest_app_js_34 and "downloadRegistrationRoster" in latest_app_js_34
    assert "openDeleteAccountModal" in latest_app_js_34 and "confirmDeleteAccountAction" in latest_app_js_34
    assert "openSlotsFullPopup" not in latest_app_js_34 and "toggleWaitlistFromPopup" not in latest_app_js_34
    assert "closeDeleteAccountModal" in latest_app_js_34 and "debouncedLoadAdminAccounts" in latest_app_js_34

    del_adm_id = f"ADM-{uuid.uuid4().hex[:6].upper()}"
    del_adm_email = f"{del_adm_id.lower()}@klsvdit.edu.in"
    assert client.post("/api/admin/accounts", json={
        "role": "admin", "name": "Temp Disposable Admin", "usn": del_adm_id,
        "email": del_adm_email, "password": "admdelete99", "department": "CSE", "post": "Temp Coordinator"
    }, headers=admin_crud_headers).status_code == 200

    # RBAC and protection guards
    assert client.delete(f"/api/admin/accounts/{del_adm_id}").status_code == 403
    assert client.delete(f"/api/admin/accounts/{del_adm_id}", headers=st_headers).status_code == 403
    assert client.delete(f"/api/admin/accounts/{del_adm_id}", headers=fac_headers).status_code == 403
    assert client.delete("/api/admin/accounts/ADMIN01", headers=admin_crud_headers).status_code == 400
    assert client.delete("/api/admin/accounts/FACULTY01", headers=admin_crud_headers).status_code == 403
    assert client.delete("/api/admin/accounts/2VD24CI059", headers=admin_crud_headers).status_code == 403
    assert client.delete("/api/admin/accounts/DOES_NOT_EXIST_999", headers=admin_crud_headers).status_code == 404

    # Sign in as disposable Admin and create an event owned by it
    del_adm_login = client.post("/api/auth/login", json={
        "identifier": del_adm_email, "password": "admdelete99", "role": "faculty"
    })
    assert del_adm_login.status_code == 200
    del_adm_headers = {"Authorization": f"Bearer {del_adm_login.json()['token']}"}

    owner_evt_res = client.post("/api/events", json={
        "title": "Temp Admin Ownership Transfer Event",
        "category": "Workshop",
        "department": "CSE",
        "venue": "Lab 1",
        "venue_capacity": 60,
        "start_date": (datetime.now() + timedelta(days=20)).strftime("%Y-%m-%d"),
        "event_duration": 3,
        "fee": 0.0,
        "status": "Upcoming"
    }, headers=del_adm_headers)
    assert owner_evt_res.status_code == 200
    owner_eid = owner_evt_res.json()["event_id"]
    assert owner_evt_res.json()["created_by_admin_id"] == del_adm_id

    # Delete disposable Admin -> session revoked & event ownership reassigned to surviving Admin
    del_adm_exec = client.delete(f"/api/admin/accounts/{del_adm_id}", headers=admin_crud_headers)
    assert del_adm_exec.status_code == 200, f"Admin account delete failed: {del_adm_exec.text}"
    assert del_adm_exec.json()["deleted_account_id"] == del_adm_id
    assert client.get("/api/auth/me", headers=del_adm_headers).json()["role"] == "guest"

    evt_after = client.get(f"/api/events/{owner_eid}", headers=admin_crud_headers)
    assert evt_after.status_code == 200
    assert evt_after.json()["created_by_admin_id"] != del_adm_id
    assert client.delete(f"/api/events/{owner_eid}", headers=admin_crud_headers).status_code == 200

    # Create student -> register for EVT-001 -> search via ?role=student&search= -> delete & check count decrement
    del_stu_id = f"STU-{uuid.uuid4().hex[:6].upper()}"
    del_stu_email = f"{del_stu_id.lower()}@klsvdit.edu.in"
    assert client.post("/api/admin/accounts", json={
        "role": "student", "name": "Temp Disposable Student", "usn": del_stu_id,
        "email": del_stu_email, "password": "studelete99", "department": "CSE", "year": 3
    }, headers=admin_crud_headers).status_code == 200

    stu_login = client.post("/api/auth/login", json={
        "identifier": del_stu_email, "password": "studelete99", "role": "student"
    })
    assert stu_login.status_code == 200
    del_stu_headers = {"Authorization": f"Bearer {stu_login.json()['token']}"}

    before_cnt = client.get(f"/api/events/{active_eid}", headers=admin_crud_headers).json()["registered_count"]
    del_stu_doc_id = upload_test_id(del_stu_headers, "college_id", "del_student_clg.png")
    assert client.post(f"/api/events/{active_eid}/register", json={"idDocumentId": del_stu_doc_id}, headers=del_stu_headers).status_code == 200
    assert client.get(f"/api/events/{active_eid}", headers=admin_crud_headers).json()["registered_count"] == before_cnt + 1

    filtered_stu = client.get(f"/api/admin/accounts?role=student&search={del_stu_id}", headers=admin_crud_headers)
    assert filtered_stu.status_code == 200
    assert [a["usn"] for a in filtered_stu.json()["accounts"]] == [del_stu_id]

    del_stu_exec = client.delete(f"/api/admin/accounts/{del_stu_id}", headers=admin_crud_headers)
    assert del_stu_exec.status_code == 200
    assert client.get(f"/api/events/{active_eid}", headers=admin_crud_headers).json()["registered_count"] == before_cnt
    assert client.get("/api/auth/me", headers=del_stu_headers).json()["role"] == "guest"
    assert client.post("/api/auth/login", json={
        "identifier": del_stu_email, "password": "studelete99", "role": "student"
    }).status_code == 401

    conn = get_connection()
    cur = conn.cursor()
    try:
        assert cur.execute("SELECT COUNT(*) FROM users WHERE usn IN (?, ?)", (del_adm_id, del_stu_id)).fetchone()[0] == 0
        assert cur.execute("SELECT COUNT(*) FROM admins WHERE admin_id = ?", (del_adm_id,)).fetchone()[0] == 0
        assert cur.execute("SELECT COUNT(*) FROM students WHERE usn = ?", (del_stu_id,)).fetchone()[0] == 0
        assert cur.execute("SELECT COUNT(*) FROM registrations WHERE usn = ?", (del_stu_id,)).fetchone()[0] == 0
        assert cur.execute("SELECT COUNT(*) FROM id_documents WHERE usn = ?", (del_stu_id,)).fetchone()[0] == 0
        assert cur.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        conn.close()

    print(f"[PASS] 34. Admin Account Deletion & Cascade RBAC Guards ({del_adm_id}, {del_stu_id})")

    # 35. Registration Delays (Students & Participants), 5-Min Window, & 5-Min UPI Timeout Popup
    with open(os.path.join(BASE_DIR, "static", "index.html"), "r", encoding="utf-8") as f:
        latest_html_35 = f.read()
    with open(os.path.join(BASE_DIR, "static", "js", "app.js"), "r", encoding="utf-8") as f:
        latest_js_35 = f.read()
    from backend.upi_service import PAYMENT_TIMEOUT_MINUTES
    assert PAYMENT_TIMEOUT_MINUTES == 5
    assert 'id="booking-queue-banner"' in latest_html_35
    assert 'id="booking-timer"' in latest_html_35
    assert 'id="timeout-popup-modal"' in latest_html_35
    assert 'Time Limit Exceeded' in latest_html_35
    assert '05:00' in latest_html_35
    assert 'triggerTimeLimitExceededPopup' in latest_js_35 and '/registration-slot' in latest_js_35

    # Log in external participant to verify participant pacing delay & 5-min window
    part_login_35 = client.post("/api/auth/login", json={
        "identifier": "participant@gmail.com", "password": "part123", "role": "participant"
    })
    assert part_login_35.status_code == 200
    part_headers_35 = {"Authorization": f"Bearer {part_login_35.json()['token']}"}

    # All users receive a 300s (5-min) window; students/participants get 4s UI queue delay, admin gets 0s
    stu_slot_res = client.post(f"/api/events/{active_eid}/registration-slot", headers=st_headers)
    part_slot_res = client.post(f"/api/events/{active_eid}/registration-slot", headers=part_headers_35)
    adm_slot_res = client.post(f"/api/events/{active_eid}/registration-slot", headers=admin_crud_headers)
    assert stu_slot_res.status_code == 200 and stu_slot_res.json()["queue_delay_seconds"] == 4 and stu_slot_res.json()["window_seconds"] == 300
    assert part_slot_res.status_code == 200 and part_slot_res.json()["queue_delay_seconds"] == 4 and part_slot_res.json()["window_seconds"] == 300
    assert adm_slot_res.status_code == 200 and adm_slot_res.json()["queue_delay_seconds"] == 0 and adm_slot_res.json()["window_seconds"] == 300
    stu_slot_id = stu_slot_res.json()["slot_id"]
    part_slot_id = part_slot_res.json()["slot_id"]
    adm_slot_id = adm_slot_res.json()["slot_id"]

    # Server pacing delay (>= 0.7s) + burst cooldown HTTP 429 guard for participants & students
    part35_doc_id = upload_test_id(part_headers_35, "aadhaar", "part35_aadhaar.png")
    t0 = time.monotonic()
    first_part_order = client.post("/api/payments/upi/create-order", json={
        "eventId": active_eid, "quantity": 1, "ticketType": "Standard", "slotId": part_slot_id, "idDocumentId": part35_doc_id
    }, headers=part_headers_35)
    elapsed_delay = time.monotonic() - t0
    assert first_part_order.status_code == 200, f"Participant order failed: {first_part_order.text}"
    assert elapsed_delay >= 0.7, f"Expected server pacing delay >= 0.7s, got {elapsed_delay:.3f}s"
    first_part_oid = first_part_order.json()["order_id"]

    # Immediate repeat attempt by same participant within cooldown -> HTTP 429 + Retry-After
    burst_429 = client.post("/api/payments/upi/create-order", json={
        "eventId": active_eid, "quantity": 1, "ticketType": "Standard"
    }, headers=part_headers_35)
    assert burst_429.status_code == 429 and "Retry-After" in burst_429.headers

    # 5-min UPI timeout duration & server HTTP 408 rejection when expired
    assert first_part_order.json()["timeout_seconds"] == 300
    part_exp_dt = datetime.strptime(first_part_order.json()["expires_at"][:19], "%Y-%m-%d %H:%M:%S")
    delta_secs = (part_exp_dt - datetime.now()).total_seconds()
    assert 240 <= delta_secs <= 305, f"Expected ~5 min UPI timeout, got {delta_secs}s"

    # Expired registration slot (5-min window exceeded) returns HTTP 408 "Time Limit Exceeded"
    conn = get_connection()
    cur = conn.cursor()
    expired_str = (datetime.now() - timedelta(minutes=2)).strftime("%Y-%m-%d %H:%M:%S")
    cur.execute("UPDATE registration_slots SET expires_at = ? WHERE slot_id = ?", (expired_str, adm_slot_id))
    cur.execute("UPDATE upi_orders SET expires_at = ? WHERE order_id = ?", (expired_str, first_part_oid))
    conn.commit()
    conn.close()

    slot_timeout_res = client.post("/api/payments/upi/create-order", json={
        "eventId": active_eid, "quantity": 1, "ticketType": "Standard", "slotId": adm_slot_id
    }, headers=admin_crud_headers)
    assert slot_timeout_res.status_code == 408
    assert "Time Limit Exceeded" in slot_timeout_res.json()["detail"]

    upi_timeout_res = client.post("/api/payments/upi/verify", json={
        "orderId": first_part_oid, "simulateSuccess": True
    }, headers=part_headers_35)
    assert upi_timeout_res.status_code == 408
    assert "Time Limit Exceeded" in upi_timeout_res.json()["detail"]
    assert client.get(f"/api/payments/upi/order/{first_part_oid}", headers=part_headers_35).json()["payment_status"] == "FAILED"

    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute("DELETE FROM registration_slots WHERE slot_id IN (?, ?, ?)", (stu_slot_id, part_slot_id, adm_slot_id))
        cur.execute("DELETE FROM payments WHERE upi_ref_id = ?", (first_part_oid,))
        cur.execute("DELETE FROM upi_orders WHERE order_id = ?", (first_part_oid,))
        assert cur.execute("PRAGMA foreign_key_check").fetchall() == []
        conn.commit()
    finally:
        conn.close()

    print("[PASS] 35. Registration Delays, 5-Min Window, & 5-Min UPI Timeout Popup verified")

    # 36. All Roles (Student, Participant, Faculty, Admin) Cannot Register for Completed Events
    assert "isCompleted && !isFacultyRole()" not in latest_js_35 and "Completed · Closed" in latest_js_35

    # Seeded past event (EVT-001) is Completed -> ALL roles blocked on slot, register, & UPI order
    for blocked_headers in (st_headers, part_headers_35, admin_crud_headers, fac_headers):
        slot_blk = client.post("/api/events/EVT-001/registration-slot", headers=blocked_headers)
        reg_blk = client.post("/api/events/EVT-001/register", headers=blocked_headers)
        ord_blk = client.post("/api/payments/upi/create-order", json={
            "eventId": "EVT-001", "quantity": 1, "ticketType": "Standard"
        }, headers=blocked_headers)
        assert slot_blk.status_code == 400 and "completed" in slot_blk.json()["detail"].lower()
        assert reg_blk.status_code == 400 and "completed" in reg_blk.json()["detail"].lower()
        assert ord_blk.status_code == 400 and "completed" in ord_blk.json()["detail"].lower()

    # Dynamic elapsed event transitions to Completed and immediately blocks all roles
    past_evt_res = client.post("/api/events", json={
        "title": "Elapsed Completed Audit Event",
        "category": "Seminar / Guest Lecture",
        "department": "CSE",
        "venue": "Room 101",
        "venue_capacity": 50,
        "start_date": (datetime.now() - timedelta(days=2)).strftime("%Y-%m-%d"),
        "time": "10:00 AM",
        "duration_hours": 2,
        "fee": 75.0,
        "status": "Upcoming"
    }, headers=admin_crud_headers)
    assert past_evt_res.status_code == 200
    past_eid = past_evt_res.json()["event_id"]
    assert past_evt_res.json()["status"] == "Completed"
    try:
        # ALL roles are blocked from registering for Completed events
        for blocked_hdr in (st_headers, part_headers_35, admin_crud_headers, fac_headers):
            assert client.post(f"/api/events/{past_eid}/registration-slot", headers=blocked_hdr).status_code == 400
            assert client.post(f"/api/events/{past_eid}/register", headers=blocked_hdr).status_code == 400
            assert client.post("/api/payments/upi/create-order", json={
                "eventId": past_eid, "quantity": 1, "ticketType": "Standard"
            }, headers=blocked_hdr).status_code == 400
    finally:
        client.delete(f"/api/events/{past_eid}", headers=admin_crud_headers)
        client.delete(f"/api/events/{active_eid}", headers=admin_crud_headers)

    conn = get_connection()
    cur = conn.cursor()
    assert cur.execute("PRAGMA foreign_key_check").fetchall() == []
    conn.close()

    print("[PASS] 36. Completed Event Guard: ALL roles blocked from Completed events")

    # 37. Waitlist Removal, Admin Min-Max Tickets Per Person, & Student/Participant ID Image Verification
    t37_suffix = uuid.uuid4().hex[:6].upper()
    t37_stu_id = f"2VD24TL{t37_suffix}"
    t37_prt_id = f"PRT-TL{t37_suffix}"
    t37_fac_id = f"FAC-TL{t37_suffix}"
    t37_temp_accounts = []
    t37_temp_events = []

    try:
        # 1) Confirm deprecated waitlist table and endpoints are completely removed
        conn = get_connection()
        wl_table = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='event_waitlist'").fetchone()
        conn.close()
        assert wl_table is None, "Deprecated event_waitlist table should be dropped"
        assert client.get("/api/events/EVT-001/waitlist", headers=admin_headers).status_code in (404, 405)
        assert client.post("/api/events/EVT-001/waitlist", headers=admin_headers).status_code in (404, 405)
        assert client.delete("/api/events/EVT-001/waitlist", headers=admin_headers).status_code in (404, 405)

        for acc_spec in (
            {"role": "student", "name": "TL Student", "usn": t37_stu_id, "email": f"{t37_stu_id.lower()}@klsvdit.edu.in", "password": "tlpass123", "department": "CSE", "year": 3},
            {"role": "participant", "name": "TL Participant", "usn": t37_prt_id, "email": f"{t37_prt_id.lower()}@gmail.com", "password": "tlpass123", "department": "External"},
            {"role": "faculty", "name": "TL Faculty", "usn": t37_fac_id, "email": f"{t37_fac_id.lower()}@klsvdit.edu.in", "password": "tlpass123", "department": "CSE", "post": "Coordinator"},
        ):
            cr = client.post("/api/admin/accounts", json=acc_spec, headers=admin_headers)
            assert cr.status_code == 200, f"Test 37 account creation failed: {cr.text}"
            t37_temp_accounts.append(acc_spec["usn"])

        def _t37_login(ident: str, portal_role: str):
            r = client.post("/api/auth/login", json={"identifier": ident, "password": "tlpass123", "role": portal_role})
            assert r.status_code == 200, f"Test 37 login failed: {r.text}"
            return {"Authorization": f"Bearer {r.json()['token']}"}

        t37_stu_hdrs = _t37_login(t37_stu_id, "student")
        t37_prt_hdrs = _t37_login(t37_prt_id, "participant")
        t37_fac_hdrs = _t37_login(t37_fac_id, "faculty")

        t37_future = (datetime.now() + timedelta(days=12)).strftime("%Y-%m-%d")

        # 2) Admin min/max validation guards
        base_bounds_payload = {
            "title": f"Bounds Check {t37_suffix}",
            "category": "Technical Workshop",
            "department": "CSE",
            "venue": "Auditorium B",
            "venue_capacity": 10,
            "start_date": t37_future,
            "time": "10:00 AM",
            "duration_hours": 3,
            "fee": 0.0,
            "status": "Upcoming",
        }
        assert client.post("/api/events", json={**base_bounds_payload, "min_tickets_per_user": 0, "max_tickets_per_user": 3}, headers=admin_headers).status_code == 400
        assert client.post("/api/events", json={**base_bounds_payload, "min_tickets_per_user": 5, "max_tickets_per_user": 2}, headers=admin_headers).status_code == 400
        assert client.post("/api/events", json={**base_bounds_payload, "venue_capacity": 4, "min_tickets_per_user": 6, "max_tickets_per_user": 8}, headers=admin_headers).status_code == 400

        # Create bounded Free (min=2, max=4) and Paid (min=2, max=3) events
        free_evt_res = client.post("/api/events", json={
            **base_bounds_payload, "title": f"TL Free {t37_suffix}", "min_tickets_per_user": 2, "max_tickets_per_user": 4
        }, headers=admin_headers)
        assert free_evt_res.status_code == 200, free_evt_res.text
        tl_free_eid = free_evt_res.json()["event_id"]
        assert free_evt_res.json()["min_tickets_per_user"] == 2 and free_evt_res.json()["max_tickets_per_user"] == 4
        t37_temp_events.append(tl_free_eid)

        paid_evt_res = client.post("/api/events", json={
            **base_bounds_payload, "title": f"TL Paid {t37_suffix}", "fee": 100.0, "min_tickets_per_user": 2, "max_tickets_per_user": 3
        }, headers=admin_headers)
        assert paid_evt_res.status_code == 200, paid_evt_res.text
        tl_paid_eid = paid_evt_res.json()["event_id"]
        t37_temp_events.append(tl_paid_eid)

        # 3) ID upload validation & role restrictions
        assert client.post(
            "/api/registrations/upload-id",
            data={"doc_type": "college_id"},
            files={"file": ("id.png", SAMPLE_PNG_BYTES, "image/png")},
        ).status_code == 401
        assert client.post(
            "/api/registrations/upload-id",
            data={"doc_type": "college_id"},
            files={"file": ("fake.svg", b"<svg>bad</svg>", "image/svg+xml")},
            headers=t37_stu_hdrs,
        ).status_code == 400
        # Student cannot choose Aadhaar/PAN/Govt ID
        for bad_stu_doc in ("aadhaar", "pan", "govt_id"):
            r_bad_type = client.post(
                "/api/registrations/upload-id",
                data={"doc_type": bad_stu_doc},
                files={"file": ("bad.png", SAMPLE_PNG_BYTES, "image/png")},
                headers=t37_stu_hdrs,
            )
            assert r_bad_type.status_code == 400, f"Expected 400 for student uploading {bad_stu_doc}"

        # Student uploads College ID; Participant uploads all 4 accepted ID types
        stu_clg_doc_id = upload_test_id(t37_stu_hdrs, "college_id", "student_clg.png")
        prt_doc_ids = {
            dtype: upload_test_id(t37_prt_hdrs, dtype, f"part_{dtype}.png")
            for dtype in ("aadhaar", "pan", "govt_id", "college_id")
        }

        # Document access IDOR protection (other student 403; owner & admin 200)
        assert client.get(f"/api/registrations/id-document/{stu_clg_doc_id}", headers=t37_prt_hdrs).status_code == 403
        own_doc_res = client.get(f"/api/registrations/id-document/{stu_clg_doc_id}", headers=t37_stu_hdrs)
        assert own_doc_res.status_code == 200 and own_doc_res.content == SAMPLE_PNG_BYTES
        assert client.get(f"/api/registrations/id-document/{stu_clg_doc_id}", headers=admin_headers).status_code == 200

        # Student & Participant blocked without ID or with someone else's ID doc
        assert client.post(f"/api/events/{tl_free_eid}/register", json={"quantity": 2}, headers=t37_stu_hdrs).status_code == 400
        time.sleep(3.1)
        assert client.post(f"/api/events/{tl_free_eid}/register", json={"quantity": 2, "idDocumentId": prt_doc_ids["aadhaar"]}, headers=t37_stu_hdrs).status_code == 403
        assert client.post(f"/api/events/{tl_free_eid}/register", json={"quantity": 2}, headers=t37_prt_hdrs).status_code == 400

        # 4) Free event min/max per user enforcement (Faculty exempt for 1 person, but qty > 1 requires other-member IDs)
        # Min=2 blocks qty=1; Max=4 blocks qty=5
        assert client.post(f"/api/events/{tl_free_eid}/register", json={"quantity": 1}, headers=t37_fac_hdrs).status_code == 400
        assert client.post(f"/api/events/{tl_free_eid}/register", json={"quantity": 5}, headers=t37_fac_hdrs).status_code == 400
        assert client.post(f"/api/events/{tl_free_eid}/register", json={"quantity": 2}, headers=t37_fac_hdrs).status_code == 400

        fac_m1_doc = upload_test_id(t37_fac_hdrs, "aadhaar", "fac_m1.png", is_other_member=True)
        fac_m2_doc = upload_test_id(t37_fac_hdrs, "pan", "fac_m2.png", is_other_member=True)

        # Faculty registers 2 passes (with member #2 ID upload), then 2 more (reaches max=4), then 5th blocked
        fac_r1 = client.post(f"/api/events/{tl_free_eid}/register", json={"quantity": 2, "memberDocIds": [fac_m1_doc]}, headers=t37_fac_hdrs)
        assert fac_r1.status_code == 200 and fac_r1.json()["quantity"] == 2 and len(fac_r1.json()["registrations"]) == 2
        fac_r2 = client.post(f"/api/events/{tl_free_eid}/register", json={"quantity": 2, "memberDocIds": [fac_m2_doc]}, headers=t37_fac_hdrs)
        assert fac_r2.status_code == 200 and fac_r2.json()["quantity"] == 2
        assert client.post(f"/api/events/{tl_free_eid}/register", json={"quantity": 1}, headers=t37_fac_hdrs).status_code == 400

        # Student registers 2 passes on free event with College ID + Member #2 ID -> ID metadata attached to passes
        stu_m2_doc = upload_test_id(t37_stu_hdrs, "govt_id", "stu_m2.png", is_other_member=True)
        time.sleep(3.1)
        assert client.post(f"/api/events/{tl_free_eid}/register", json={"quantity": 2, "idDocumentId": stu_clg_doc_id}, headers=t37_stu_hdrs).status_code == 400
        time.sleep(3.1)
        stu_r1 = client.post(f"/api/events/{tl_free_eid}/register", json={
            "quantity": 2, "idDocumentId": stu_clg_doc_id, "memberDocIds": [stu_m2_doc]
        }, headers=t37_stu_hdrs)
        assert stu_r1.status_code == 200, stu_r1.text
        assert stu_r1.json()["quantity"] == 2 and stu_r1.json()["id_doc_type"] == "college_id"
        tkt_detail = client.get(f"/api/tickets/{stu_r1.json()['reg_id']}", headers=t37_stu_hdrs).json()
        assert tkt_detail["id_doc_id"] == stu_clg_doc_id and tkt_detail["id_doc_label"] == "College ID Card"

        # 5) Paid event min=2, max=3 per user + Participant PAN/Govt ID verification + Other Member ID
        prt_m2_doc = upload_test_id(t37_prt_hdrs, "college_id", "prt_m2.png", is_other_member=True)
        time.sleep(3.1)
        assert client.post("/api/payments/upi/create-order", json={
            "eventId": tl_paid_eid, "quantity": 1, "ticketType": "Standard", "idDocumentId": prt_doc_ids["pan"]
        }, headers=t37_prt_hdrs).status_code == 400
        time.sleep(3.1)
        assert client.post("/api/payments/upi/create-order", json={
            "eventId": tl_paid_eid, "quantity": 4, "ticketType": "Standard", "idDocumentId": prt_doc_ids["pan"]
        }, headers=t37_prt_hdrs).status_code == 400

        time.sleep(3.1)
        prt_ord1 = client.post("/api/payments/upi/create-order", json={
            "eventId": tl_paid_eid, "quantity": 2, "ticketType": "Standard",
            "idDocumentId": prt_doc_ids["pan"], "memberDocIds": [prt_m2_doc]
        }, headers=t37_prt_hdrs)
        assert prt_ord1.status_code == 200, prt_ord1.text
        prt_ver1 = client.post("/api/payments/upi/verify", json={
            "orderId": prt_ord1.json()["order_id"], "simulateSuccess": True
        }, headers=t37_prt_hdrs)
        assert prt_ver1.status_code == 200 and len(prt_ver1.json()["registrations"]) == 2
        assert client.get(f"/api/tickets/{prt_ver1.json()['reg_id']}", headers=t37_prt_hdrs).json()["id_doc_type"] == "pan"

        # Exceeding max=3 (already has 2, requesting 2 -> 4 > 3) rejected cleanly; 1 succeeds (total 3)
        time.sleep(3.1)
        assert client.post("/api/payments/upi/create-order", json={
            "eventId": tl_paid_eid, "quantity": 2, "ticketType": "Standard", "idDocumentId": prt_doc_ids["govt_id"]
        }, headers=t37_prt_hdrs).status_code == 400
        time.sleep(3.1)
        prt_ord2 = client.post("/api/payments/upi/create-order", json={
            "eventId": tl_paid_eid, "quantity": 1, "ticketType": "Standard", "idDocumentId": prt_doc_ids["govt_id"]
        }, headers=t37_prt_hdrs)
        assert prt_ord2.status_code == 200, prt_ord2.text
        prt_ver2 = client.post("/api/payments/upi/verify", json={
            "orderId": prt_ord2.json()["order_id"], "simulateSuccess": True
        }, headers=t37_prt_hdrs)
        assert prt_ver2.status_code == 200

        # Updating event bounds via PUT persists min_tickets_per_user / max_tickets_per_user
        upd_bounds = client.put(f"/api/events/{tl_free_eid}", json={
            **base_bounds_payload, "title": f"TL Free {t37_suffix}", "min_tickets_per_user": 1, "max_tickets_per_user": 6
        }, headers=admin_headers)
        assert upd_bounds.status_code == 200
        assert upd_bounds.json()["event"]["min_tickets_per_user"] == 1 and upd_bounds.json()["event"]["max_tickets_per_user"] == 6
    finally:
        for temp_eid in t37_temp_events:
            client.delete(f"/api/events/{temp_eid}", headers=admin_headers)
        for temp_usn in t37_temp_accounts:
            client.delete(f"/api/admin/accounts/{temp_usn}", headers=admin_headers)

    conn = get_connection()
    fk_check = conn.execute("PRAGMA foreign_key_check").fetchall()
    conn.close()
    assert len(fk_check) == 0, f"Foreign key violations detected after teardown: {[dict(r) for r in fk_check]}"

    print("[PASS] 37. Waitlist Removed, Admin Min-Max Ticket Bounds, & Role ID Image Upload verified")

    # 38. Separate Registration & Attendance Tab: Grouped Name/Email/College/Members, Live Auto-Sync, & PDF/Word Exports
    r38_suffix = uuid.uuid4().hex[:6].upper()
    r38_stu_id = f"2VD24RS{r38_suffix}"
    r38_prt_id = f"PRT-RS{r38_suffix}"
    r38_accounts = []
    r38_events = []

    try:
        for acc_spec in (
            {"role": "student", "name": "Roster Student", "usn": r38_stu_id, "email": f"{r38_stu_id.lower()}@klsvdit.edu.in", "password": "rspass123", "department": "CSE", "year": 3},
            {"role": "participant", "name": "Roster Participant", "usn": r38_prt_id, "email": f"{r38_prt_id.lower()}@gmail.com", "password": "rspass123", "department": "External", "college": "MIT Manipal"},
        ):
            cr = client.post("/api/admin/accounts", json=acc_spec, headers=admin_headers)
            assert cr.status_code == 200, cr.text
            r38_accounts.append(acc_spec["usn"])

        r38_stu_tok = client.post("/api/auth/login", json={"identifier": r38_stu_id, "password": "rspass123", "role": "student"}).json()["token"]
        r38_prt_tok = client.post("/api/auth/login", json={"identifier": r38_prt_id, "password": "rspass123", "role": "participant"}).json()["token"]
        r38_stu_hdrs = {"Authorization": f"Bearer {r38_stu_tok}"}
        r38_prt_hdrs = {"Authorization": f"Bearer {r38_prt_tok}"}

        # RBAC check: non-faculty/guest blocked from roster, mark attendance, and export endpoints
        assert client.get("/api/registrations/roster").status_code == 403
        assert client.get("/api/registrations/roster", headers=r38_stu_hdrs).status_code == 403
        assert client.get("/api/registrations/roster", headers=r38_prt_hdrs).status_code == 403
        assert client.get("/api/registrations/roster/export?format=pdf", headers=r38_stu_hdrs).status_code == 403
        assert client.post("/api/registrations/attendance/mark", json={"eventId": "EVT-001", "usn": r38_stu_id, "attended": True}, headers=r38_stu_hdrs).status_code == 403

        r38_future = (datetime.now() + timedelta(days=14)).strftime("%Y-%m-%d")
        ev38_res = client.post("/api/events", json={
            "title": f"Roster Expo {r38_suffix}",
            "category": "Hackathon",
            "department": "CSE",
            "venue": "Main Block",
            "venue_capacity": 20,
            "min_tickets_per_user": 1,
            "max_tickets_per_user": 5,
            "start_date": r38_future,
            "time": "10:00 AM",
            "duration_hours": 4,
            "fee": 50.0,
            "status": "Upcoming",
        }, headers=admin_headers)
        assert ev38_res.status_code == 200, ev38_res.text
        ev38_eid = ev38_res.json()["event_id"]
        r38_events.append(ev38_eid)

        # Register Student (2 members, KLS VDIT, Haliyal) & Participant (3 members, MIT Manipal)
        stu38_doc = upload_test_id(r38_stu_hdrs, "college_id", "stu38_clg.png")
        stu38_m2 = upload_test_id(r38_stu_hdrs, "aadhaar", "stu38_m2.png", is_other_member=True)
        prt38_doc = upload_test_id(r38_prt_hdrs, "aadhaar", "prt38_aadhaar.png")
        prt38_m2 = upload_test_id(r38_prt_hdrs, "pan", "prt38_m2.png", is_other_member=True)
        prt38_m3 = upload_test_id(r38_prt_hdrs, "college_id", "prt38_m3.png", is_other_member=True)

        stu_ord = client.post("/api/payments/upi/create-order", json={
            "eventId": ev38_eid, "quantity": 2, "ticketType": "Standard",
            "idDocumentId": stu38_doc, "memberDocIds": [stu38_m2], "college": "KLS VDIT, Haliyal"
        }, headers=r38_stu_hdrs)
        assert stu_ord.status_code == 200, stu_ord.text
        stu_ver = client.post("/api/payments/upi/verify", json={"orderId": stu_ord.json()["order_id"], "simulateSuccess": True}, headers=r38_stu_hdrs)
        assert stu_ver.status_code == 200

        prt_ord = client.post("/api/payments/upi/create-order", json={
            "eventId": ev38_eid, "quantity": 3, "ticketType": "Standard",
            "idDocumentId": prt38_doc, "memberDocIds": [prt38_m2, prt38_m3], "college": "MIT Manipal"
        }, headers=r38_prt_hdrs)
        assert prt_ord.status_code == 200, prt_ord.text
        prt_ver = client.post("/api/payments/upi/verify", json={"orderId": prt_ord.json()["order_id"], "simulateSuccess": True}, headers=r38_prt_hdrs)
        assert prt_ver.status_code == 200
        prt_qr_tok = prt_ver.json()["qr_token"]

        # Verify initial grouped roster & summary counts update automatically
        roster1 = client.get(f"/api/registrations/roster?event_id={ev38_eid}", headers=admin_headers)
        assert roster1.status_code == 200, roster1.text
        r1 = roster1.json()
        assert r1["summary"]["total_registrants"] == 2
        assert r1["summary"]["total_members"] == 5
        assert r1["summary"]["attended_members"] == 0
        assert r1["summary"]["pending_members"] == 5
        by_usn = {row["usn"]: row for row in r1["rows"]}
        assert by_usn[r38_stu_id]["name"] == "Roster Student" and by_usn[r38_stu_id]["email"] == f"{r38_stu_id.lower()}@klsvdit.edu.in"
        assert by_usn[r38_stu_id]["college"] == "KLS VDIT, Haliyal" and by_usn[r38_stu_id]["member_count"] == 2
        assert by_usn[r38_prt_id]["name"] == "Roster Participant" and by_usn[r38_prt_id]["college"] == "MIT Manipal"
        assert by_usn[r38_prt_id]["member_count"] == 3 and by_usn[r38_prt_id]["attendance_status"] == "Pending"
        rev1 = r1["revision_token"]

        # Admin scans QR pass -> roster reflects Partial (1/3) & new revision_token immediately
        scan_r38 = client.post("/api/attendance/scan", json={"qr_token": prt_qr_tok}, headers=admin_headers)
        assert scan_r38.status_code == 200 and scan_r38.json()["success"] is True
        r2 = client.get(f"/api/registrations/roster?event_id={ev38_eid}", headers=admin_headers).json()
        assert r2["revision_token"] != rev1
        assert r2["summary"]["attended_members"] == 1
        by_usn2 = {row["usn"]: row for row in r2["rows"]}
        assert by_usn2[r38_prt_id]["attended_members"] == 1 and by_usn2[r38_prt_id]["attendance_status"] == "Partial"

        # Direct roster attendance toggle marks all 3 members Attended and syncs actual_turnout
        mark_res = client.post("/api/registrations/attendance/mark", json={
            "eventId": ev38_eid, "usn": r38_prt_id, "attended": True
        }, headers=admin_headers)
        assert mark_res.status_code == 200 and mark_res.json()["actual_turnout"] == 3
        r3 = client.get(f"/api/registrations/roster?event_id={ev38_eid}&attendance=attended&search=Manipal", headers=admin_headers).json()
        assert len(r3["rows"]) == 1 and r3["rows"][0]["attendance_status"] == "Attended" and r3["rows"][0]["attended_members"] == 3

        # Export to PDF (valid PDF 1.4 binary + xref + row content) & invalid format blocked
        assert client.get(f"/api/registrations/roster/export?format=invalid&event_id={ev38_eid}", headers=admin_headers).status_code == 400
        pdf_res = client.get(f"/api/registrations/roster/export?format=pdf&event_id={ev38_eid}", headers=admin_headers)
        assert pdf_res.status_code == 200
        assert pdf_res.headers["content-type"].startswith("application/pdf")
        assert ".pdf" in (pdf_res.headers.get("content-disposition") or "")
        assert pdf_res.content.startswith(b"%PDF-1.4") and b"%%EOF" in pdf_res.content
        assert b"Roster Participant" in pdf_res.content and b"MIT Manipal" in pdf_res.content

        # Export to Word (.docx OOXML ZIP + valid XML structure + attendee fields)
        docx_res = client.get(f"/api/registrations/roster/export?format=docx&event_id={ev38_eid}", headers=admin_headers)
        assert docx_res.status_code == 200
        assert "wordprocessingml.document" in docx_res.headers["content-type"]
        assert ".docx" in (docx_res.headers.get("content-disposition") or "")
        with zipfile.ZipFile(io.BytesIO(docx_res.content), "r") as zf:
            names = set(zf.namelist())
            assert {"[Content_Types].xml", "_rels/.rels", "word/document.xml", "word/styles.xml"}.issubset(names)
            doc_xml = zf.read("word/document.xml").decode("utf-8")
            ET.fromstring(doc_xml)
            assert "Roster Participant" in doc_xml and "MIT Manipal" in doc_xml and "KLS VDIT, Haliyal" in doc_xml
            assert "Attended (3/3)" in doc_xml and "Roster Expo" in doc_xml
    finally:
        for eid in r38_events:
            client.delete(f"/api/events/{eid}", headers=admin_headers)
        for uid in r38_accounts:
            client.delete(f"/api/admin/accounts/{uid}", headers=admin_headers)

    conn = get_connection()
    fk_check_38 = conn.execute("PRAGMA foreign_key_check").fetchall()
    conn.close()
    assert len(fk_check_38) == 0

    print("[PASS] 38. Separate Registrations & Attendance Tab, Real-Time Sync, College/Members, & PDF/Word Exports verified")

    # 39. Analytics Dept Normalization (CSE + Attended Student Depts), Dashboard Tile Removal,
    #     Registered Gmail Broadcasts, Confirmation Emails, & Multi-Member ID Proofs
    with open(os.path.join(BASE_DIR, "static", "index.html"), "r", encoding="utf-8") as f:
        latest_html = f.read()
    with open(os.path.join(BASE_DIR, "static", "js", "app.js"), "r", encoding="utf-8") as f:
        latest_js = f.read()
    for removed_marker in ("Recent Gate Scans", "Gate Activity &amp; Hourly Check-ins", "Hourly Activity Bar Chart", "bento-tile-checkins"):
        assert removed_marker not in latest_html, f"Dashboard marker should be removed from HTML: {removed_marker}"
    assert "bento-tile-checkins" not in latest_js, "Dead bentoTileCheckins reference still in app.js!"
    assert 'id="booking-other-members-id-list"' in latest_html and 'id="bc-event"' in latest_html

    dash39 = client.get("/api/analytics/dashboard", headers=admin_headers).json()
    dept_map39 = {d["department"]: d["count"] for d in dash39["registrations_by_dept"]}
    assert "Faculty CSE" not in dept_map39, f"'Faculty CSE' leaked into analytics: {dept_map39}"
    assert "CSE" in dept_map39 and dept_map39["CSE"] > 0, f"Normalized 'CSE' missing in attended analytics: {dept_map39}"
    for req_dept in ("AI & ML", "CSE", "ECE", "MECH", "CIVIL"):
        assert req_dept in dept_map39 and dept_map39[req_dept] > 0, f"Attended students missing for dept {req_dept}: {dept_map39}"

    t39_suffix = uuid.uuid4().hex[:6].upper()
    t39_stu_id = f"2VD24CS{t39_suffix}"
    t39_prt_reg_id = f"PRT-RG{t39_suffix}"
    t39_prt_unreg_id = f"PRT-UN{t39_suffix}"
    t39_stu_email = f"stu.{t39_suffix.lower()}@klsvdit.edu.in"
    t39_prt_gmail = f"part.reg.{t39_suffix.lower()}@gmail.com"
    t39_unreg_gmail = f"part.unreg.{t39_suffix.lower()}@gmail.com"
    t39_accounts = []
    t39_events = []

    try:
        for spec in (
            {"role": "student", "name": "CSE Student 39", "usn": t39_stu_id, "email": t39_stu_email, "password": "pass39", "department": "CSE", "year": 3},
            {"role": "participant", "name": "Registered Gmail Part 39", "usn": t39_prt_reg_id, "email": t39_prt_gmail, "password": "pass39", "department": "External"},
            {"role": "participant", "name": "Unregistered Gmail Part 39", "usn": t39_prt_unreg_id, "email": t39_unreg_gmail, "password": "pass39", "department": "External"},
        ):
            cr = client.post("/api/admin/accounts", json=spec, headers=admin_headers)
            assert cr.status_code == 200, cr.text
            t39_accounts.append(spec["usn"])

        t39_stu_hdrs = {"Authorization": f"Bearer {client.post('/api/auth/login', json={'identifier': t39_stu_id, 'password': 'pass39', 'role': 'student'}).json()['token']}"}
        t39_prt_hdrs = {"Authorization": f"Bearer {client.post('/api/auth/login', json={'identifier': t39_prt_reg_id, 'password': 'pass39', 'role': 'participant'}).json()['token']}"}
        t39_unreg_hdrs = {"Authorization": f"Bearer {client.post('/api/auth/login', json={'identifier': t39_prt_unreg_id, 'password': 'pass39', 'role': 'participant'}).json()['token']}"}

        t39_future = (datetime.now() + timedelta(days=15)).strftime("%Y-%m-%d")
        ev39_res = client.post("/api/events", json={
            "title": f"Email & Group ID Check {t39_suffix}",
            "category": "Technical Workshop",
            "department": "CSE",
            "venue": "Seminar Hall A",
            "venue_capacity": 30,
            "min_tickets_per_user": 1,
            "max_tickets_per_user": 5,
            "start_date": t39_future,
            "time": "11:00 AM",
            "duration_hours": 3,
            "fee": 0.0,
            "status": "Upcoming",
        }, headers=admin_headers)
        assert ev39_res.status_code == 200, ev39_res.text
        ev39_eid = ev39_res.json()["event_id"]
        t39_events.append(ev39_eid)

        # Admin single ticket works without ID upload and dispatches confirmation email;
        # Admin qty=2 fails without other-member ID and succeeds with 1 member ID proof
        adm_single = client.post(f"/api/events/{ev39_eid}/register", json={"quantity": 1}, headers=admin_headers)
        assert adm_single.status_code == 200 and adm_single.json()["confirmation_email"]["sent_to"] == "admin@klsvdit.edu.in"
        assert client.post(f"/api/events/{ev39_eid}/register", json={"quantity": 2}, headers=admin_headers).status_code == 400
        adm_m2 = upload_test_id(admin_headers, "pan", "adm39_m2.png", is_other_member=True)
        adm_grp = client.post(f"/api/events/{ev39_eid}/register", json={"quantity": 2, "memberDocIds": [adm_m2]}, headers=admin_headers)
        assert adm_grp.status_code == 200 and adm_grp.json()["registrations"][1]["id_doc_id"] == adm_m2

        # Student registers 2 passes -> requires own College ID + 1 other-member ID; rejects reusing same doc_id
        t39_stu_own = upload_test_id(t39_stu_hdrs, "college_id", "stu39_own.png")
        t39_stu_m2 = upload_test_id(t39_stu_hdrs, "aadhaar", "stu39_m2.png", is_other_member=True)
        time.sleep(3.1)
        assert client.post(f"/api/events/{ev39_eid}/register", json={
            "quantity": 2, "idDocumentId": t39_stu_own, "memberDocIds": [t39_stu_own]
        }, headers=t39_stu_hdrs).status_code == 400
        time.sleep(3.1)
        stu39_reg = client.post(f"/api/events/{ev39_eid}/register", json={
            "quantity": 2, "idDocumentId": t39_stu_own, "memberDocIds": [t39_stu_m2]
        }, headers=t39_stu_hdrs)
        assert stu39_reg.status_code == 200, stu39_reg.text
        assert stu39_reg.json()["confirmation_email"]["sent_to"] == t39_stu_email
        assert stu39_reg.json()["registrations"][0]["id_doc_id"] == t39_stu_own
        assert stu39_reg.json()["registrations"][1]["id_doc_id"] == t39_stu_m2

        # Un-attended student registration must not bump CSE attended count until marked Attended
        dash_before_att = {d["department"]: d["count"] for d in client.get("/api/analytics/dashboard", headers=admin_headers).json()["registrations_by_dept"]}
        assert dash_before_att["CSE"] == dept_map39["CSE"]
        client.post("/api/registrations/attendance/mark", json={"eventId": ev39_eid, "usn": t39_stu_id, "attended": True}, headers=admin_headers)
        dash_after_att = {d["department"]: d["count"] for d in client.get("/api/analytics/dashboard", headers=admin_headers).json()["registrations_by_dept"]}
        assert dash_after_att["CSE"] == dept_map39["CSE"] + 2

        # Participant registers 2 passes -> confirmation email dispatched to Gmail
        t39_prt_own = upload_test_id(t39_prt_hdrs, "govt_id", "prt39_own.png")
        t39_prt_m2 = upload_test_id(t39_prt_hdrs, "college_id", "prt39_m2.png", is_other_member=True)
        prt39_reg = client.post(f"/api/events/{ev39_eid}/register", json={
            "quantity": 2, "idDocumentId": t39_prt_own, "memberDocIds": [t39_prt_m2]
        }, headers=t39_prt_hdrs)
        assert prt39_reg.status_code == 200, prt39_reg.text
        assert prt39_reg.json()["confirmation_email"]["sent_to"] == t39_prt_gmail

        # Admin Broadcast Alert for this event -> dispatches ONLY to registered Student & Participant Gmails/emails
        bc39 = client.post("/api/notifications/broadcast", json={
            "title": f"Venue Change {t39_suffix}",
            "message": "Report 15 minutes early at Seminar Hall A.",
            "department": "All",
            "eventId": ev39_eid,
        }, headers=admin_headers)
        assert bc39.status_code == 200, bc39.text
        bc_data = bc39.json()
        assert bc_data["emailed_count"] == 2 and bc_data["sent_count"] == 2
        assert t39_stu_email in bc_data["recipient_emails"]
        assert t39_prt_gmail in bc_data["recipient_emails"]
        assert t39_unreg_gmail not in bc_data["recipient_emails"]

        # Verify confirmation & broadcast emails appear in user email logs and not for unregistered user
        prt_mails = client.get("/api/notifications/emails", headers=t39_prt_hdrs).json()
        mail_types = {m["email_type"] for m in prt_mails if m["event_id"] == ev39_eid}
        assert {"confirmation", "broadcast"}.issubset(mail_types)
        unreg_mails = client.get("/api/notifications/emails", headers=t39_unreg_hdrs).json()
        assert not any(m.get("event_id") == ev39_eid for m in unreg_mails)
    finally:
        for eid in t39_events:
            client.delete(f"/api/events/{eid}", headers=admin_headers)
        for uid in t39_accounts:
            client.delete(f"/api/admin/accounts/{uid}", headers=admin_headers)
        conn_clean = get_connection()
        for eid in t39_events:
            conn_clean.execute("DELETE FROM email_logs WHERE event_id = ?", (eid,))
        if 'adm_m2' in locals():
            doc_r = conn_clean.execute("SELECT file_path FROM id_documents WHERE doc_id = ?", (adm_m2,)).fetchone()
            if doc_r and doc_r["file_path"] and os.path.isfile(doc_r["file_path"]):
                try:
                    os.remove(doc_r["file_path"])
                except OSError:
                    pass
            conn_clean.execute("DELETE FROM id_documents WHERE doc_id = ?", (adm_m2,))
        conn_clean.commit()
        conn_clean.close()

    print("[PASS] 39. Normalized Analytics, Dashboard Cleanup, Email Confirmations, Registered Gmail Broadcasts, & Multi-Member IDs verified")

    # 40. Public Schedule Teaser API & Warm Limestone Folio UI Audit
    pub_sched_res = client.get("/api/events/public-schedule?limit=3")
    assert pub_sched_res.status_code == 200, f"Public schedule endpoint failed: {pub_sched_res.text}"
    pub_sched = pub_sched_res.json()
    assert {"featured_pass", "upcoming_sessions", "total_events", "active_events"}.issubset(pub_sched.keys())
    assert len(pub_sched["upcoming_sessions"]) <= 3
    for sess in pub_sched["upcoming_sessions"]:
        assert str(sess.get("department", "")) != "Faculty CSE", f"Unnormalized dept in public schedule: {sess}"
    if pub_sched["featured_pass"]:
        assert str(pub_sched["featured_pass"].get("department", "")) != "Faculty CSE"

    with open(os.path.join(BASE_DIR, "static", "index.html"), "r", encoding="utf-8") as f:
        folio_html = f.read()
    with open(os.path.join(BASE_DIR, "static", "css", "style.css"), "r", encoding="utf-8") as f:
        folio_css = f.read()
    with open(os.path.join(BASE_DIR, "static", "js", "app.js"), "r", encoding="utf-8") as f:
        folio_js = f.read()

    assert '/static/css/style.css?v=20261129a' in folio_html
    assert 'id="landing-featured-pass"' in folio_html and 'id="landing-schedule-list"' in folio_html
    assert "@font-face" in folio_css and "Schibsted Grotesk" in folio_css and "JetBrains Mono" in folio_css
    assert "loadPublicSchedulePreview" in folio_js
    for banned_ui in ("animate-pulse", "transition-all", 'src=""'):
        assert banned_ui not in folio_html, f"Banned pattern '{banned_ui}' found in index.html"
        assert banned_ui not in folio_js, f"Banned pattern '{banned_ui}' found in app.js"
    for banned_dark in ("#1a1e28", "#eef0f5", "#0b0d14", "#11141c"):
        assert banned_dark not in folio_html, f"Legacy dark-ink '{banned_dark}' found in index.html"
        assert banned_dark not in folio_js, f"Legacy dark-ink '{banned_dark}' found in app.js"

    print("[PASS] 40. Public Schedule Teaser API & Warm Limestone Folio UI Audit verified")

    # 41. Firebase Cloud Firestore Enterprise Dual-Write Sync & Security Rules Audit
    import backend.firebase_service as _fb_mod

    class _FakeDocSnap:
        def __init__(self, doc_ref, data):
            self.reference = doc_ref
            self._data = data
            self.id = doc_ref.doc_id
            self.exists = data is not None
        def to_dict(self):
            return dict(self._data) if self._data is not None else None

    class _FakeDocRef:
        def __init__(self, store, col, doc_id):
            self._store = store
            self._col = col
            self.doc_id = str(doc_id)
        def set(self, payload, merge=True):
            bucket = self._store.setdefault(self._col, {})
            if merge and self.doc_id in bucket:
                bucket[self.doc_id].update(dict(payload))
            else:
                bucket[self.doc_id] = dict(payload)
        def delete(self):
            self._store.get(self._col, {}).pop(self.doc_id, None)

    class _FakeQuery:
        def __init__(self, store, col, field, value):
            self._store = store
            self._col = col
            self._field = field
            self._value = value
        def stream(self):
            bucket = self._store.get(self._col, {})
            return [
                _FakeDocSnap(_FakeDocRef(self._store, self._col, did), dict(doc))
                for did, doc in list(bucket.items())
                if doc.get(self._field) == self._value
            ]

    class _FakeCollection:
        def __init__(self, store, col):
            self._store = store
            self._col = col
        def document(self, doc_id):
            return _FakeDocRef(self._store, self._col, doc_id)
        def where(self, field, op, value):
            assert op == "=="
            return _FakeQuery(self._store, self._col, field, value)

    class _FakeFirestoreClient:
        def __init__(self):
            self.store = {}
        def collection(self, col):
            return _FakeCollection(self.store, col)

    # RBAC: non-admin/guest blocked from manual Firebase sync trigger
    assert client.post("/api/admin/firebase/sync").status_code == 403
    assert client.post("/api/admin/firebase/sync", headers=student_headers).status_code == 403

    fake_fs = _FakeFirestoreClient()
    _fb_mod.set_firestore_client_for_testing(fake_fs)
    try:
        fb_status_res = client.get("/api/system/firebase-status")
        assert fb_status_res.status_code == 200
        fb_status = fb_status_res.json()
        assert fb_status["connected"] is True and fb_status["edition"] in ("standard", "enterprise")

        sync_res = client.post("/api/admin/firebase/sync", headers=admin_headers)
        assert sync_res.status_code == 200, f"Firebase admin sync failed: {sync_res.text}"
        sync_body = sync_res.json()
        assert sync_body["success"] is True and sync_body["total_synced"] > 0

        # Ensure sensitive local fields are never mirrored into Firestore
        for u_doc in fake_fs.store.get("users", {}).values():
            assert "password" not in u_doc
        for a_doc in fake_fs.store.get("admins", {}).values():
            assert "password" not in a_doc
        assert "auth_hmac_secret" not in fake_fs.store.get("app_settings", {})
        for d_doc in fake_fs.store.get("id_documents", {}).values():
            assert "file_path" not in d_doc

        # Verify Firestore rules and config files exist
        assert os.path.isfile(os.path.join(BASE_DIR, "firebase.json"))
        assert os.path.isfile(os.path.join(BASE_DIR, "firestore.rules"))
        assert os.path.isfile(os.path.join(BASE_DIR, "firestore.indexes.json"))
    finally:
        _fb_mod.set_firestore_client_for_testing(None)

    print(f"[PASS] 41. Firebase Cloud Firestore Enterprise Dual-Write Sync & Security Rules verified ({sync_body['total_synced']} docs synced)")

    print("=" * 70)
    print("ALL 41 AUTOMATED TESTS PASSED SUCCESSFULLY! (100% SUCCESS RATE)")
    print("=" * 70)

if __name__ == "__main__":
    run_tests()
