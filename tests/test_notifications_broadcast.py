"""
Comprehensive Isolated Test Suite for Real Email Delivery, Event Change Alerts,
and Real-Time Broadcast Messaging System (All 15 Scenarios + Security Controls).
"""

import asyncio
import hashlib
import hmac
import json
import os
import shutil
import struct
import sys
import tempfile
import zlib
from contextlib import ExitStack
from datetime import datetime, timedelta
from unittest.mock import patch

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

TMP_DIR = tempfile.mkdtemp(prefix="notif_test_")
TMP_DB = os.path.join(TMP_DIR, "test_events.db")
TMP_UPLOADS = os.path.join(TMP_DIR, "id_documents")
os.makedirs(TMP_UPLOADS, exist_ok=True)
shutil.copy2(os.path.join(BASE_DIR, "backend", "event_system.db"), TMP_DB)

os.environ["FIREBASE_SYNC_DISABLED"] = "true"
os.environ["FIREBASE_AUTO_SYNC_ON_STARTUP"] = "false"
os.environ["NOTIFICATION_WORKERS_DISABLED"] = "true"
os.environ["EMAIL_DISABLE_BG_RETRY"] = "true"

import backend.database as db_mod
db_mod.DB_PATH = TMP_DB

import backend.app as app_mod
app_mod.ID_UPLOAD_DIR = TMP_UPLOADS
app_mod.STUDENT_PARTICIPANT_SERVER_PACING_SECONDS = 0.0
app_mod.STUDENT_PARTICIPANT_COOLDOWN_SECONDS = 0.0

import backend.notification_service as notif_svc
import backend.razorpay_service as rzp_svc
import razorpay
from fastapi.testclient import TestClient


