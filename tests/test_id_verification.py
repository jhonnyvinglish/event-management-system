"""
Isolated Verification Suite for ID Document Image Content Validation
Tests that College IDs and Government IDs (Aadhaar, PAN, Driving License, Voter ID, Passport)
are accepted while non-ID images (random photos, blank images, 1x1 pixels, invoices,
code screenshots, and mismatched ID categories) are rejected with HTTP 400.
"""

import io
import os
import shutil
import struct
import sys
import tempfile
import zlib

from PIL import Image, ImageDraw, ImageFont

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

TMP_DIR = tempfile.mkdtemp(prefix="id_verify_test_")
TMP_DB = os.path.join(TMP_DIR, "test_events.db")
TMP_UPLOADS = os.path.join(TMP_DIR, "id_documents")
os.makedirs(TMP_UPLOADS, exist_ok=True)
shutil.copy2(os.path.join(BASE_DIR, "backend", "event_system.db"), TMP_DB)

os.environ["FIREBASE_SYNC_DISABLED"] = "true"
os.environ["FIREBASE_AUTO_SYNC_ON_STARTUP"] = "false"
os.environ["NOTIFICATION_WORKERS_DISABLED"] = "true"

import backend.database as db_mod
db_mod.DB_PATH = TMP_DB

import backend.app as app_mod
app_mod.ID_UPLOAD_DIR = TMP_UPLOADS

from fastapi.testclient import TestClient


def _fonts():
    try:
        return (
            ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 26),
            ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 22),
        )
    except Exception:
        d = ImageFont.load_default()
        return d, d


def _to_png_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_1x1_png() -> bytes:
    def _chunk(tag: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
        return struct.pack("!I", len(payload)) + tag + payload + struct.pack("!I", crc)
    ihdr = struct.pack("!IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    idat = zlib.compress(b"\x00\x30\x90\xff")
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat) + _chunk(b"IEND", b"")


def _make_college_id(rotate: int = 0) -> bytes:
    f_lg, f_sm = _fonts()
    im = Image.new("RGB", (760, 460), (245, 245, 240))
    d = ImageDraw.Draw(im)
    d.text((30, 30), "KLS VDIT HALIYAL", font=f_lg, fill=(20, 30, 80))
    d.text((30, 80), "STUDENT IDENTITY CARD", font=f_lg, fill=(160, 20, 20))
    d.text((30, 150), "Name: Abhishek Kulkarni", font=f_sm, fill=(0, 0, 0))
    d.text((30, 200), "USN: 2VD24CI001  Dept: AI & ML", font=f_sm, fill=(0, 0, 0))
    if rotate:
        im = im.rotate(rotate, expand=True)
    return _to_png_bytes(im)


def _make_aadhaar() -> bytes:
    f_lg, f_sm = _fonts()
    im = Image.new("RGB", (760, 460), (255, 255, 255))
    d = ImageDraw.Draw(im)
    d.text((40, 30), "GOVERNMENT OF INDIA", font=f_lg, fill=(0, 0, 0))
    d.text((40, 80), "Unique Identification Authority of India", font=f_sm, fill=(180, 40, 20))
    d.text((40, 150), "Name: Vedant Khanapurkar", font=f_sm, fill=(0, 0, 0))
    d.text((40, 200), "DOB: 12/05/2004   Male", font=f_sm, fill=(0, 0, 0))
    d.text((40, 260), "4321 8765 1098", font=f_lg, fill=(0, 0, 0))
    return _to_png_bytes(im)


def _make_pan() -> bytes:
    f_lg, f_sm = _fonts()
    im = Image.new("RGB", (760, 460), (210, 232, 250))
    d = ImageDraw.Draw(im)
    d.text((40, 30), "INCOME TAX DEPARTMENT   GOVT. OF INDIA", font=f_lg, fill=(10, 40, 110))
    d.text((40, 85), "Permanent Account Number Card", font=f_sm, fill=(0, 0, 0))
    d.text((40, 160), "ABCDE1234F", font=f_lg, fill=(0, 0, 0))
    d.text((40, 220), "Name: ABHISHEK SHARMA", font=f_sm, fill=(0, 0, 0))
    return _to_png_bytes(im)


def _make_driving_license() -> bytes:
    f_lg, f_sm = _fonts()
    im = Image.new("RGB", (760, 460), (250, 248, 240))
    d = ImageDraw.Draw(im)
    d.text((40, 30), "UNION OF INDIA - DRIVING LICENCE", font=f_lg, fill=(10, 40, 110))
    d.text((40, 90), "KA25 20220012345  DOB: 12/05/2004", font=f_sm, fill=(0, 0, 0))
    d.text((40, 150), "Name: VEDANT KHANAPURKAR", font=f_sm, fill=(0, 0, 0))
    return _to_png_bytes(im)


def _make_landscape() -> bytes:
    im = Image.new("RGB", (700, 440), (135, 206, 235))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 260, 700, 440], fill=(34, 139, 34))
    d.ellipse([480, 40, 580, 140], fill=(255, 215, 0))
    return _to_png_bytes(im)


def _make_receipt() -> bytes:
    f_lg, f_sm = _fonts()
    im = Image.new("RGB", (700, 440), (255, 255, 255))
    d = ImageDraw.Draw(im)
    d.text((40, 30), "SPICY BITE CAFE - TAX INVOICE", font=f_lg, fill=(0, 0, 0))
    d.text((40, 90), "Masala Dosa x 2   Subtotal Rs 120", font=f_sm, fill=(0, 0, 0))
    d.text((40, 150), "Total Paid: Rs 160  Thank you for shopping", font=f_sm, fill=(0, 0, 0))
    return _to_png_bytes(im)


