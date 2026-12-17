"""
Comprehensive Isolated Test Suite for Razorpay Payment Gateway Integration
Uses an isolated temporary SQLite database and mocked Razorpay REST responses
while exercising genuine HMAC-SHA256 signature & webhook verification.
"""

import hashlib
import hmac
import json
import os
import shutil
import struct
import sys
import tempfile
import uuid
import zlib
from contextlib import ExitStack
from unittest.mock import patch

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

# Isolate DB & disable startup live Firestore backfill before importing app
TMP_DIR = tempfile.mkdtemp(prefix="rzp_test_")
TMP_DB = os.path.join(TMP_DIR, "test_events.db")
TMP_UPLOADS = os.path.join(TMP_DIR, "id_documents")
os.makedirs(TMP_UPLOADS, exist_ok=True)
shutil.copy2(os.path.join(BASE_DIR, "backend", "event_system.db"), TMP_DB)
os.environ["FIREBASE_SYNC_DISABLED"] = "true"
os.environ["FIREBASE_AUTO_SYNC_ON_STARTUP"] = "false"

import backend.database as db_mod
db_mod.DB_PATH = TMP_DB

import backend.app as app_mod
app_mod.ID_UPLOAD_DIR = TMP_UPLOADS

import razorpay
from fastapi.testclient import TestClient

# Clear student cooldown delays during rapid test execution
app_mod.STUDENT_PARTICIPANT_SERVER_PACING_SECONDS = 0.0
app_mod.STUDENT_PARTICIPANT_COOLDOWN_SECONDS = 0.0