def _make_png_bytes(doc_type: str = "college_id") -> bytes:
    import io
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new("RGB", (760, 460), (245, 245, 240))
    draw = ImageDraw.Draw(img)
    try:
        f_lg = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 26)
        f_sm = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 22)
    except Exception:
        f_lg = f_sm = ImageFont.load_default()
    if doc_type == "aadhaar":
        draw.text((40, 30), "GOVERNMENT OF INDIA", font=f_lg, fill=(0, 0, 0))
        draw.text((40, 80), "Unique Identification Authority of India", font=f_sm, fill=(180, 40, 20))
        draw.text((40, 150), "DOB: 12/05/2004  Male", font=f_sm, fill=(0, 0, 0))
        draw.text((40, 230), "4321 8765 1098", font=f_lg, fill=(0, 0, 0))
    else:
        draw.text((30, 30), "KLS VDIT HALIYAL", font=f_lg, fill=(20, 30, 80))
        draw.text((30, 80), "STUDENT IDENTITY CARD", font=f_lg, fill=(160, 20, 20))
        draw.text((30, 150), "Name: Test Student", font=f_sm, fill=(0, 0, 0))
        draw.text((30, 200), "USN: 2VD24CI059  Department: CSE", font=f_sm, fill=(0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


PNG_BYTES = _make_png_bytes()


class FakeHTTPResponse:
    def __init__(self, status_code=201, data=None, text="OK"):
        self.status_code = status_code
        self._data = data or {"messageId": "<msg-123@brevo>"}
        self.content = json.dumps(self._data).encode("utf-8")
        self.text = text

    def json(self):
        return self._data


class FakeRazorpayGateway:
    def __init__(self):
        self.orders = {}
        self.payments = {}
        self.counter = 0

    def make_client(self, cfg=None):
        resolved = cfg or rzp_svc.get_razorpay_config()
        real_client = razorpay.Client(auth=(resolved["key_id"], resolved["key_secret"]))
        gw = self

        class FakeOrderAPI:
            def create(self, data, **kwargs):
                gw.counter += 1
                oid = f"order_NTF{gw.counter:05d}"
                gw.orders[oid] = {"id": oid, "amount": data["amount"], "currency": data["currency"], "status": "created"}
                return gw.orders[oid]

            def payments(self, oid, **kwargs):
                items = [p for p in gw.payments.values() if p.get("order_id") == oid]
                return {"items": items}

        class FakePaymentAPI:
            def fetch(self, pid, **kwargs):
                return gw.payments.get(pid)

        real_client.order = FakeOrderAPI()
        real_client.payment = FakePaymentAPI()
        return real_client, resolved


def _upload_id(client: TestClient, headers: dict, doc_type: str = "college_id") -> str:
    res = client.post(
        "/api/registrations/upload-id",
        data={"doc_type": doc_type},
        files={"file": ("id.png", _make_png_bytes(doc_type), "image/png")},
        headers=headers,
    )
    assert res.status_code == 200, res.text
    return res.json()["doc_id"]


def run_all_tests():
    db_mod.init_db()
    client = TestClient(app_mod.app)
    gw = FakeRazorpayGateway()

    sent_emails = []
    provider_should_fail = {"flag": False}

    def fake_httpx_post(url, headers=None, json=None, timeout=None):
        if provider_should_fail["flag"]:
            return FakeHTTPResponse(status_code=503, data={"message": "Provider temporarily unavailable"}, text="Service Unavailable")
        sent_emails.append({"url": url, "headers": headers, "payload": json})
        return FakeHTTPResponse(status_code=201, data={"messageId": f"<brevo-{len(sent_emails)}>"})

    test_env = {
        "EMAIL_PROVIDER": "brevo",
        "BREVO_API_KEY": "xkeysib-supersecret-test-key",
        "EMAIL_FROM_ADDRESS": "events@klsvdit.edu.in",
        "EMAIL_FROM_NAME": "KLS VDIT Campus Events",
        "EMAIL_CONTACT_INFO": "events@klsvdit.edu.in",
        "RAZORPAY_MODE": "test",
        "RAZORPAY_ALLOW_LIVE": "false",
        "RAZORPAY_TEST_KEY_ID": "rzp_test_UNIT_999",
        "RAZORPAY_TEST_KEY_SECRET": "rzp_test_secret_999",
    }

    with ExitStack() as stack:
        stack.enter_context(patch.dict(os.environ, test_env, clear=False))
        stack.enter_context(patch.object(notif_svc, "_refresh_env_if_changed", lambda: None))
        stack.enter_context(patch.object(notif_svc.httpx, "post", side_effect=fake_httpx_post))
        stack.enter_context(patch.object(rzp_svc, "_refresh_env_if_changed", lambda: None))
        stack.enter_context(patch.object(rzp_svc, "_build_client", side_effect=gw.make_client))

        # Seed isolated test accounts: second student + non-admin faculty + participant
        conn = db_mod.get_connection()
        conn.execute(
            "INSERT OR IGNORE INTO users (usn, name, email, password, department, year, role) VALUES ('2VD24CS010', 'Unregistered Student', 'stu2@klsvdit.edu.in', ?, 'CSE', 2, 'student')",
            (db_mod._bcrypt_hash_password("studpass123"),),
        )
        conn.execute(
            "INSERT OR IGNORE INTO users (usn, name, email, password, department, year, role) VALUES ('FAC02', 'Workshop Coordinator', 'fac02@klsvdit.edu.in', ?, 'CSE', 0, 'faculty')",
            (db_mod._bcrypt_hash_password("CoordSecurePass#2026!"),),
        )
        conn.commit()
        conn.close()

        adm_hdrs = {"Authorization": f"Bearer {client.post('/api/auth/login', json={'identifier': 'FACULTY01', 'password': 'admin@01'}).json()['token']}"}
        fac_hdrs = {"Authorization": f"Bearer {client.post('/api/auth/login', json={'identifier': 'fac02@klsvdit.edu.in', 'password': 'CoordSecurePass#2026!'}).json()['token']}"}
        stu1_hdrs = {"Authorization": f"Bearer {client.post('/api/auth/login', json={'identifier': '2VD24CI059', 'password': 'vedak2547'}).json()['token']}"}
        stu2_hdrs = {"Authorization": f"Bearer {client.post('/api/auth/login', json={'identifier': '2VD24CS010', 'password': 'studpass123'}).json()['token']}"}

        # Create future free event (Admin) and future free event (Faculty) and future paid event (Admin)
        free_evt_id = client.post("/api/events", json={
            "title": "AI Hackathon Kickoff",
            "category": "Hackathon",
            "department": "CSE",
            "venue": "Main Auditorium",
            "venue_capacity": 50,
            "date": "2099-07-10",
            "time": "10:00 AM",
            "duration_hours": 4,
            "fee": 0.0,
            "description": "Bring laptops & college ID card.",
        }, headers=adm_hdrs).json()["event_id"]

        fac_evt_id = client.post("/api/events", json={
            "title": "Embedded Lab Session",
            "category": "Technical Workshop",
            "department": "CSE",
            "venue": "ECE Lab 2",
            "venue_capacity": 30,
            "date": "2099-07-12",
            "time": "02:00 PM",
            "duration_hours": 3,
            "fee": 0.0,
            "description": "Lab coat optional.",
        }, headers=fac_hdrs).json()["event_id"]

        paid_evt_id = client.post("/api/events", json={
            "title": "Cloud Security Bootcamp",
            "category": "Technical Workshop",
            "department": "CSE",
            "venue": "Seminar Hall A",
            "venue_capacity": 30,
            "date": "2099-07-20",
            "time": "09:30 AM",
            "duration_hours": 4,
            "fee": 200.0,
            "description": "Paid bootcamp.",
        }, headers=adm_hdrs).json()["event_id"]

        print("=== Scenario 1 & 2: Free Event Registration + Real Confirmation Email ===")
        doc_stu1 = _upload_id(client, stu1_hdrs, "college_id")
        sent_before = len(sent_emails)
        reg1 = client.post(f"/api/events/{free_evt_id}/register", json={
            "quantity": 1, "idDocumentId": doc_stu1, "idDocType": "college_id"
        }, headers=stu1_hdrs)
        assert reg1.status_code == 200, reg1.text
        reg1_json = reg1.json()
        assert reg1_json["confirmation_email"]["status"] == "sent"
        assert len(sent_emails) == sent_before + 1
        email_payload = sent_emails[-1]["payload"]
        assert email_payload["subject"] == "Registration Confirmed - AI Hackathon Kickoff | KLS VDIT Campus Events"
        assert email_payload["to"][0]["email"] == "2vd24ci059@klsvdit.edu.in"
        assert "Dear Student User A" in email_payload["textContent"]
        assert reg1_json["reg_id"] in email_payload["textContent"]
        assert "2VD24CI059" in email_payload["textContent"]
        print("[PASS] 1 & 2. Free registration + real Brevo confirmation email verified")

        print("=== Scenario 3 & 4: Paid Event — Email Sent ONLY After Confirmed Payment ===")
        paid_ord = client.post("/api/payments/razorpay/create-order", json={
            "eventId": paid_evt_id, "quantity": 1, "idDocumentId": doc_stu1, "idDocType": "college_id"
        }, headers=stu1_hdrs).json()
        # No email sent while order is Pending!
        assert len(sent_emails) == sent_before + 1
        pid = "pay_NTF_CAPTURED_1"
        gw.payments[pid] = {
            "id": pid, "order_id": paid_ord["razorpay_order_id"],
            "amount": paid_ord["amount_paise"], "currency": "INR", "status": "captured", "method": "upi"
        }
        sig = hmac.new(b"rzp_test_secret_999", f"{paid_ord['razorpay_order_id']}|{pid}".encode(), hashlib.sha256).hexdigest()
        ver = client.post("/api/payments/razorpay/verify", json={
            "internalOrderId": paid_ord["internal_order_id"],
            "razorpayOrderId": paid_ord["razorpay_order_id"],
            "razorpayPaymentId": pid,
            "razorpaySignature": sig,
        }, headers=stu1_hdrs)
        assert ver.status_code == 200, ver.text
        assert len(sent_emails) == sent_before + 2
        assert "Cloud Security Bootcamp" in sent_emails[-1]["payload"]["subject"]

        # Duplicate /verify does NOT send duplicate confirmation email!
        ver_dup = client.post("/api/payments/razorpay/verify", json={
            "internalOrderId": paid_ord["internal_order_id"],
            "razorpayOrderId": paid_ord["razorpay_order_id"],
            "razorpayPaymentId": pid,
            "razorpaySignature": sig,
        }, headers=stu1_hdrs)
        assert ver_dup.status_code == 200
        assert len(sent_emails) == sent_before + 2
        print("[PASS] 3, 4 & 14. Confirmation email withheld until Razorpay capture & duplicate suppressed")

        print("=== Scenario 5, 6, 7 & XSS: Live Broadcast Stream + Targeted Isolation ===")
        loop = asyncio.new_event_loop()
        broker = notif_svc.get_notification_broker()
        stu1_queue = broker.subscribe("2VD24CI059", loop)
        stu2_queue = broker.subscribe("2VD24CS010", loop)

        bc_res = client.post("/api/notifications/broadcast", json={
            "title": "Schedule Alert <script>alert(1)</script>",
            "content": "Tomorrow's AI Hackathon Kickoff starts at 9:30 AM.",
            "targetAudience": "event_registered",
            "eventId": free_evt_id,
            "deliveryChannel": "both",
        }, headers=adm_hdrs)
        assert bc_res.status_code == 200, bc_res.text
        assert bc_res.json()["sent_count"] == 1  # Only stu1 registered for free_evt_id!

        # Run loop briefly so call_soon_threadsafe delivers into queue immediately
        loop.run_until_complete(asyncio.sleep(0.05))
        assert not stu1_queue.empty(), "Stu1 live SSE queue should receive broadcast immediately!"
        assert stu2_queue.empty(), "Unregistered Stu2 must NOT receive Event-specific broadcast!"
        pushed_item = stu1_queue.get_nowait()
        assert pushed_item["event_id"] == free_evt_id
        assert pushed_item["sender_id"] == "FACULTY01"

        # Check HTML sanitization in broadcast email
        assert "<script>" not in sent_emails[-1]["payload"]["htmlContent"]
        assert "&lt;script&gt;alert(1)&lt;/script&gt;" in sent_emails[-1]["payload"]["htmlContent"]

        # Scenario 14b: Identical rapid duplicate broadcast blocked
        dup_bc = client.post("/api/notifications/broadcast", json={
            "title": "Schedule Alert <script>alert(1)</script>",
            "content": "Tomorrow's AI Hackathon Kickoff starts at 9:30 AM.",
            "targetAudience": "event_registered",
            "eventId": free_evt_id,
            "deliveryChannel": "both",
        }, headers=adm_hdrs)
        assert dup_bc.status_code == 400
        broker.unsubscribe("2VD24CI059", loop, stu1_queue)
        broker.unsubscribe("2VD24CS010", loop, stu2_queue)
        loop.close()
        print("[PASS] 5, 6, 7. Live SSE queue delivery, targeted scoping & XSS escaping verified")

        print("=== Scenario 8 & 15: Faculty Permissions & Student Broadcast Block ===")
        # Student cannot broadcast or view broadcast history
        assert client.post("/api/notifications/broadcast", json={
            "title": "Spoof", "content": "Free pizza", "targetAudience": "all_students"
        }, headers=stu1_hdrs).status_code == 403
        assert client.get("/api/notifications/broadcasts", headers=stu1_hdrs).status_code == 403

        # Non-admin Faculty CANNOT broadcast to all_students or Admin's event
        assert client.post("/api/notifications/broadcast", json={
            "title": "Global", "content": "Test", "targetAudience": "all_students"
        }, headers=fac_hdrs).status_code == 403
        assert client.post("/api/notifications/broadcast", json={
            "title": "Other event", "content": "Test", "targetAudience": "event_registered", "eventId": free_evt_id
        }, headers=fac_hdrs).status_code == 403

        # Faculty CAN broadcast to their OWN managed event (`fac_evt_id`)
        doc_stu2 = _upload_id(client, stu2_hdrs, "college_id")
        assert client.post(f"/api/events/{fac_evt_id}/register", json={
            "quantity": 1, "idDocumentId": doc_stu2, "idDocType": "college_id"
        }, headers=stu2_hdrs).status_code == 200
        fac_bc = client.post("/api/notifications/broadcast", json={
            "title": "Lab Room Update",
            "content": "Please arrive 10 mins early.",
            "targetAudience": "event_registered",
            "eventId": fac_evt_id,
            "deliveryChannel": "in_app",
        }, headers=fac_hdrs)
        assert fac_bc.status_code == 200, fac_bc.text
        assert fac_bc.json()["sent_count"] == 1
        print("[PASS] 8 & 15. RBAC strict checks verified (Admin vs Faculty vs Student)")

        print("=== Scenario 9, 10, 11 & 12: Unread Count, Mark Read, Logout -> Re-Login Persistence ===")
        stu2_notifs = client.get("/api/notifications", headers=stu2_hdrs).json()
        unread_ids = [n["id"] for n in stu2_notifs if n["is_read"] == 0]
        assert len(unread_ids) >= 2  # Confirmation + Lab Room Update
        # Cross-user mark-read rejected
        assert client.post(f"/api/notifications/mark-read/{unread_ids[0]}", headers=stu1_hdrs).status_code == 404
        # Owner marks read
        assert client.post(f"/api/notifications/mark-read/{unread_ids[0]}", headers=stu2_hdrs).status_code == 200
        # Logout & Re-login preserves notification history
        assert client.post("/api/auth/logout", headers=stu2_hdrs).status_code == 200
        stu2_relogin = client.post("/api/auth/login", json={"identifier": "2VD24CS010", "password": "studpass123"}).json()
        stu2_new_hdrs = {"Authorization": f"Bearer {stu2_relogin['token']}"}
        reloaded = client.get("/api/notifications", headers=stu2_new_hdrs).json()
        assert len(reloaded) >= len(stu2_notifs)
        assert any(n["id"] == unread_ids[0] and n["is_read"] == 1 and n.get("read_at") for n in reloaded)
        print("[PASS] 9, 10, 11 & 12. Unread tracking, mark-read, and logout/re-login persistence verified")

        print("=== Scenario 13: Email Provider Temporarily Unavailable (Registration Still Succeeds!) ===")
        provider_should_fail["flag"] = True
        doc_stu2_b = _upload_id(client, stu2_new_hdrs, "college_id")
        fail_reg = client.post(f"/api/events/{free_evt_id}/register", json={
            "quantity": 1, "idDocumentId": doc_stu2_b, "idDocType": "college_id"
        }, headers=stu2_new_hdrs)
        assert fail_reg.status_code == 200, fail_reg.text
        assert fail_reg.json()["success"] is True
        assert fail_reg.json()["confirmation_email"]["status"] == "retrying"
        # Confirm registration persists in DB despite provider outage
        conn = db_mod.get_connection()
        reg_row = conn.execute("SELECT 1 FROM registrations WHERE reg_id = ?", (fail_reg.json()["reg_id"],)).fetchone()
        log_row = conn.execute("SELECT status, error_detail FROM email_logs WHERE log_id = ?", (fail_reg.json()["confirmation_email"]["log_id"],)).fetchone()
        conn.close()
        assert reg_row is not None
        assert log_row["status"] == "retrying"
        assert "xkeysib-supersecret-test-key" not in (log_row["error_detail"] or "")
        provider_should_fail["flag"] = False
        print("[PASS] 13. Confirmed registration preserved & failure logged safely without secrets during email outage")

        print("=== Event Schedule Update, Cancel Event & Scheduled Broadcasts ===")
        # Update free_evt_id venue & time -> auto-notifies registered attendees (stu1 & stu2)
        before_cnt = len(sent_emails)
        evt_cur = client.get(f"/api/events/{free_evt_id}", headers=adm_hdrs).json()
        upd_res = client.put(f"/api/events/{free_evt_id}", json={
            "title": evt_cur["title"],
            "category": evt_cur["category"],
            "department": evt_cur["department"],
            "venue": "New Auditorium Block B",
            "venue_capacity": evt_cur["venue_capacity"],
            "date": evt_cur["date"],
            "time": "11:30 AM",
            "duration_hours": 4,
            "fee": 0.0,
            "status": "Upcoming",
            "description": "Updated gate instructions: carry admit card.",
            "version": evt_cur["version"],
        }, headers=adm_hdrs)
        assert upd_res.status_code == 200, upd_res.text
        assert len(sent_emails) == before_cnt + 2
        assert "Event Update: AI Hackathon Kickoff" in sent_emails[-1]["payload"]["subject"]

        # Scheduled broadcast -> due dispatch
        past_due = (datetime.now() - timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M")
        future_due = (datetime.now() + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M")
        sched_res = client.post("/api/notifications/broadcast", json={
            "title": "Future Reminder",
            "content": "See you later!",
            "targetAudience": "all_students",
            "deliveryChannel": "in_app",
            "scheduledAt": future_due,
        }, headers=adm_hdrs)
        assert sched_res.status_code == 200
        assert sched_res.json()["status"] == "scheduled"
        conn = db_mod.get_connection()
        conn.execute("UPDATE broadcast_messages SET scheduled_at = ? WHERE message_id = ?", (past_due.replace("T", " ") + ":00", sched_res.json()["message_id"]))
        conn.commit()
        conn.close()
        assert notif_svc.dispatch_due_scheduled_broadcasts() >= 1

        # Archive & Delete broadcast + Cancel event -> blocks further registrations
        mid = sched_res.json()["message_id"]
        assert client.post(f"/api/notifications/broadcasts/{mid}/archive", headers=adm_hdrs).status_code == 200
        assert client.delete(f"/api/notifications/broadcasts/{mid}", headers=adm_hdrs).status_code == 200
        cancel_res = client.post(f"/api/events/{fac_evt_id}/cancel", headers=fac_hdrs)
        assert cancel_res.status_code == 200, cancel_res.text
        assert client.post(f"/api/events/{fac_evt_id}/register", json={"quantity": 1, "idDocumentId": doc_stu1}, headers=stu1_hdrs).status_code == 400
        print("[PASS] Event auto-updates, cancellation lock, scheduled dispatch, archive & delete verified")

    shutil.rmtree(TMP_DIR, ignore_errors=True)
    print("\nALL 15+ EMAIL & REAL-TIME BROADCAST TESTS PASSED!")


if __name__ == "__main__":
    run_all_tests()
