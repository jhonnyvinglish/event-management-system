"""
QR Code Service for Event Registration & Attendance
Handles:
1. Generation of secure ticket passes with encrypted/hashed QR codes.
2. QR code image rendering (Base64 PNG or SVG).
3. Attendance check-in validation against database records.
"""

import base64
import html
import hmac
import io
import hashlib
from datetime import datetime

try:
    from .database import get_or_create_auth_secret
except ImportError:
    from database import get_or_create_auth_secret

try:
    import qrcode
    from PIL import Image
    QR_LIBRARY_AVAILABLE = True
except ImportError:
    QR_LIBRARY_AVAILABLE = False

def generate_ticket_token(event_id: str, usn: str, reg_id: str) -> str:
    """Generates an HMAC-signed security token for the digital ticket.
    
    Uses full 32-char (128-bit) HMAC-SHA256 for collision resistance.
    Format: TICKET:{event_id}:{usn}:{reg_id}:{token_hash}
    """
    secret = get_or_create_auth_secret().encode("utf-8")
    raw = f"{event_id}|{usn}|{reg_id}".encode("utf-8")
    # Use full 32-char (128-bit) HMAC instead of truncated 12-char (48-bit)
    token_hash = hmac.new(secret, raw, hashlib.sha256).hexdigest()[:32].upper()
    return f"TICKET:{event_id}:{usn}:{reg_id}:{token_hash}"

def generate_qr_data_uri(content_string: str) -> str:
    """Generates a Base64 PNG data URI for the QR code, or an SVG fallback."""
    if QR_LIBRARY_AVAILABLE:
        try:
            qr = qrcode.QRCode(
                version=1,
                error_correction=qrcode.constants.ERROR_CORRECT_M,
                box_size=8,
                border=2,
            )
            qr.add_data(content_string)
            qr.make(fit=True)
            img = qr.make_image(fill_color="#1e1b4b", back_color="#ffffff")
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            img_b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
            return f"data:image/png;base64,{img_b64}"
        except Exception as e:
            print("[QR] Pillow rendering fallback:", e)

    # Fallback SVG QR placeholder / quick generator
    escaped_text = html.escape(str(content_string or ""), quote=True)
    svg_fallback = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200" width="200" height="200">
      <rect width="200" height="200" fill="#f8fafc" rx="8"/>
      <rect x="20" y="20" width="40" height="40" fill="#1e1b4b"/>
      <rect x="25" y="25" width="30" height="30" fill="#ffffff"/>
      <rect x="30" y="30" width="20" height="20" fill="#1e1b4b"/>
      <rect x="140" y="20" width="40" height="40" fill="#1e1b4b"/>
      <rect x="145" y="25" width="30" height="30" fill="#ffffff"/>
      <rect x="150" y="30" width="20" height="20" fill="#1e1b4b"/>
      <rect x="20" y="140" width="40" height="40" fill="#1e1b4b"/>
      <rect x="25" y="145" width="30" height="30" fill="#ffffff"/>
      <rect x="30" y="150" width="20" height="20" fill="#1e1b4b"/>
      <rect x="80" y="80" width="40" height="40" fill="#3b82f6" rx="4"/>
      <text x="100" y="105" font-size="11" text-anchor="middle" fill="#ffffff" font-family="sans-serif" font-weight="bold">QR PASS</text>
      <text x="100" y="175" font-size="8" text-anchor="middle" fill="#64748b" font-family="sans-serif">{escaped_text[:24]}...</text>
    </svg>"""
    svg_b64 = base64.b64encode(svg_fallback.encode()).decode("utf-8")
    return f"data:image/svg+xml;base64,{svg_b64}"

def verify_and_checkin(cursor, conn, qr_token: str):
    """
    Validates the scanned QR token and updates attendance.
    Returns: dict(status, message, registration, student, event)
    """
    token_str = (qr_token or "").strip()
    if not token_str:
        return {
            "success": False,
            "status": "INVALID",
            "message": "Invalid QR Code! Empty ticket token submitted."
        }
    
    # Verify token format: TICKET:{event_id}:{usn}:{reg_id}:{token_hash}
    if not token_str.startswith("TICKET:"):
        return {
            "success": False,
            "status": "INVALID",
            "message": "Invalid QR Code format! Expected TICKET: prefix."
        }
    
    parts = token_str.split(":")
    if len(parts) != 5:
        return {
            "success": False,
            "status": "INVALID",
            "message": "Invalid QR Code format! Expected TICKET:event_id:usn:reg_id:hash"
        }
    
    _, event_id, usn, reg_id, token_hash = parts
    
    # Verify HMAC
    secret = get_or_create_auth_secret().encode("utf-8")
    raw = f"{event_id}|{usn}|{reg_id}".encode("utf-8")
    expected_hash = hmac.new(secret, raw, hashlib.sha256).hexdigest()[:32].upper()
    
    if not hmac.compare_digest(token_hash, expected_hash):
        return {
            "success": False,
            "status": "INVALID",
            "message": "Invalid QR Code! HMAC verification failed."
        }
    
    # Query registration by verified token only (no reg_id fallback)
    cursor.execute("""
    SELECT r.*, e.title as event_title, e.date as event_date, e.venue as event_venue,
           u.name as student_name, u.department as student_dept, u.year as student_year
    FROM registrations r
    JOIN events e ON r.event_id = e.event_id
    JOIN users u ON r.usn = u.usn
    WHERE r.qr_token = ?
    """, (token_str,))
    
    row = cursor.fetchone()
    if not row:
        return {
            "success": False,
            "status": "INVALID",
            "message": "Invalid QR Code! No registration found for this token."
        }
    
    reg_dict = dict(row)
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    pay_status = (reg_dict.get("payment_status") or "").strip().lower()
    if pay_status in ("refunded", "failed", "pending", "authorized", "cancelled"):
        return {
            "success": False,
            "status": "PAYMENT_INVALID",
            "message": f"Ticket cannot be checked in because payment status is '{reg_dict.get('payment_status')}'.",
            "data": reg_dict,
        }

    if reg_dict["attended"] == 1:
        return {
            "success": False,
            "status": "ALREADY_CHECKED_IN",
            "message": f"Student already checked in at {reg_dict['attended_at']}!",
            "data": reg_dict
        }

    # Mark attendance
    cursor.execute("""
    UPDATE registrations
    SET attended = 1, attended_at = ?
    WHERE reg_id = ?
    """, (now_str, reg_dict["reg_id"]))

    # Increment actual turnout on event
    cursor.execute("""
    UPDATE events
    SET actual_turnout = actual_turnout + 1
    WHERE event_id = ?
    """, (reg_dict["event_id"],))

    conn.commit()
    reg_dict["attended"] = 1
    reg_dict["attended_at"] = now_str

    return {
        "success": True,
        "status": "VERIFIED_CHECKIN",
        "message": f"Attendance successfully marked for {reg_dict['student_name']} ({reg_dict['usn']})!",
        "data": reg_dict
    }