TEST_KEY_ID = "rzp_test_unit_123456"
TEST_KEY_SECRET = "rzp_test_secret_abcdef"
TEST_WEBHOOK_SECRET = "whsec_unit_test_secret_xyz"
LIVE_KEY_ID = "rzp_live_unit_999999"
LIVE_KEY_SECRET = "rzp_live_secret_999999"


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
        draw.text((30, 200), "USN: 2VD24CI059  Department: AI & ML", font=f_sm, fill=(0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


PNG_BYTES = _make_png_bytes()


class FakeRazorpayGateway:
    """In-memory mock Razorpay server state paired with real SDK HMAC verification utilities."""

    def __init__(self):
        self.orders = {}
        self.payments = {}
        self.refunds = {}
        self.counter = 0

    def reset(self):
        self.orders.clear()
        self.payments.clear()
        self.refunds.clear()
        self.counter = 0

    def make_client(self, cfg=None):
        import backend.razorpay_service as rzp_svc
        resolved = cfg or rzp_svc.get_razorpay_config()
        real_client = razorpay.Client(auth=(resolved["key_id"], resolved["key_secret"]))
        gw = self

        class FakeOrderAPI:
            def create(self, data, **kwargs):
                gw.counter += 1
                oid = f"order_RZP{gw.counter:06d}"
                gw.orders[oid] = {
                    "id": oid,
                    "entity": "order",
                    "amount": data["amount"],
                    "amount_paid": 0,
                    "amount_due": data["amount"],
                    "currency": data["currency"],
                    "receipt": data.get("receipt", ""),
                    "status": "created",
                    "notes": data.get("notes", {}),
                }
                return gw.orders[oid]

            def fetch(self, oid, **kwargs):
                return gw.orders[oid]

            def payments(self, oid, **kwargs):
                items = [p for p in gw.payments.values() if p.get("order_id") == oid]
                return {"entity": "collection", "count": len(items), "items": items}

        class FakePaymentAPI:
            def fetch(self, pid, **kwargs):
                return gw.payments.get(pid)

            def capture(self, pid, amount, payload=None, **kwargs):
                p = gw.payments[pid]
                p["status"] = "captured"
                if p.get("order_id") in gw.orders:
                    gw.orders[p["order_id"]]["status"] = "paid"
                    gw.orders[p["order_id"]]["amount_paid"] = amount
                return p

            def refund(self, pid, data, **kwargs):
                gw.counter += 1
                rfnd_id = f"rfnd_RZP{gw.counter:06d}"
                p = gw.payments[pid]
                p["status"] = "refunded"
                amt = data.get("amount") or p["amount"]
                rf = {"id": rfnd_id, "entity": "refund", "amount": amt, "payment_id": pid, "status": "processed"}
                gw.refunds[rfnd_id] = rf
                return rf

        real_client.order = FakeOrderAPI()
        real_client.payment = FakePaymentAPI()
        return real_client, resolved


def _sign_checkout(rzp_order_id: str, rzp_payment_id: str, secret: str = TEST_KEY_SECRET) -> str:
    msg = f"{rzp_order_id}|{rzp_payment_id}".encode("utf-8")
    return hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def _sign_webhook(raw_body: bytes, secret: str = TEST_WEBHOOK_SECRET) -> str:
    return hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()


def _upload_id(client: TestClient, headers: dict, doc_type: str = "college_id", is_other: bool = False) -> str:
    data = {"doc_type": doc_type}
    if is_other:
        data["isOtherMember"] = "true"
        data["member_index"] = "2"
    res = client.post(
        "/api/registrations/upload-id",
        data=data,
        files={"file": ("id.png", _make_png_bytes(doc_type), "image/png")},
        headers=headers,
    )
    assert res.status_code == 200, res.text
    return res.json()["doc_id"]


def run_all_tests():
    import backend.razorpay_service as rzp_svc

    db_mod.init_db()
    client = TestClient(app_mod.app)
    gw = FakeRazorpayGateway()

    base_env = {
        "RAZORPAY_MODE": "test",
        "RAZORPAY_ALLOW_LIVE": "false",
        "RAZORPAY_CURRENCY": "INR",
        "RAZORPAY_TEST_KEY_ID": TEST_KEY_ID,
        "RAZORPAY_TEST_KEY_SECRET": TEST_KEY_SECRET,
        "RAZORPAY_TEST_WEBHOOK_SECRET": TEST_WEBHOOK_SECRET,
        "RAZORPAY_LIVE_KEY_ID": LIVE_KEY_ID,
        "RAZORPAY_LIVE_KEY_SECRET": LIVE_KEY_SECRET,
        "RAZORPAY_LIVE_WEBHOOK_SECRET": "whsec_live",
        "FIREBASE_SYNC_DISABLED": "true",
    }

    with ExitStack() as stack:
        stack.enter_context(patch.dict(os.environ, base_env, clear=False))
        stack.enter_context(patch.object(rzp_svc, "_build_client", side_effect=gw.make_client))
        stack.enter_context(patch.object(rzp_svc, "_refresh_env_if_changed", lambda: None))

        print("=== 1. Configuration & Test/Live Isolation ===")
        # Log in student & admin
        stu_login = client.post("/api/auth/login", json={"identifier": "2VD24CI059", "password": "vedak2547"})
        assert stu_login.status_code == 200, stu_login.text
        stu_hdrs = {"Authorization": f"Bearer {stu_login.json()['token']}"}

        adm_login = client.post("/api/auth/login", json={"identifier": "FACULTY01", "password": "admin@01"})
        assert adm_login.status_code == 200, adm_login.text
        adm_hdrs = {"Authorization": f"Bearer {adm_login.json()['token']}"}

        # Insert a non-admin faculty user directly in isolated test DB to verify refund RBAC strictly
        conn = db_mod.get_connection()
        conn.execute(
            "INSERT OR IGNORE INTO users (usn, name, email, password, department, year, role) VALUES ('COORD01', 'Coordinator Only', 'coord.only@klsvdit.edu.in', ?, 'CSE', 0, 'faculty')",
            (db_mod._bcrypt_hash_password("CoordSecurePass#2026!"),),
        )
        conn.commit()
        conn.close()
        fac_login = client.post("/api/auth/login", json={"identifier": "coord.only@klsvdit.edu.in", "password": "CoordSecurePass#2026!"})
        assert fac_login.status_code == 200, fac_login.text
        fac_hdrs = {"Authorization": f"Bearer {fac_login.json()['token']}"}

        # Unauthenticated blocked from config
        assert client.get("/api/payments/razorpay/config").status_code == 401
        cfg = client.get("/api/payments/razorpay/config", headers=stu_hdrs).json()
        assert cfg["configured"] is True
        assert cfg["mode"] == "test"
        assert cfg["live_enabled"] is False
        assert cfg["key_id"] == TEST_KEY_ID
        assert "key_secret" not in cfg and "webhook_secret" not in cfg

        # Live mode blocked when RAZORPAY_ALLOW_LIVE=false
        with patch.dict(os.environ, {"RAZORPAY_MODE": "live", "RAZORPAY_ALLOW_LIVE": "false"}):
            cfg_live_blk = client.get("/api/payments/razorpay/config", headers=stu_hdrs).json()
            assert cfg_live_blk["configured"] is False
            assert "disabled" in cfg_live_blk["message"].lower()

        # Key prefix mismatch blocked (rzp_live_ in test mode)
        with patch.dict(os.environ, {"RAZORPAY_MODE": "test", "RAZORPAY_TEST_KEY_ID": LIVE_KEY_ID}):
            cfg_mismatch = client.get("/api/payments/razorpay/config", headers=stu_hdrs).json()
            assert cfg_mismatch["configured"] is False
        print("[PASS] 1. Mode isolation & secret protection")

        print("=== 2. Create Future Paid Event & Guard Checks ===")
        evt_res = client.post("/api/events", json={
            "title": "Razorpay Robotics Workshop",
            "category": "Technical Workshop",
            "department": "CSE",
            "venue": "Main Auditorium",
            "venue_capacity": 10,
            "date": "2099-05-15",
            "time": "10:00 AM",
            "duration_hours": 4,
            "fee": 150.0,
            "status": "Upcoming",
            "min_tickets_per_user": 1,
            "max_tickets_per_user": 5,
            "description": "Hands-on paid workshop",
        }, headers=adm_hdrs)
        assert evt_res.status_code == 200, evt_res.text
        evt_payload = evt_res.json()
        paid_eid = evt_payload.get("event_id") or (evt_payload.get("event") or {}).get("event_id")
        assert paid_eid, evt_payload

        # Deprecated simulated UPI routes return 410
        assert client.post("/api/payments/upi/create-order", json={"eventId": paid_eid}, headers=stu_hdrs).status_code == 410
        assert client.post("/api/payments/upi/verify", json={"orderId": "X"}, headers=stu_hdrs).status_code == 410

        # Direct /register blocked on paid event (HTTP 402)
        doc1 = _upload_id(client, stu_hdrs, "college_id", False)
        doc2 = _upload_id(client, stu_hdrs, "aadhaar", True)
        bypass_reg = client.post(f"/api/events/{paid_eid}/register", json={
            "quantity": 1, "idDocumentId": doc1, "idDocType": "college_id"
        }, headers=stu_hdrs)
        assert bypass_reg.status_code == 402, bypass_reg.text
        print("[PASS] 2. Legacy UPI simulation & direct free-register bypass blocked")

        print("=== 3. Razorpay Order Creation & Authoritative Pricing ===")
        ord_res = client.post("/api/payments/razorpay/create-order", json={
            "eventId": paid_eid,
            "quantity": 2,
            "idDocumentId": doc1,
            "idDocType": "college_id",
            "memberDocIds": [doc2],
            "amount": 1,  # Attempted client amount tamper — must be ignored!
        }, headers=stu_hdrs)
        assert ord_res.status_code == 200, ord_res.text
        ord_data = ord_res.json()
        assert ord_data["amount_paise"] == 30000
        assert ord_data["total_amount"] == 300.0
        assert ord_data["currency"] == "INR"
        int_oid = ord_data["internal_order_id"]
        rzp_oid = ord_data["razorpay_order_id"]
        print(f"[PASS] 3. Order {int_oid} -> {rzp_oid} created (30000 paise)")

        print("=== 4. Signature Tampering, Amount Mismatch & Cross-User Guards ===")
        # Simulate gateway payment
        rzp_pid = "pay_RZP000001"
        gw.payments[rzp_pid] = {
            "id": rzp_pid,
            "order_id": rzp_oid,
            "amount": 30000,
            "currency": "INR",
            "status": "captured",
            "method": "upi",
        }
        # Create external participant to test strict IDOR isolation
        conn = db_mod.get_connection()
        conn.execute(
            "INSERT OR IGNORE INTO users (usn, name, email, password, department, year, role) VALUES ('PART01', 'Guest One', 'guest@example.com', ?, 'External', 0, 'participant')",
            (db_mod._bcrypt_hash_password("partpass123"),),
        )
        conn.commit()
        conn.close()
        part_hdrs = {"Authorization": f"Bearer {client.post('/api/auth/login', json={'identifier': 'guest@example.com', 'password': 'partpass123'}).json()['token']}"}

        # Participant cannot verify student's order!
        idor_res = client.post("/api/payments/razorpay/verify", json={
            "internalOrderId": int_oid,
            "razorpayOrderId": rzp_oid,
            "razorpayPaymentId": rzp_pid,
            "razorpaySignature": _sign_checkout(rzp_oid, rzp_pid),
        }, headers=part_hdrs)
        assert idor_res.status_code == 403

        # Forged signature fails
        bad_sig_res = client.post("/api/payments/razorpay/verify", json={
            "internalOrderId": int_oid,
            "razorpayOrderId": rzp_oid,
            "razorpayPaymentId": rzp_pid,
            "razorpaySignature": "0" * 64,
        }, headers=stu_hdrs)
        assert bad_sig_res.status_code == 400
        conn = db_mod.get_connection()
        assert conn.execute("SELECT COUNT(*) FROM registrations WHERE order_id = ?", (int_oid,)).fetchone()[0] == 0
        conn.close()
        print("[PASS] 4. Forged signature & IDOR verification blocked with 0 tickets issued")

        print("=== 5. Real Signature Verification, Idempotency & QR Issuance ===")
        ver_res = client.post("/api/payments/razorpay/verify", json={
            "internalOrderId": int_oid,
            "razorpayOrderId": rzp_oid,
            "razorpayPaymentId": rzp_pid,
            "razorpaySignature": _sign_checkout(rzp_oid, rzp_pid),
        }, headers=stu_hdrs)
        assert ver_res.status_code == 200, ver_res.text
        vdata = ver_res.json()
        assert vdata["payment_status"] == "Captured"
        assert vdata["payment_method"] == "upi"
        assert len(vdata["registrations"]) == 2
        assert vdata["registrations"][0]["qr_data_uri"].startswith("data:image/png;base64,")

        # Duplicate /verify is idempotent (still 2 regs total, registered_count still 2)
        ver_dup = client.post("/api/payments/razorpay/verify", json={
            "internalOrderId": int_oid,
            "razorpayOrderId": rzp_oid,
            "razorpayPaymentId": rzp_pid,
            "razorpaySignature": _sign_checkout(rzp_oid, rzp_pid),
        }, headers=stu_hdrs)
        assert ver_dup.status_code == 200
        assert ver_dup.json()["already_fulfilled"] is True
        conn = db_mod.get_connection()
        assert conn.execute("SELECT COUNT(*) FROM registrations WHERE order_id = ?", (int_oid,)).fetchone()[0] == 2
        assert conn.execute("SELECT registered_count FROM events WHERE event_id = ?", (paid_eid,)).fetchone()[0] == 2
        conn.close()
        print("[PASS] 5. Signature verification & atomic ticket generation verified")

        print("=== 6. Closed Checkout Recovery + Webhook Security & Out-of-Order Guard ===")
        p_doc = _upload_id(client, part_hdrs, "aadhaar", False)
        p_ord_res = client.post("/api/payments/razorpay/create-order", json={
            "eventId": paid_eid,
            "quantity": 1,
            "idDocumentId": p_doc,
            "idDocType": "aadhaar",
        }, headers=part_hdrs)
        assert p_ord_res.status_code == 200, p_ord_res.text
        p_int_oid = p_ord_res.json()["internal_order_id"]
        p_rzp_oid = p_ord_res.json()["razorpay_order_id"]
        p_rzp_pid = "pay_RZP000002"

        # User completes payment inside Razorpay (gateway has captured payment), then closes window -> webhook arrives!
        gw.payments[p_rzp_pid] = {
            "id": p_rzp_pid,
            "order_id": p_rzp_oid,
            "amount": 15000,
            "currency": "INR",
            "status": "captured",
            "method": "card",
        }
        wh_body = json.dumps({
            "event": "payment.captured",
            "payload": {"payment": {"entity": gw.payments[p_rzp_pid]}}
        }).encode("utf-8")

        # Tampered webhook signature rejected
        bad_wh = client.post("/api/payments/razorpay/webhook", content=wh_body, headers={
            "X-Razorpay-Signature": "bad_sig",
            "X-Razorpay-Event-Id": "evt_wh_bad",
        })
        assert bad_wh.status_code == 400

        # Valid signed webhook triggers fulfillment automatically
        ok_wh = client.post("/api/payments/razorpay/webhook", content=wh_body, headers={
            "X-Razorpay-Signature": _sign_webhook(wh_body),
            "X-Razorpay-Event-Id": "evt_wh_cap_1",
        })
        assert ok_wh.status_code == 200, ok_wh.text
        assert ok_wh.json()["status"] == "processed"

        # Duplicate webhook safely ignored
        dup_wh = client.post("/api/payments/razorpay/webhook", content=wh_body, headers={
            "X-Razorpay-Signature": _sign_webhook(wh_body),
            "X-Razorpay-Event-Id": "evt_wh_cap_1",
        })
        assert dup_wh.status_code == 200
        assert dup_wh.json()["status"] == "duplicate_ignored"

        # Out-of-order payment.failed webhook must NOT downgrade Captured order
        fail_wh_body = json.dumps({
            "event": "payment.failed",
            "payload": {"payment": {"entity": {"id": "pay_fail_old", "order_id": p_rzp_oid, "error_description": "Delayed fail"}}}
        }).encode("utf-8")
        ooo_wh = client.post("/api/payments/razorpay/webhook", content=fail_wh_body, headers={
            "X-Razorpay-Signature": _sign_webhook(fail_wh_body),
            "X-Razorpay-Event-Id": "evt_wh_ooo_1",
        })
        assert ooo_wh.status_code == 200
        assert ooo_wh.json()["status"] == "ignored_out_of_order"

        # Status check confirms Captured + registration exists cleanly
        st_sync = client.get(f"/api/payments/razorpay/order/{p_int_oid}/status", headers=part_hdrs)
        assert st_sync.status_code == 200
        assert st_sync.json()["payment_status"] == "Captured"
        assert len(st_sync.json()["registrations"]) == 1
        print("[PASS] 6. Webhook raw-body HMAC, replay dedup, out-of-order guard, and closed-window recovery")

        print("=== 7. Failed Payment Flow & Zero Ticket Guarantee ===")
        f_ord = client.post("/api/payments/razorpay/create-order", json={
            "eventId": paid_eid, "quantity": 1, "idDocumentId": p_doc, "idDocType": "aadhaar"
        }, headers=part_hdrs).json()
        f_res = client.post("/api/payments/razorpay/fail", json={
            "internalOrderId": f_ord["internal_order_id"],
            "reason": "Bank declined OTP",
        }, headers=part_hdrs)
        assert f_res.status_code == 200
        conn = db_mod.get_connection()
        assert conn.execute("SELECT COUNT(*) FROM registrations WHERE order_id = ?", (f_ord["internal_order_id"],)).fetchone()[0] == 0
        conn.close()
        print("[PASS] 7. Failed payment leaves zero tickets")

        print("=== 8. Admin Tickets Panel KPIs, Filters & Admin-Only Refund + QR Lock ===")
        # Student cannot view admin ledger
        assert client.get("/api/admin/payments", headers=stu_hdrs).status_code == 403
        # Non-admin faculty CANNOT refund
        assert client.post(f"/api/admin/payments/{int_oid}/refund", json={"reason": "test"}, headers=fac_hdrs).status_code == 403

        ledger = client.get(f"/api/admin/payments?event_id={paid_eid}", headers=adm_hdrs).json()
        assert ledger["summary"]["total_tickets_sold"] == 3
        assert ledger["summary"]["successful_payments"] == 2
        assert ledger["summary"]["failed_payments"] == 1
        assert ledger["summary"]["total_collected_amount"] == 450.0

        # Admin refunds student's 2-ticket order (Rs. 300)
        ref_res = client.post(f"/api/admin/payments/{int_oid}/refund", json={"reason": "Duplicate booking"}, headers=adm_hdrs)
        assert ref_res.status_code == 200, ref_res.text
        assert ref_res.json()["payment_status"] == "Refunded"
        assert ref_res.json()["refund_id"].startswith("rfnd_RZP")

        # Duplicate refund blocked
        assert client.post(f"/api/admin/payments/{int_oid}/refund", json={"reason": "Again"}, headers=adm_hdrs).status_code == 400

        # Refunded ticket cannot check in via QR scanner!
        refunded_qr = vdata["registrations"][0]["qr_token"]
        qr_scan = client.post("/api/attendance/scan", json={"qr_token": refunded_qr}, headers=adm_hdrs)
        assert qr_scan.status_code == 200
        assert qr_scan.json()["success"] is False
        assert qr_scan.json()["status"] == "PAYMENT_INVALID"

        # Registered count decremented by 2 (3 -> 1) & analytics revenue reflects only non-refunded (150.0)
        conn = db_mod.get_connection()
        rc = conn.execute("SELECT registered_count FROM events WHERE event_id = ?", (paid_eid,)).fetchone()[0]
        conn.close()
        assert rc == 1, f"Expected registered_count == 1 after 2-ticket refund, got {rc}"

        ledger_after = client.get(f"/api/admin/payments?event_id={paid_eid}&status=Refunded", headers=adm_hdrs).json()
        assert ledger_after["summary"]["refunded_payments"] == 1
        assert ledger_after["summary"]["total_collected_amount"] == 150.0
        assert len(ledger_after["transactions"]) == 1
        print("[PASS] 8. Admin ledger, RBAC refund, QR invalidation, and capacity restoration")

    shutil.rmtree(TMP_DIR, ignore_errors=True)
    print("\nALL RAZORPAY INTEGRATION & SECURITY TESTS PASSED!")


if __name__ == "__main__":
    run_all_tests()
