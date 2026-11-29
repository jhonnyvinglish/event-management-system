"""
Notification & Email Dispatch Service
Handles in-app notifications, event confirmation emails, and registered-attendee email/Gmail broadcasts.
"""

import os
import uuid
import smtplib
from email.message import EmailMessage
from datetime import datetime
from typing import Optional, List, Dict, Any

from .database import normalize_department_name


def send_notification(cursor, conn, usn: str, title: str, message: str, notif_type: str = "info"):
    """Inserts a real-time notification into the database for a user."""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute(
        """
        INSERT INTO notifications (usn, title, message, type, is_read, created_at)
        VALUES (?, ?, ?, ?, 0, ?)
        """,
        (usn, title, message, notif_type, now_str),
    )
    if conn is not None:
        conn.commit()


def dispatch_app_email(
    cursor,
    recipient_email: str,
    subject: str,
    body: str,
    email_type: str = "general",
    usn: Optional[str] = None,
    event_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Dispatch an email via configured SMTP relay (e.g., Gmail SMTP when SMTP_HOST is set)
    and persist an auditable delivery record in `email_logs`.
    """
    log_id = f"MAIL-{uuid.uuid4().hex[:10].upper()}"
    clean_email = str(recipient_email or "").strip()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    if "@" not in clean_email:
        cursor.execute(
            """
            INSERT INTO email_logs (
                log_id, recipient_email, usn, event_id, email_type, subject, body,
                delivery_mode, status, error_detail, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'skipped', 'skipped', 'Missing recipient email address', ?)
            """,
            (log_id, clean_email, usn, event_id, email_type, subject, body, now_str),
        )
        return {
            "log_id": log_id,
            "recipient_email": clean_email,
            "sent_to": clean_email,
            "delivery_mode": "skipped",
            "status": "skipped",
        }

    smtp_host = os.environ.get("SMTP_HOST", "").strip()
    delivery_mode = "local_outbox"
    status = "sent"
    error_detail = ""

    if smtp_host:
        try:
            smtp_port = int(os.environ.get("SMTP_PORT", "587"))
            smtp_user = os.environ.get("SMTP_USER", "").strip()
            smtp_pass = os.environ.get("SMTP_PASSWORD", "").strip()
            smtp_from = os.environ.get("SMTP_FROM", smtp_user or "noreply@klsvdit.edu.in").strip()

            msg = EmailMessage()
            msg["Subject"] = subject
            msg["From"] = smtp_from
            msg["To"] = clean_email
            msg.set_content(body)

            with smtplib.SMTP(smtp_host, smtp_port, timeout=8) as server:
                server.starttls()
                if smtp_user and smtp_pass:
                    server.login(smtp_user, smtp_pass)
                server.send_message(msg)
            delivery_mode = "smtp_email"
            status = "sent"
        except Exception as exc:
            delivery_mode = "smtp_fallback_outbox"
            status = "logged"
            error_detail = str(exc)[:300]

    cursor.execute(
        """
        INSERT INTO email_logs (
            log_id, recipient_email, usn, event_id, email_type, subject, body,
            delivery_mode, status, error_detail, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (log_id, clean_email, usn, event_id, email_type, subject, body, delivery_mode, status, error_detail, now_str),
    )

    return {
        "log_id": log_id,
        "recipient_email": clean_email,
        "sent_to": clean_email,
        "delivery_mode": delivery_mode,
        "status": status,
        "created_at": now_str,
    }


def send_registration_confirmation_email(
    cursor,
    usn: str,
    event_info: Dict[str, Any],
    issued_registrations: List[Dict[str, Any]],
    total_amount: float = 0.0,
    utr_number: Optional[str] = None,
) -> Dict[str, Any]:
    """Send a registration confirmation email to the registrant's registered email address."""
    cursor.execute(
        "SELECT usn, name, email, role FROM users WHERE UPPER(usn) = UPPER(?)",
        ((usn or "").strip(),),
    )
    user_row = cursor.fetchone()
    user_dict = dict(user_row) if user_row else {}

    resolved_usn = user_dict.get("usn") or usn
    recipient_email = (user_dict.get("email") or "").strip()
    recipient_name = (user_dict.get("name") or resolved_usn or "Attendee").strip()
    recipient_role = (user_dict.get("role") or "student").capitalize()

    event_id = event_info.get("event_id") or ""
    event_title = event_info.get("title") or "Campus Event"
    event_date = event_info.get("start_date") or event_info.get("date") or "TBD"
    event_time = event_info.get("time") or "TBD"
    event_venue = event_info.get("venue") or "KLS VDIT Campus"

    reg_ids = [r.get("reg_id") for r in (issued_registrations or []) if r.get("reg_id")]
    qty = max(1, len(reg_ids))
    payment_line = (
        f"INR {float(total_amount):.2f} (UPI Verified · UTR: {utr_number})"
        if float(total_amount or 0) > 0
        else "Free / Institutional Pass"
    )

    subject = f"Registration Confirmed: {event_title} — KLS VDIT Campus Events"
    body = (
        f"Hello {recipient_name} ({recipient_role}),\n\n"
        f"Your registration has been confirmed for the following event:\n"
        f"- Event: {event_title} ({event_id})\n"
        f"- Date & Time: {event_date} at {event_time}\n"
        f"- Venue: {event_venue}\n"
        f"- Passes Booked: {qty}\n"
        f"- Ticket IDs: {', '.join(reg_ids) if reg_ids else 'Generated in My Tickets'}\n"
        f"- Payment: {payment_line}\n\n"
        "Please present your digital QR pass(es) and uploaded ID proof(s) at the event check-in counter.\n\n"
        "Regards,\n"
        "KLS VDIT Campus Events Team"
    )

    return dispatch_app_email(
        cursor=cursor,
        recipient_email=recipient_email,
        subject=subject,
        body=body,
        email_type="confirmation",
        usn=resolved_usn,
        event_id=event_id,
    )


def broadcast_notification(cursor, conn, title: str, message: str, department: str = "All", notif_type: str = "broadcast") -> int:
    """Broadcasts an announcement into the in-app notifications inbox (used on new event publishing)."""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute("SELECT usn, department FROM users WHERE LOWER(COALESCE(role, 'student')) = 'student'")
    rows = cursor.fetchall()

    norm_target = normalize_department_name(department) if department and department.strip().lower() != "all" else "All"
    recipients = []
    for r in rows:
        if norm_target == "All" or normalize_department_name(r["department"]) == norm_target:
            recipients.append(r["usn"])

    for target_usn in recipients:
        cursor.execute(
            """
            INSERT INTO notifications (usn, title, message, type, is_read, created_at)
            VALUES (?, ?, ?, ?, 0, ?)
            """,
            (target_usn, title, message, notif_type, now_str),
        )

    if conn is not None:
        conn.commit()
    return len(recipients)


def broadcast_to_registered_attendees(
    cursor,
    conn,
    title: str,
    message: str,
    department: str = "All",
    event_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Send an Admin broadcast alert via registered email/Gmail (and in-app inbox) strictly to
    students and participants who have registered for the targeted event(s).
    """
    clean_eid = (event_id or "").strip()
    filter_single = bool(clean_eid and clean_eid.lower() != "all")

    sql = """
    SELECT UPPER(u.usn) AS usn_upper,
           MAX(u.usn) AS usn,
           MAX(u.name) AS name,
           MAX(u.email) AS email,
           MAX(LOWER(COALESCE(u.role, 'student'))) AS role,
           MAX(COALESCE(u.department, 'General')) AS department,
           MAX(r.event_id) AS event_id,
           GROUP_CONCAT(DISTINCT e.title) AS event_titles
    FROM registrations r
    JOIN users u ON UPPER(r.usn) = UPPER(u.usn)
    JOIN events e ON r.event_id = e.event_id
    WHERE LOWER(COALESCE(u.role, 'student')) IN ('student', 'participant')
    """
    params: List[Any] = []
    if filter_single:
        sql += " AND r.event_id = ?"
        params.append(clean_eid)
    sql += " GROUP BY UPPER(u.usn) ORDER BY MAX(u.name) ASC"

    cursor.execute(sql, params)
    rows = cursor.fetchall()

    norm_target = normalize_department_name(department) if department and department.strip().lower() != "all" else "All"
    matched = []
    for row in rows:
        rec = dict(row)
        if norm_target != "All" and normalize_department_name(rec.get("department")) != norm_target:
            continue
        matched.append(rec)

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    recipient_emails: List[str] = []
    emailed_count = 0
    smtp_sent_count = 0

    for rec in matched:
        target_usn = rec["usn"]
        target_email = (rec.get("email") or "").strip()
        target_name = (rec.get("name") or target_usn).strip()
        ev_titles = rec.get("event_titles") or (clean_eid if filter_single else "Campus Event")

        cursor.execute(
            """
            INSERT INTO notifications (usn, title, message, type, is_read, created_at)
            VALUES (?, ?, ?, 'broadcast', 0, ?)
            """,
            (target_usn, title, message, now_str),
        )

        email_subject = f"[Campus Events Alert] {title}"
        email_body = (
            f"Hello {target_name},\n\n"
            f"Important announcement regarding your registered event ({ev_titles}):\n\n"
            f"{title}\n"
            f"{message}\n\n"
            "Regards,\n"
            "KLS VDIT Campus Events Administration"
        )
        res = dispatch_app_email(
            cursor=cursor,
            recipient_email=target_email,
            subject=email_subject,
            body=email_body,
            email_type="broadcast",
            usn=target_usn,
            event_id=clean_eid if filter_single else rec.get("event_id"),
        )
        if res["status"] != "skipped" and target_email:
            emailed_count += 1
            recipient_emails.append(target_email)
            if res["delivery_mode"] == "smtp_email":
                smtp_sent_count += 1

    if conn is not None:
        conn.commit()

    return {
        "recipients_count": len(matched),
        "emailed_count": emailed_count,
        "smtp_sent_count": smtp_sent_count,
        "recipient_emails": recipient_emails,
        "delivery_mode": "smtp_email" if smtp_sent_count > 0 else "local_outbox",
        "event_id": clean_eid if filter_single else "All",
    }


def get_student_notifications(cursor, usn: str):
    """Fetches unread & recent notifications for a specific user."""
    cursor.execute(
        """
        SELECT * FROM notifications
        WHERE UPPER(usn) = UPPER(?)
        ORDER BY created_at DESC
        LIMIT 30
        """,
        (usn,),
    )
    return [dict(row) for row in cursor.fetchall()]


def get_user_email_logs(
    cursor,
    user: dict,
    all_logs: bool = False,
    email_type: Optional[str] = None,
    event_id: Optional[str] = None,
    limit: int = 50,
) -> List[Dict[str, Any]]:
    """Return outbound email audit records scoped to requester (or all for Admin/Faculty)."""
    clauses = []
    params: List[Any] = []
    role_lower = str((user or {}).get("role") or "").strip().lower()
    usn = str((user or {}).get("usn") or "").strip()
    email = str((user or {}).get("email") or "").strip()

    if not (all_logs and role_lower in ("admin", "faculty", "staff")):
        clauses.append("(UPPER(COALESCE(usn, '')) = UPPER(?) OR LOWER(COALESCE(recipient_email, '')) = LOWER(?))")
        params.extend([usn, email])

    if email_type and email_type.strip():
        clauses.append("LOWER(email_type) = LOWER(?)")
        params.append(email_type.strip())
    if event_id and event_id.strip():
        clauses.append("event_id = ?")
        params.append(event_id.strip())

    sql = "SELECT * FROM email_logs"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY created_at DESC, rowid DESC LIMIT ?"
    params.append(max(1, min(200, int(limit or 50))))

    cursor.execute(sql, params)
    return [dict(row) for row in cursor.fetchall()]


def mark_as_read(cursor, conn, notif_id: int, usn: Optional[str] = None) -> int:
    """Marks a notification as read, scoped to owner USN when provided."""
    if usn:
        cursor.execute("UPDATE notifications SET is_read = 1 WHERE id = ? AND UPPER(usn) = UPPER(?)", (notif_id, usn))
    else:
        cursor.execute("UPDATE notifications SET is_read = 1 WHERE id = ?", (notif_id,))
    conn.commit()
    return cursor.rowcount