def _make_code_screenshot() -> bytes:
    f_lg, f_sm = _fonts()
    im = Image.new("RGB", (760, 460), (30, 30, 30))
    d = ImageDraw.Draw(im)
    d.text((30, 40), "def calculate_fibonacci(n):", font=f_lg, fill=(180, 230, 180))
    d.text((30, 100), "    if n <= 1: return n", font=f_sm, fill=(220, 220, 220))
    d.text((30, 150), "    console.log('hello world');", font=f_sm, fill=(220, 220, 220))
    return _to_png_bytes(im)


def run_all_tests():
    db_mod.init_db()
    client = TestClient(app_mod.app)

    conn = db_mod.get_connection()
    conn.execute(
        "INSERT OR IGNORE INTO users (usn, name, email, password, department, year, role) VALUES ('PRT-IDQA', 'External QA User', 'idqa.guest@gmail.com', ?, 'External Guest', 0, 'participant')",
        (db_mod._bcrypt_hash_password("PassSecure@2026!"),),
    )
    conn.commit()
    conn.close()

    stu_hdrs = {"Authorization": f"Bearer {client.post('/api/auth/login', json={'identifier': '2VD24CI059', 'password': 'vedak2547'}).json()['token']}"}
    prt_hdrs = {"Authorization": f"Bearer {client.post('/api/auth/login', json={'identifier': 'idqa.guest@gmail.com', 'password': 'PassSecure@2026!'}).json()['token']}"}

    # 1. Valid IDs pass cleanly
    r1 = client.post("/api/registrations/upload-id", data={"doc_type": "college_id"}, files={"file": ("clg.png", _make_college_id(), "image/png")}, headers=stu_hdrs)
    assert r1.status_code == 200, r1.text
    r1_rot = client.post("/api/registrations/upload-id", data={"doc_type": "college_id"}, files={"file": ("clg_rot.png", _make_college_id(rotate=90), "image/png")}, headers=stu_hdrs)
    assert r1_rot.status_code == 200, r1_rot.text

    for dtype, img_bytes in (
        ("aadhaar", _make_aadhaar()),
        ("pan", _make_pan()),
        ("govt_id", _make_driving_license()),
        ("govt_id", _make_aadhaar()),
        ("college_id", _make_college_id()),
    ):
        r_ok = client.post("/api/registrations/upload-id", data={"doc_type": dtype}, files={"file": (f"{dtype}.png", img_bytes, "image/png")}, headers=prt_hdrs)
        assert r_ok.status_code == 200, f"Expected valid {dtype} upload to pass, got {r_ok.status_code}: {r_ok.text}"
    print("[PASS] 1. Valid College ID (upright & 90-deg rotated), Aadhaar, PAN & Driving Licence accepted")

    # 2. Non-ID images MUST be rejected with 400
    bad_cases = [
        ("1x1_pixel", "aadhaar", _make_1x1_png(), prt_hdrs),
        ("blank_white", "govt_id", _to_png_bytes(Image.new("RGB", (600, 400), (255, 255, 255))), prt_hdrs),
        ("landscape_photo", "govt_id", _make_landscape(), prt_hdrs),
        ("landscape_clg", "college_id", _make_landscape(), stu_hdrs),
        ("restaurant_receipt", "govt_id", _make_receipt(), prt_hdrs),
        ("restaurant_receipt_pan", "pan", _make_receipt(), prt_hdrs),
        ("code_screenshot", "college_id", _make_code_screenshot(), stu_hdrs),
    ]
    for label, dtype, img_bytes, hdrs in bad_cases:
        r_bad = client.post("/api/registrations/upload-id", data={"doc_type": dtype}, files={"file": (f"{label}.png", img_bytes, "image/png")}, headers=hdrs)
        assert r_bad.status_code == 400, f"Expected {label} ({dtype}) to be rejected 400, got {r_bad.status_code}: {r_bad.text}"
    print("[PASS] 2. Non-ID images (1x1, blank, landscape photo, restaurant invoice, code screenshot) rejected 400")

    # 3. Mismatched ID categories rejected with helpful guidance
    mismatch_cases = [
        ("aadhaar_as_college", "college_id", _make_aadhaar(), stu_hdrs),
        ("pan_as_college", "college_id", _make_pan(), stu_hdrs),
        ("college_as_aadhaar", "aadhaar", _make_college_id(), prt_hdrs),
        ("college_as_pan", "pan", _make_college_id(), prt_hdrs),
        ("college_as_govt", "govt_id", _make_college_id(), prt_hdrs),
        ("pan_as_aadhaar", "aadhaar", _make_pan(), prt_hdrs),
    ]
    for label, dtype, img_bytes, hdrs in mismatch_cases:
        r_mis = client.post("/api/registrations/upload-id", data={"doc_type": dtype}, files={"file": (f"{label}.png", img_bytes, "image/png")}, headers=hdrs)
        assert r_mis.status_code == 400, f"Expected mismatch {label} to be rejected 400, got {r_mis.status_code}: {r_mis.text}"
    print("[PASS] 3. Mismatched ID document types rejected with clear HTTP 400 messages")
    print("\nALL ID DOCUMENT VERIFICATION TESTS PASSED!")


if __name__ == "__main__":
    try:
        run_all_tests()
    finally:
        shutil.rmtree(TMP_DIR, ignore_errors=True)
