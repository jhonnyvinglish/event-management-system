"""
Real Email Delivery & Real-Time Broadcast Notification Service
KLS VDIT Campus Events Management System

Implements:
1. Production-ready transactional & broadcast email delivery via Brevo API, Resend API,
   or authenticated SMTP relay (never fabricates delivery when unconfigured).
2. Responsive, XSS-safe HTML + plain-text email templates matching institutional spec.
3. Duplicate email prevention (`dedup_key`) and safe background exponential-backoff retries.
4. Real-time per-user Server-Sent Events (SSE) broker + Firestore dual-write & snapshot bridge.
5. Role-enforced Broadcast Messaging (Admin global/scoped + Faculty event-managed audiences),
   scheduled announcements, user communication preferences, and automatic event update alerts.
"""

from __future__ import annotations

import asyncio
import hashlib
import html
import json
import logging
import os
import re
import smtplib
import threading
import time
import uuid
from datetime import datetime, timedelta
from email.message import EmailMessage
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

import httpx

from .database import get_connection, normalize_department_name
from .firebase_service import (
    delete_document as _fb_delete_document,
    sync_document as _fb_sync_document,
    sync_sqlite_query_to_firestore as _fb_sync_query,
)

logger = logging.getLogger("notification_service")
if not logger.handlers:
    logging.basicConfig(level=logging.INFO)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_FILE_PATH = os.path.join(BASE_DIR, ".env")
_ENV_MTIME: Optional[float] = None
_LAST_DOTENV_VALUES: Dict[str, str] = {}

EMAIL_HTTP_TIMEOUT_SECONDS = 8.0
EMAIL_RETRY_DELAYS_SECONDS = (2, 6, 15)

EMAIL_REGEX = re.compile(
    r"^[a-zA-Z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?"
    r"(?:\.[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?)+$"
)


def _refresh_env_if_changed() -> None:
    """Reload `.env` dynamically whenever modified on disk without clobbering process overrides."""
    global _ENV_MTIME
    if not os.path.isfile(ENV_FILE_PATH):
        return
    try:
        mtime = os.path.getmtime(ENV_FILE_PATH)
        if _ENV_MTIME is not None and mtime == _ENV_MTIME:
            return
        _ENV_MTIME = mtime
        with open(ENV_FILE_PATH, "r", encoding="utf-8") as fh:
            for raw in fh:
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k = k.strip()
                v = v.strip()
                if len(v) >= 2 and v[0] == v[-1] and v[0] in ('"', "'"):
                    v = v[1:-1]
                if k:
                    if k not in os.environ or os.environ.get(k) == _LAST_DOTENV_VALUES.get(k):
                        os.environ[k] = v
                    _LAST_DOTENV_VALUES[k] = v
    except Exception:
        pass


# =====================================================================
# REAL-TIME IN-APP NOTIFICATION BROKER (SSE PUSH + FIRESTORE BRIDGE)
# =====================================================================
class NotificationBroker:
    """Thread-safe pub/sub broker delivering live notifications over SSE without page refresh."""

    def __init__(self):
        self._lock = threading.Lock()
        self._subs: Dict[str, Set[Tuple[asyncio.AbstractEventLoop, asyncio.Queue]]] = {}
        self._recent_ids_lock = threading.Lock()
        self._recent_notif_ids: Dict[str, float] = {}

    def subscribe(self, usn: str, loop: asyncio.AbstractEventLoop) -> asyncio.Queue:
        key = str(usn or "").strip().upper()
        q: asyncio.Queue = asyncio.Queue(maxsize=100)
        with self._lock:
            self._subs.setdefault(key, set()).add((loop, q))
        return q

    def unsubscribe(self, usn: str, loop: asyncio.AbstractEventLoop, q: asyncio.Queue) -> None:
        key = str(usn or "").strip().upper()
        with self._lock:
            bucket = self._subs.get(key)
            if bucket:
                bucket.discard((loop, q))
                if not bucket:
                    self._subs.pop(key, None)

    def _should_dedup_push(self, notif_id: Any) -> bool:
        if not notif_id:
            return False
        key = str(notif_id)
        now = time.monotonic()
        with self._recent_ids_lock:
            # Prune entries older than 60s
            expired = [k for k, ts in self._recent_notif_ids.items() if now - ts > 60.0]
            for ek in expired:
                self._recent_notif_ids.pop(ek, None)
            if key in self._recent_notif_ids:
                return True
            self._recent_notif_ids[key] = now
            return False

    def publish(self, usn: str, payload: Dict[str, Any]) -> int:
        """Push a notification JSON payload to all active SSE streams for `usn`."""
        key = str(usn or "").strip().upper()
        if not key:
            return 0
        nid = payload.get("notification_id") or payload.get("id")
        if self._should_dedup_push(nid):
            return 0

        with self._lock:
            targets = list(self._subs.get(key, set()))
        delivered = 0
        for loop, q in targets:
            try:
                def _enqueue(queue_ref=q, item=payload):
                    if queue_ref.full():
                        try:
                            queue_ref.get_nowait()
                        except Exception:
                            pass
                    try:
                        queue_ref.put_nowait(item)
                    except Exception:
                        pass

                loop.call_soon_threadsafe(_enqueue)
                delivered += 1
            except Exception:
                pass
        return delivered


_NOTIFICATION_BROKER = NotificationBroker()


def get_notification_broker() -> NotificationBroker:
    return _NOTIFICATION_BROKER


def publish_firestore_notification_snapshot(change_type: str, doc_id: str, doc_data: Dict[str, Any]) -> None:
    """Bridge Firestore real-time `on_snapshot` additions directly into SSE streams."""
    if str(change_type or "").upper() != "ADDED" or not doc_data:
        return
    target_usn = str(doc_data.get("usn") or doc_data.get("recipient_id") or "").strip()
    if not target_usn or int(doc_data.get("is_read") or 0) == 1:
        return
    _NOTIFICATION_BROKER.publish(target_usn, doc_data)


# =====================================================================
# REAL EMAIL PROVIDER CONFIG & HTML TEMPLATES
# =====================================================================
def get_email_config() -> Dict[str, Any]:
    """
    Resolve configured production email provider without exposing API keys or passwords.
    Supports Brevo API, Resend API, or authenticated SMTP relay.
    """
    _refresh_env_if_changed()
    explicit_provider = (os.environ.get("EMAIL_PROVIDER") or "").strip().lower()
    brevo_key = (os.environ.get("BREVO_API_KEY") or "").strip()
    resend_key = (os.environ.get("RESEND_API_KEY") or "").strip()
    smtp_host = (os.environ.get("SMTP_HOST") or "").strip()
    smtp_port = int(os.environ.get("SMTP_PORT", "587") or 587)
    smtp_user = (os.environ.get("SMTP_USER") or "").strip()
    smtp_password = (os.environ.get("SMTP_PASSWORD") or "").strip()

    from_email = (
        os.environ.get("EMAIL_FROM_ADDRESS")
        or os.environ.get("SMTP_FROM")
        or smtp_user
        or "noreply@klsvdit.edu.in"
    ).strip()
    from_name = (os.environ.get("EMAIL_FROM_NAME") or "KLS VDIT Campus Events").strip()
    reply_to = (os.environ.get("EMAIL_REPLY_TO") or from_email).strip()
    contact_info = (os.environ.get("EMAIL_CONTACT_INFO") or "events@klsvdit.edu.in").strip()

    provider = explicit_provider
    if not provider:
        if brevo_key:
            provider = "brevo"
        elif resend_key:
            provider = "resend"
        elif smtp_host:
            provider = "smtp"
        else:
            provider = "unconfigured"

    configured = False
    if provider == "brevo":
        configured = bool(brevo_key and from_email)
    elif provider == "resend":
        configured = bool(resend_key and from_email)
    elif provider == "smtp":
        configured = bool(smtp_host and from_email)

    return {
        "provider": provider if configured or provider in ("brevo", "resend", "smtp") else "unconfigured",
        "configured": configured,
        "from_email": from_email,
        "from_name": from_name,
        "reply_to": reply_to,
        "contact_info": contact_info,
        "brevo_key": brevo_key,
        "resend_key": resend_key,
        "smtp_host": smtp_host,
        "smtp_port": smtp_port,
        "smtp_user": smtp_user,
        "smtp_password": smtp_password,
    }


def get_public_email_status() -> Dict[str, Any]:
    """Return safe public status of the configured email service (never exposes secrets)."""
    cfg = get_email_config()
    return {
        "configured": cfg["configured"],
        "provider": cfg["provider"],
        "from_email": cfg["from_email"],
        "from_name": cfg["from_name"],
        "contact_info": cfg["contact_info"],
    }


def _sanitize_header_text(val: str) -> str:
    return str(val or "").replace("\r", " ").replace("\n", " ").strip()


def _wrap_html_email_layout(heading: str, badge_text: str, body_html: str, contact_info: str) -> str:
    safe_heading = html.escape(heading)
    safe_badge = html.escape(badge_text)
    safe_contact = html.escape(contact_info)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{safe_heading}</title>
</head>
<body style="margin:0;padding:0;background-color:#F5F2EB;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;color:#16181D;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background-color:#F5F2EB;padding:24px 12px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:600px;background-color:#FCFBF7;border:1px solid #DCD5C7;border-radius:12px;overflow:hidden;">
          <tr>
            <td style="background-color:#EAE4D7;padding:20px 24px;border-bottom:1px solid #DCD5C7;">
              <div style="font-size:12px;font-weight:600;color:#1D4ED8;margin-bottom:4px;">{safe_badge}</div>
              <div style="font-size:20px;font-weight:700;color:#16181D;line-height:1.3;">{safe_heading}</div>
            </td>
          </tr>
          <tr>
            <td style="padding:24px;font-size:14px;line-height:1.6;color:#2E323B;">
              {body_html}
            </td>
          </tr>
          <tr>
            <td style="background-color:#FAF8F3;padding:16px 24px;border-top:1px solid #DCD5C7;font-size:12px;color:#5D626E;">
              KLS VDIT Campus Events Team &middot; Support: {safe_contact}
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


def _send_via_provider(
    recipient_email: str,
    subject: str,
    text_body: str,
    html_body: str,
    cfg: Optional[Dict[str, Any]] = None,
) -> Tuple[bool, str, str, str]:
    """
    Execute real outbound email delivery through configured provider (Brevo, Resend, or SMTP).
    Returns: (success, delivery_mode, provider_message_id, sanitized_error)
    """
    resolved = cfg or get_email_config()
    provider = resolved["provider"]
    if not resolved["configured"]:
        return False, "unconfigured", "", "Email provider credentials are not configured in .env."

    safe_subject = _sanitize_header_text(subject)
    from_email = _sanitize_header_text(resolved["from_email"])
    from_name = _sanitize_header_text(resolved["from_name"])
    reply_to = _sanitize_header_text(resolved["reply_to"])

    try:
        if provider == "brevo":
            resp = httpx.post(
                "https://api.brevo.com/v3/smtp/email",
                headers={
                    "api-key": resolved["brevo_key"],
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
                json={
                    "sender": {"name": from_name, "email": from_email},
                    "to": [{"email": recipient_email}],
                    "replyTo": {"email": reply_to},
                    "subject": safe_subject,
                    "htmlContent": html_body or f"<pre>{html.escape(text_body)}</pre>",
                    "textContent": text_body,
                },
                timeout=EMAIL_HTTP_TIMEOUT_SECONDS,
            )
            if 200 <= resp.status_code < 300:
                data = resp.json() if resp.content else {}
                return True, "brevo_api", str(data.get("messageId") or ""), ""
            return False, "brevo_api", "", f"Brevo HTTP {resp.status_code}: {resp.text[:220]}"

        if provider == "resend":
            resp = httpx.post(
                "https://api.resend.com/emails",
                headers={
                    "Authorization": f"Bearer {resolved['resend_key']}",
                    "Content-Type": "application/json",
                },
                json={
                    "from": f"{from_name} <{from_email}>",
                    "to": [recipient_email],
                    "reply_to": reply_to,
                    "subject": safe_subject,
                    "html": html_body or f"<pre>{html.escape(text_body)}</pre>",
                    "text": text_body,
                },
                timeout=EMAIL_HTTP_TIMEOUT_SECONDS,
            )
            if 200 <= resp.status_code < 300:
                data = resp.json() if resp.content else {}
                return True, "resend_api", str(data.get("id") or ""), ""
            return False, "resend_api", "", f"Resend HTTP {resp.status_code}: {resp.text[:220]}"

        if provider == "smtp":
            msg = EmailMessage()
            msg["Subject"] = safe_subject
            msg["From"] = f"{from_name} <{from_email}>" if from_name else from_email
            msg["To"] = recipient_email
            if reply_to:
                msg["Reply-To"] = reply_to
            msg.set_content(text_body)
            if html_body:
                msg.add_alternative(html_body, subtype="html")

            port = int(resolved["smtp_port"] or 587)
            if port == 465:
                with smtplib.SMTP_SSL(resolved["smtp_host"], port, timeout=EMAIL_HTTP_TIMEOUT_SECONDS) as server:
                    if resolved["smtp_user"] and resolved["smtp_password"]:
                        server.login(resolved["smtp_user"], resolved["smtp_password"])
                    server.send_message(msg)
            else:
                with smtplib.SMTP(resolved["smtp_host"], port, timeout=EMAIL_HTTP_TIMEOUT_SECONDS) as server:
                    server.starttls()
                    if resolved["smtp_user"] and resolved["smtp_password"]:
                        server.login(resolved["smtp_user"], resolved["smtp_password"])
                    server.send_message(msg)
            return True, "smtp_email", "", ""

        return False, "unconfigured", "", f"Unsupported email provider '{provider}'."
    except Exception as exc:
        # Sanitize potential secret leakage in exception strings
        err_str = str(exc)
        for secret_val in (resolved.get("brevo_key"), resolved.get("resend_key"), resolved.get("smtp_password")):
            if secret_val:
                err_str = err_str.replace(secret_val, "[REDACTED]")
        return False, f"{provider}_error", "", err_str[:300]


def _schedule_email_retry_worker(log_id: str, recipient_email: str, subject: str, text_body: str, html_body: str) -> None:
    """Retry transient email delivery failures asynchronously with exponential backoff."""
    if os.environ.get("EMAIL_DISABLE_BG_RETRY", "").strip().lower() in ("1", "true", "yes"):
        return

    def _worker():
        for attempt_idx, delay_secs in enumerate(EMAIL_RETRY_DELAYS_SECONDS, start=1):
            time.sleep(delay_secs)
            cfg = get_email_config()
            if not cfg["configured"]:
                break
            ok, delivery_mode, msg_id, err_detail = _send_via_provider(
                recipient_email, subject, text_body, html_body, cfg=cfg
            )
            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            is_last = attempt_idx == len(EMAIL_RETRY_DELAYS_SECONDS)
            new_status = "sent" if ok else ("failed" if is_last else "retrying")
            conn = get_connection()
            cursor = conn.cursor()
            try:
                cursor.execute(
                    """
                    UPDATE email_logs
                    SET status = ?,
                        delivery_mode = ?,
                        provider_message_id = COALESCE(NULLIF(?, ''), provider_message_id),
                        retry_count = ?,
                        error_detail = ?,
                        next_retry_at = ?
                    WHERE log_id = ?
                    """,
                    (
                        new_status,
                        delivery_mode,
                        msg_id,
                        attempt_idx,
                        "" if ok else err_detail,
                        "" if (ok or is_last) else (datetime.now() + timedelta(seconds=delay_secs)).strftime("%Y-%m-%d %H:%M:%S"),
                        log_id,
                    ),
                )
                conn.commit()
                _fb_sync_query(cursor, "email_logs", "log_id", "SELECT * FROM email_logs WHERE log_id = ?", (log_id,))
            finally:
                conn.close()
            if ok:
                return

    threading.Thread(target=_worker, daemon=True, name=f"email-retry-{log_id[-6:]}").start()


def dispatch_app_email(
    cursor,
    recipient_email: str,
    subject: str,
    body: str,
    email_type: str = "general",
    usn: Optional[str] = None,
    event_id: Optional[str] = None,
    html_body: Optional[str] = None,
    dedup_key: Optional[str] = None,
    allow_retry: bool = True,
) -> Dict[str, Any]:
    """
    Dispatch an email via the real configured provider, persist delivery audit logs,
    prevent duplicates via `dedup_key`, and schedule safe retries on transient failures.
    Never fabricates `"sent"` when unconfigured.
    """
    clean_email = str(recipient_email or "").strip()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    clean_dedup = (dedup_key or "").strip()

    if clean_dedup:
        cursor.execute(
            "SELECT log_id, status, delivery_mode FROM email_logs WHERE dedup_key = ? AND status IN ('sent', 'retrying', 'queued') LIMIT 1",
            (clean_dedup,),
        )
        dup_row = cursor.fetchone()
        if dup_row:
            return {
                "log_id": dup_row["log_id"],
                "recipient_email": clean_email,
                "sent_to": clean_email,
                "delivery_mode": dup_row["delivery_mode"],
                "status": "duplicate_skipped",
                "created_at": now_str,
            }

    log_id = f"MAIL-{uuid.uuid4().hex[:10].upper()}"
    if not EMAIL_REGEX.match(clean_email):
        cursor.execute(
            """
            INSERT INTO email_logs (
                log_id, recipient_email, usn, event_id, email_type, subject, body,
                delivery_mode, status, error_detail, created_at, dedup_key, provider
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'skipped', 'skipped', 'Invalid email address format', ?, ?, 'none')
            """,
            (log_id, clean_email, usn, event_id, email_type, subject, body, now_str, clean_dedup),
        )
        return {
            "log_id": log_id,
            "recipient_email": clean_email,
            "sent_to": clean_email,
            "delivery_mode": "skipped",
            "status": "skipped",
            "created_at": now_str,
        }

    cfg = get_email_config()
    eff_html = html_body or _wrap_html_email_layout(
        heading=subject,
        badge_text="KLS VDIT Campus Events",
        body_html="<p style='white-space:pre-line;'>" + html.escape(body) + "</p>",
        contact_info=cfg["contact_info"],
    )

    ok, delivery_mode, msg_id, err_detail = _send_via_provider(
        clean_email, subject, body, eff_html, cfg=cfg
    )

    if ok:
        status = "sent"
        next_retry = ""
    elif not cfg["configured"]:
        status = "failed"
        next_retry = ""
    else:
        status = "retrying" if allow_retry else "failed"
        next_retry = (
            (datetime.now() + timedelta(seconds=EMAIL_RETRY_DELAYS_SECONDS[0])).strftime("%Y-%m-%d %H:%M:%S")
            if allow_retry
            else ""
        )

    cursor.execute(
        """
        INSERT INTO email_logs (
            log_id, recipient_email, usn, event_id, email_type, subject, body,
            delivery_mode, status, error_detail, created_at, dedup_key, provider,
            provider_message_id, retry_count, next_retry_at, html_body
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
        """,
        (
            log_id,
            clean_email,
            usn,
            event_id,
            email_type,
            _sanitize_header_text(subject),
            body,
            delivery_mode,
            status,
            "" if ok else err_detail,
            now_str,
            clean_dedup,
            cfg["provider"],
            msg_id,
            next_retry,
            eff_html,
        ),
    )
    _fb_sync_document(
        "email_logs",
        log_id,
        {
            "log_id": log_id,
            "recipient_email": clean_email,
            "usn": usn,
            "event_id": event_id,
            "email_type": email_type,
            "subject": _sanitize_header_text(subject),
            "body": body,
            "delivery_mode": delivery_mode,
            "status": status,
            "error_detail": "" if ok else err_detail,
            "created_at": now_str,
            "provider": cfg["provider"],
            "provider_message_id": msg_id,
        },
    )

    if not ok and cfg["configured"] and allow_retry:
        _schedule_email_retry_worker(log_id, clean_email, subject, body, eff_html)

    return {
        "log_id": log_id,
        "recipient_email": clean_email,
        "sent_to": clean_email,
        "delivery_mode": delivery_mode,
        "provider": cfg["provider"],
        "provider_message_id": msg_id,
        "status": status,
        "error_detail": "" if ok else err_detail,
        "created_at": now_str,
    }


def send_registration_confirmation_email(
    cursor,
    usn: str,
    event_info: Dict[str, Any],
    issued_registrations: List[Dict[str, Any]],
    total_amount: float = 0.0,
    utr_number: Optional[str] = None,
    payment_id: Optional[str] = None,
    payment_method: Optional[str] = None,
    dedup_key: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Send the automatic registration confirmation email after free registration OR verified payment.
    Respects HTML escaping, duplicate suppression, and required template formatting.
    """
    cursor.execute(
        "SELECT usn, name, email, role, COALESCE(email_opt_in, 1) AS email_opt_in FROM users WHERE UPPER(usn) = UPPER(?)",
        ((usn or "").strip(),),
    )
    user_row = cursor.fetchone()
    user_dict = dict(user_row) if user_row else {}

    resolved_usn = user_dict.get("usn") or usn
    recipient_email = (user_dict.get("email") or "").strip()
    recipient_name = (user_dict.get("name") or resolved_usn or "Attendee").strip()

    event_id = event_info.get("event_id") or ""
    event_title = event_info.get("title") or "Campus Event"
    event_date = event_info.get("start_date") or event_info.get("date") or "TBD"
    event_time = event_info.get("time") or "TBD"
    event_venue = event_info.get("venue") or "KLS VDIT Campus"
    instructions = (event_info.get("description") or "").strip() or "Please bring your college/government ID proof and QR entrance pass."

    reg_ids = [r.get("reg_id") for r in (issued_registrations or []) if r.get("reg_id")]
    primary_reg_id = reg_ids[0] if reg_ids else "Generated in Dashboard"
    qty = max(1, len(reg_ids))

    tx_ref = (payment_id or utr_number or "").strip()
    method_label = (payment_method or "Razorpay").strip().upper()
    if float(total_amount or 0) > 0:
        ref_suffix = f" (Payment ID: {tx_ref})" if tx_ref else ""
        ticket_details = f"{qty} Ticket(s) [{', '.join(reg_ids)}] · Paid INR {float(total_amount):.2f} via {method_label}{ref_suffix}"
    else:
        ticket_details = f"{qty} Ticket(s) [{', '.join(reg_ids)}] · Free Event Pass"

    cfg = get_email_config()
    contact_info = cfg["contact_info"]
    usn_display = resolved_usn if resolved_usn and not str(resolved_usn).startswith("GOOG-") else f"{resolved_usn} (Participant ID)"

    subject = f"Registration Confirmed - {event_title} | KLS VDIT Campus Events"
    text_body = (
        f"Dear {recipient_name},\n\n"
        "Congratulations!\n\n"
        f"Your registration for {event_title} has been successfully confirmed.\n\n"
        "Registration Details:\n\n"
        f"Event: {event_title}\n"
        f"Date: {event_date}\n"
        f"Time: {event_time}\n"
        f"Venue: {event_venue}\n"
        f"Registration ID: {primary_reg_id}\n"
        f"USN / ID: {usn_display}\n"
        "Registration Status: Confirmed\n"
        f"Ticket Details: {ticket_details}\n"
        f"Instructions: {instructions}\n"
        f"Contact: {contact_info}\n\n"
        "You can view your registration details and event ticket in your student dashboard.\n\n"
        "We look forward to your participation!\n\n"
        "Regards,\n"
        "KLS VDIT Campus Events Team"
    )

    body_html = f"""
      <p style="margin-top:0;">Dear <strong>{html.escape(recipient_name)}</strong>,</p>
      <p>Congratulations! Your registration for <strong>{html.escape(event_title)}</strong> has been successfully confirmed.</p>
      <table role="presentation" width="100%" cellspacing="0" cellpadding="8" style="background-color:#FAF8F3;border:1px solid #DCD5C7;border-radius:8px;margin:16px 0;font-size:13px;">
        <tr><td style="color:#5D626E;width:150px;"><strong>Event</strong></td><td>{html.escape(event_title)}</td></tr>
        <tr><td style="color:#5D626E;"><strong>Date</strong></td><td>{html.escape(str(event_date))}</td></tr>
        <tr><td style="color:#5D626E;"><strong>Time</strong></td><td>{html.escape(str(event_time))}</td></tr>
        <tr><td style="color:#5D626E;"><strong>Venue</strong></td><td>{html.escape(str(event_venue))}</td></tr>
        <tr><td style="color:#5D626E;"><strong>Registration ID</strong></td><td style="font-family:monospace;color:#1D4ED8;font-weight:600;">{html.escape(primary_reg_id)}</td></tr>
        <tr><td style="color:#5D626E;"><strong>USN / ID</strong></td><td style="font-family:monospace;">{html.escape(usn_display)}</td></tr>
        <tr><td style="color:#5D626E;"><strong>Status</strong></td><td style="color:#15803D;font-weight:600;">Confirmed</td></tr>
        <tr><td style="color:#5D626E;"><strong>Ticket Details</strong></td><td>{html.escape(ticket_details)}</td></tr>
        <tr><td style="color:#5D626E;"><strong>Instructions</strong></td><td>{html.escape(instructions)}</td></tr>
      </table>
      <p>You can view your registration details and download your QR entrance pass in your student dashboard.</p>
      <p style="margin-bottom:0;">We look forward to your participation!<br><br>Regards,<br><strong>KLS VDIT Campus Events Team</strong></p>
    """
    full_html = _wrap_html_email_layout(
        heading=f"Registration Confirmed: {event_title}",
        badge_text="CONFIRMED REGISTRATION PASS",
        body_html=body_html,
        contact_info=contact_info,
    )

    eff_dedup = (
        dedup_key
        or (f"confirm_pay:{tx_ref}" if tx_ref else f"confirm_reg:{event_id}:{resolved_usn}:{primary_reg_id}")
    )
    return dispatch_app_email(
        cursor=cursor,
        recipient_email=recipient_email,
        subject=subject,
        body=text_body,
        email_type="confirmation",
        usn=resolved_usn,
        event_id=event_id,
        html_body=full_html,
        dedup_key=eff_dedup,
        allow_retry=True,
    )


# =====================================================================
# IN-APP NOTIFICATIONS & READ TRACKING
# =====================================================================
def send_notification(
    cursor,
    conn,
    usn: str,
    title: str,
    message: str,
    notif_type: str = "info",
    message_id: str = "",
    sender_id: str = "",
    sender_name: str = "",
    sender_role: str = "",
    event_id: str = "",
) -> Optional[Dict[str, Any]]:
    """Insert a persistent recipient notification, mirror to Firestore, and push live via SSE."""
    clean_usn = str(usn or "").strip()
    if not clean_usn:
        return None
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute(
        """
        INSERT INTO notifications (
            message_id, usn, sender_id, sender_name, sender_role, event_id,
            title, message, type, is_read, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
        """,
        (message_id, clean_usn, sender_id, sender_name, sender_role, event_id, title, message, notif_type, now_str),
    )
    notif_id = cursor.lastrowid
    notif_uid = f"NOTIF-{notif_id}" if notif_id else f"NOTIF-{uuid.uuid4().hex[:8].upper()}"
    if notif_id:
        cursor.execute("UPDATE notifications SET notification_id = ? WHERE id = ?", (notif_uid, notif_id))
    if conn is not None:
        conn.commit()

    payload = {
        "id": notif_id,
        "notification_id": notif_uid,
        "message_id": message_id,
        "usn": clean_usn,
        "recipient_id": clean_usn,
        "sender_id": sender_id,
        "sender_name": sender_name,
        "sender_role": sender_role,
        "event_id": event_id,
        "title": title,
        "message": message,
        "type": notif_type,
        "is_read": 0,
        "created_at": now_str,
        "read_at": "",
    }
    if notif_id:
        _fb_sync_document("notifications", notif_id, payload)
    _NOTIFICATION_BROKER.publish(clean_usn, payload)
    return payload


def broadcast_notification(cursor, conn, title: str, message: str, department: str = "All", notif_type: str = "broadcast") -> int:
    """Broadcasts a new-event announcement into opted-in student notification inboxes."""
    cursor.execute("SELECT usn, department, COALESCE(in_app_opt_in, 1) AS in_app_opt_in FROM users WHERE LOWER(COALESCE(role, 'student')) = 'student'")
    rows = cursor.fetchall()

    norm_target = normalize_department_name(department) if department and department.strip().lower() != "all" else "All"
    recipients = []
    for r in rows:
        if int(r["in_app_opt_in"] or 0) != 1:
            continue
        if norm_target == "All" or normalize_department_name(r["department"]) == norm_target:
            recipients.append(r["usn"])

    for target_usn in recipients:
        send_notification(
            cursor, None, target_usn, title, message, notif_type,
            sender_id="SYSTEM", sender_name="Campus Events", sender_role="system"
        )

    if conn is not None:
        conn.commit()
    return len(recipients)


# =====================================================================
# REAL-TIME BROADCAST COMPOSER, RBAC AUDIENCES & SCHEDULED DISPATCH
# =====================================================================
ALLOWED_AUDIENCES = {
    "all_students",
    "all_participants",
    "all_users",
    "faculty",
    "event_registered",
    "event_attended",
    "individual_users",
}
ADMIN_GLOBAL_AUDIENCES = {"all_students", "all_participants", "all_users", "faculty"}
ALLOWED_CHANNELS = {"both", "in_app", "email"}


def _check_broadcast_authorization(
    cursor,
    sender: Dict[str, Any],
    audience: str,
    event_id: Optional[str],
    target_user_ids: Optional[List[str]],
) -> None:
    """Enforce strict server-side RBAC on broadcast audiences and event ownership."""
    role = str((sender or {}).get("role") or "student").strip().lower()
    usn = str((sender or {}).get("usn") or "").strip()

    if role not in ("admin", "faculty", "staff"):
        raise PermissionError("Unauthorized: Students and external participants cannot send broadcasts.")
    if audience not in ALLOWED_AUDIENCES:
        raise ValueError(f"Unsupported target audience '{audience}'.")
    if role != "admin" and audience in ADMIN_GLOBAL_AUDIENCES:
        raise PermissionError("Unauthorized: Only Administrators may broadcast to all students, participants, faculty, or all users.")

    clean_eid = (event_id or "").strip()
    filter_single = bool(clean_eid and clean_eid.lower() != "all")

    if audience in ("event_registered", "event_attended") and not filter_single:
        raise ValueError("Please select a specific event for an event-targeted broadcast.")

    if filter_single:
        cursor.execute("SELECT event_id, title, created_by_admin_id, created_by_usn FROM events WHERE event_id = ?", (clean_eid,))
        evt_row = cursor.fetchone()
        if not evt_row:
            raise ValueError(f"Event '{clean_eid}' not found.")
        if role != "admin":
            owner_usn = str(evt_row["created_by_usn"] or "").strip().upper()
            owner_admin = str(evt_row["created_by_admin_id"] or "").strip().upper()
            if usn.upper() not in (owner_usn, owner_admin):
                raise PermissionError(
                    "Unauthorized: Faculty can only broadcast announcements to events they created or are assigned to manage."
                )

    if audience == "individual_users":
        if not target_user_ids:
            raise ValueError("Please specify at least one recipient User ID / USN for individual targeting.")
        if role != "admin" and not filter_single:
            raise PermissionError("Faculty must select one of their managed events when messaging individual registered users.")


def _resolve_broadcast_recipients(
    cursor,
    audience: str,
    event_id: Optional[str],
    department: Optional[str],
    target_user_ids: Optional[List[str]],
) -> Tuple[List[Dict[str, Any]], str]:
    """Query exact recipient profiles scoped by target audience, event, department, and refund status."""
    clean_eid = (event_id or "").strip()
    filter_single = bool(clean_eid and clean_eid.lower() != "all")
    norm_dept = normalize_department_name(department) if department and department.strip().lower() != "all" else "All"

    rows: List[Dict[str, Any]] = []
    if audience == "all_students":
        cursor.execute(
            """
            SELECT usn, name, email, role, department,
                   COALESCE(email_opt_in, 1) AS email_opt_in,
                   COALESCE(in_app_opt_in, 1) AS in_app_opt_in
            FROM users WHERE LOWER(COALESCE(role, '')) = 'student'
            ORDER BY name ASC
            """
        )
        rows = [dict(r) for r in cursor.fetchall()]
    elif audience == "all_participants":
        cursor.execute(
            """
            SELECT usn, name, email, role, department,
                   COALESCE(email_opt_in, 1) AS email_opt_in,
                   COALESCE(in_app_opt_in, 1) AS in_app_opt_in
            FROM users WHERE LOWER(COALESCE(role, '')) = 'participant'
            ORDER BY name ASC
            """
        )
        rows = [dict(r) for r in cursor.fetchall()]
    elif audience == "faculty":
        cursor.execute(
            """
            SELECT usn, name, email, role, department,
                   COALESCE(email_opt_in, 1) AS email_opt_in,
                   COALESCE(in_app_opt_in, 1) AS in_app_opt_in
            FROM users WHERE LOWER(COALESCE(role, '')) IN ('faculty', 'staff', 'admin')
            ORDER BY name ASC
            """
        )
        rows = [dict(r) for r in cursor.fetchall()]
    elif audience == "all_users":
        cursor.execute(
            """
            SELECT usn, name, email, role, department,
                   COALESCE(email_opt_in, 1) AS email_opt_in,
                   COALESCE(in_app_opt_in, 1) AS in_app_opt_in
            FROM users ORDER BY name ASC
            """
        )
        rows = [dict(r) for r in cursor.fetchall()]
    elif audience in ("event_registered", "event_attended"):
        sql = """
        SELECT UPPER(u.usn) AS usn_upper,
               MAX(u.usn) AS usn,
               MAX(u.name) AS name,
               MAX(u.email) AS email,
               MAX(LOWER(COALESCE(u.role, 'student'))) AS role,
               MAX(COALESCE(u.department, 'General')) AS department,
               MAX(COALESCE(u.email_opt_in, 1)) AS email_opt_in,
               MAX(COALESCE(u.in_app_opt_in, 1)) AS in_app_opt_in,
               GROUP_CONCAT(DISTINCT e.title) AS event_titles
        FROM registrations r
        JOIN users u ON UPPER(r.usn) = UPPER(u.usn)
        JOIN events e ON r.event_id = e.event_id
        WHERE LOWER(COALESCE(r.payment_status, '')) != 'refunded'
        """
        params: List[Any] = []
        if filter_single:
            sql += " AND r.event_id = ?"
            params.append(clean_eid)
        if audience == "event_attended":
            sql += " AND COALESCE(r.attended, 0) = 1"
        sql += " GROUP BY UPPER(u.usn) ORDER BY MAX(u.name) ASC"
        cursor.execute(sql, params)
        rows = [dict(r) for r in cursor.fetchall()]
    elif audience == "individual_users":
        clean_targets = [str(u).strip().upper() for u in (target_user_ids or []) if str(u).strip()]
        if clean_targets:
            placeholders = ",".join("?" for _ in clean_targets)
            if filter_single:
                cursor.execute(
                    f"""
                    SELECT DISTINCT u.usn, u.name, u.email, u.role, u.department,
                           COALESCE(u.email_opt_in, 1) AS email_opt_in,
                           COALESCE(u.in_app_opt_in, 1) AS in_app_opt_in,
                           e.title AS event_titles
                    FROM registrations r
                    JOIN users u ON UPPER(r.usn) = UPPER(u.usn)
                    JOIN events e ON r.event_id = e.event_id
                    WHERE r.event_id = ?
                      AND LOWER(COALESCE(r.payment_status, '')) != 'refunded'
                      AND (UPPER(u.usn) IN ({placeholders}) OR LOWER(u.email) IN ({placeholders}))
                    ORDER BY u.name ASC
                    """,
                    [clean_eid] + clean_targets + [t.lower() for t in clean_targets],
                )
            else:
                cursor.execute(
                    f"""
                    SELECT usn, name, email, role, department,
                           COALESCE(email_opt_in, 1) AS email_opt_in,
                           COALESCE(in_app_opt_in, 1) AS in_app_opt_in
                    FROM users
                    WHERE UPPER(usn) IN ({placeholders}) OR LOWER(email) IN ({placeholders})
                    ORDER BY name ASC
                    """,
                    clean_targets + [t.lower() for t in clean_targets],
                )
            rows = [dict(r) for r in cursor.fetchall()]

    # Apply optional department filter
    filtered: List[Dict[str, Any]] = []
    seen_usns: Set[str] = set()
    for r in rows:
        u_key = str(r.get("usn") or "").strip().upper()
        if not u_key or u_key in seen_usns:
            continue
        if norm_dept != "All" and normalize_department_name(r.get("department")) != norm_dept:
            continue
        seen_usns.add(u_key)
        filtered.append(r)

    event_label = "All Events"
    if filter_single:
        cursor.execute("SELECT title FROM events WHERE event_id = ?", (clean_eid,))
        er = cursor.fetchone()
        if er:
            event_label = er["title"]
    return filtered, event_label


def _execute_broadcast_delivery(
    cursor,
    conn,
    msg_row: Dict[str, Any],
    recipients: List[Dict[str, Any]],
    event_label: str,
) -> Dict[str, Any]:
    """Deliver a persisted broadcast message across selected channels (`in_app`, `email`, or `both`)."""
    message_id = msg_row["message_id"]
    title = msg_row["title"]
    content = msg_row["content"]
    sender_id = msg_row["sender_id"]
    sender_name = msg_row["sender_name"] or sender_id
    sender_role = msg_row["sender_role"]
    event_id = msg_row.get("event_id") or ""
    channel = msg_row.get("delivery_channel") or "both"

    send_in_app = channel in ("both", "in_app")
    send_email = channel in ("both", "email")

    in_app_count = 0
    email_sent_count = 0
    email_retrying_count = 0
    email_failed_count = 0
    recipient_emails: List[str] = []

    cfg = get_email_config()
    safe_title = _sanitize_header_text(title)

    for rec in recipients:
        target_usn = rec["usn"]
        target_name = (rec.get("name") or target_usn).strip()
        target_email = (rec.get("email") or "").strip()
        in_app_allowed = int(rec.get("in_app_opt_in") or 1) == 1
        email_allowed = int(rec.get("email_opt_in") or 1) == 1

        if send_in_app and in_app_allowed:
            send_notification(
                cursor,
                None,
                target_usn,
                title=title,
                message=content,
                notif_type="broadcast",
                message_id=message_id,
                sender_id=sender_id,
                sender_name=sender_name,
                sender_role=sender_role,
                event_id=event_id,
            )
            in_app_count += 1

        if send_email and email_allowed and target_email:
            ev_context = rec.get("event_titles") or event_label or "KLS VDIT Campus Events"
            email_subject = f"{safe_title} | KLS VDIT Campus Events"
            email_text = (
                f"Dear {target_name},\n\n"
                f"Announcement regarding {ev_context}:\n\n"
                f"{title}\n"
                f"{content}\n\n"
                f"Sent by: {sender_name} ({sender_role.capitalize()})\n\n"
                "Regards,\n"
                "KLS VDIT Campus Events Team"
            )
            html_inner = f"""
              <p style="margin-top:0;">Dear <strong>{html.escape(target_name)}</strong>,</p>
              <p style="color:#5D626E;font-size:13px;">Announcement for <strong>{html.escape(str(ev_context))}</strong></p>
              <div style="background-color:#FAF8F3;border:1px solid #DCD5C7;border-radius:8px;padding:16px;margin:14px 0;">
                <div style="font-size:16px;font-weight:700;color:#16181D;margin-bottom:8px;">{html.escape(title)}</div>
                <div style="white-space:pre-line;color:#2E323B;">{html.escape(content)}</div>
              </div>
              <p style="font-size:12px;color:#5D626E;margin-bottom:0;">
                Sent by: <strong>{html.escape(sender_name)}</strong> ({html.escape(sender_role.capitalize())})
              </p>
            """
            full_html = _wrap_html_email_layout(
                heading=title,
                badge_text="CAMPUS ANNOUNCEMENT",
                body_html=html_inner,
                contact_info=cfg["contact_info"],
            )
            res = dispatch_app_email(
                cursor=cursor,
                recipient_email=target_email,
                subject=email_subject,
                body=email_text,
                email_type="broadcast",
                usn=target_usn,
                event_id=event_id,
                html_body=full_html,
                dedup_key=f"bc:{message_id}:{target_usn}",
                allow_retry=True,
            )
            if res["status"] == "sent":
                email_sent_count += 1
                recipient_emails.append(target_email)
            elif res["status"] == "retrying":
                email_retrying_count += 1
                recipient_emails.append(target_email)
            elif res["status"] == "failed":
                email_failed_count += 1

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if send_email and recipients and email_failed_count > 0 and (email_sent_count + email_retrying_count + in_app_count) == 0:
        final_status = "failed"
    elif send_email and email_failed_count > 0 and (email_sent_count + in_app_count) > 0:
        final_status = "partial"
    else:
        final_status = "sent"

    cursor.execute(
        """
        UPDATE broadcast_messages
        SET status = ?,
            sent_at = ?,
            recipients_count = ?,
            in_app_count = ?,
            email_sent_count = ?,
            email_failed_count = ?
        WHERE message_id = ?
        """,
        (
            final_status,
            now_str,
            len(recipients),
            in_app_count,
            email_sent_count,
            email_failed_count,
            message_id,
        ),
    )
    if conn is not None:
        conn.commit()
    _fb_sync_query(
        cursor,
        "broadcast_messages",
        "message_id",
        "SELECT * FROM broadcast_messages WHERE message_id = ?",
        (message_id,),
    )

    return {
        "message_id": message_id,
        "status": final_status,
        "recipients_count": len(recipients),
        "in_app_count": in_app_count,
        "emailed_count": email_sent_count + email_retrying_count,
        "email_sent_count": email_sent_count,
        "email_failed_count": email_failed_count,
        "recipient_emails": recipient_emails,
        "delivery_mode": cfg["provider"],
        "event_id": event_id or "All",
        "sent_at": now_str,
    }


def create_and_dispatch_broadcast(
    cursor,
    conn,
    sender: Dict[str, Any],
    title: str,
    content: str,
    target_audience: str = "event_registered",
    event_id: Optional[str] = None,
    department: str = "All",
    target_user_ids: Optional[List[str]] = None,
    delivery_channel: str = "both",
    scheduled_at: Optional[str] = None,
) -> Dict[str, Any]:
    """Create, authorize, deduplicate, schedule or immediately send a real-time broadcast."""
    clean_title = (title or "").strip()[:180]
    clean_content = (content or "").strip()[:4000]
    if not clean_title or not clean_content:
        raise ValueError("Broadcast title and message content are required.")

    audience = (target_audience or "event_registered").strip().lower()
    channel = (delivery_channel or "both").strip().lower()
    if channel not in ALLOWED_CHANNELS:
        raise ValueError("Delivery channel must be 'both', 'in_app', or 'email'.")

    _check_broadcast_authorization(cursor, sender, audience, event_id, target_user_ids)

    clean_eid = (event_id or "").strip()
    if clean_eid.lower() == "all":
        clean_eid = ""

    # Prevent accidental duplicate submission within 60 seconds
    cutoff_str = (datetime.now() - timedelta(seconds=60)).strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute(
        """
        SELECT message_id FROM broadcast_messages
        WHERE UPPER(sender_id) = UPPER(?)
          AND target_audience = ?
          AND COALESCE(event_id, '') = ?
          AND title = ?
          AND content = ?
          AND status IN ('sent', 'scheduled', 'partial')
          AND created_at >= ?
        LIMIT 1
        """,
        (sender.get("usn") or "", audience, clean_eid, clean_title, clean_content, cutoff_str),
    )
    if cursor.fetchone():
        raise ValueError("Duplicate broadcast suppressed: this identical announcement was just submitted within the last minute.")

    now_dt = datetime.now()
    now_str = now_dt.strftime("%Y-%m-%d %H:%M:%S")
    sched_clean = (scheduled_at or "").strip()
    is_scheduled = False
    if sched_clean:
        norm_sched = sched_clean.replace("T", " ")[:19]
        if len(norm_sched) == 16:
            norm_sched += ":00"
        try:
            sched_dt = datetime.strptime(norm_sched, "%Y-%m-%d %H:%M:%S")
            if sched_dt > now_dt + timedelta(seconds=15):
                is_scheduled = True
                sched_clean = norm_sched
            else:
                sched_clean = ""
        except ValueError as ve:
            raise ValueError("Invalid schedule date/time format. Use ISO format YYYY-MM-DDTHH:MM.") from ve

    message_id = f"MSG-{uuid.uuid4().hex[:10].upper()}"
    sender_id = str(sender.get("usn") or "ADMIN").strip()
    sender_name = str(sender.get("name") or sender_id).strip()
    sender_role = str(sender.get("role") or "admin").strip().lower()
    clean_targets_json = json.dumps([str(u).strip() for u in (target_user_ids or []) if str(u).strip()])

    cursor.execute(
        """
        INSERT INTO broadcast_messages (
            message_id, title, content, sender_id, sender_name, sender_role,
            target_audience, event_id, target_department, target_user_ids_json,
            delivery_channel, scheduled_at, created_at, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            message_id,
            clean_title,
            clean_content,
            sender_id,
            sender_name,
            sender_role,
            audience,
            clean_eid,
            department or "All",
            clean_targets_json,
            channel,
            sched_clean,
            now_str,
            "scheduled" if is_scheduled else "sending",
        ),
    )
    if conn is not None:
        conn.commit()
    _fb_sync_query(cursor, "broadcast_messages", "message_id", "SELECT * FROM broadcast_messages WHERE message_id = ?", (message_id,))

    msg_row = {
        "message_id": message_id,
        "title": clean_title,
        "content": clean_content,
        "sender_id": sender_id,
        "sender_name": sender_name,
        "sender_role": sender_role,
        "target_audience": audience,
        "event_id": clean_eid,
        "target_department": department or "All",
        "target_user_ids_json": clean_targets_json,
        "delivery_channel": channel,
        "scheduled_at": sched_clean,
        "created_at": now_str,
    }

    if is_scheduled:
        return {
            "success": True,
            "message_id": message_id,
            "status": "scheduled",
            "scheduled_at": sched_clean,
            "recipients_count": 0,
            "in_app_count": 0,
            "emailed_count": 0,
            "recipient_emails": [],
            "delivery_mode": get_email_config()["provider"],
            "event_id": clean_eid or "All",
            "message": f"Broadcast scheduled for {sched_clean}.",
        }

    recipients, event_label = _resolve_broadcast_recipients(
        cursor, audience, clean_eid, department, target_user_ids
    )
    result = _execute_broadcast_delivery(cursor, conn, msg_row, recipients, event_label)
    result["success"] = True
    return result


def dispatch_due_scheduled_broadcasts() -> int:
    """Execute any scheduled broadcasts whose scheduled_at <= current local time."""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_connection()
    cursor = conn.cursor()
    dispatched = 0
    try:
        cursor.execute(
            "SELECT * FROM broadcast_messages WHERE status = 'scheduled' AND scheduled_at != '' AND scheduled_at <= ?",
            (now_str,),
        )
        due_rows = [dict(r) for r in cursor.fetchall()]
        for row in due_rows:
            try:
                target_ids = json.loads(row.get("target_user_ids_json") or "[]")
            except Exception:
                target_ids = []
            recipients, event_label = _resolve_broadcast_recipients(
                cursor,
                row["target_audience"],
                row.get("event_id"),
                row.get("target_department"),
                target_ids,
            )
            _execute_broadcast_delivery(cursor, conn, row, recipients, event_label)
            dispatched += 1
    except Exception as exc:
        logger.warning("Scheduled broadcast dispatch check error: %s", exc)
    finally:
        conn.close()
    return dispatched


def broadcast_to_registered_attendees(
    cursor,
    conn,
    title: str,
    message: str,
    department: str = "All",
    event_id: Optional[str] = None,
    sender: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Backwards-compatible wrapper used by existing callers delegating to unified broadcast engine."""
    eff_sender = sender or {"usn": "FACULTY01", "name": "Campus Events Admin", "role": "admin"}
    return create_and_dispatch_broadcast(
        cursor=cursor,
        conn=conn,
        sender=eff_sender,
        title=title,
        content=message,
        target_audience="event_registered" if (event_id and str(event_id).lower() != "all") else "all_students",
        event_id=event_id,
        department=department,
        delivery_channel="both",
    )


def get_broadcast_history(cursor, user: Dict[str, Any], include_archived: bool = False) -> List[Dict[str, Any]]:
    """Return broadcast message history scoped cleanly by role (Admin = all, Faculty = own/managed)."""
    role = str((user or {}).get("role") or "student").strip().lower()
    usn = str((user or {}).get("usn") or "").strip()
    if role not in ("admin", "faculty", "staff"):
        raise PermissionError("Unauthorized: Restricted to Admin and Faculty.")

    clauses = ["status != 'deleted'"]
    if not include_archived:
        clauses.append("status != 'archived'")
    params: List[Any] = []
    if role != "admin":
        clauses.append("UPPER(sender_id) = UPPER(?)")
        params.append(usn)

    sql = f"SELECT * FROM broadcast_messages WHERE {' AND '.join(clauses)} ORDER BY created_at DESC LIMIT 100"
    cursor.execute(sql, params)
    out = []
    for r in cursor.fetchall():
        d = dict(r)
        try:
            d["target_user_ids"] = json.loads(d.pop("target_user_ids_json", "[]") or "[]")
        except Exception:
            d["target_user_ids"] = []
        out.append(d)
    return out


def update_broadcast_status(cursor, conn, user: Dict[str, Any], message_id: str, action: str) -> Dict[str, Any]:
    """Archive or delete a broadcast announcement with strict role + ownership validation."""
    role = str((user or {}).get("role") or "student").strip().lower()
    usn = str((user or {}).get("usn") or "").strip()
    if role not in ("admin", "faculty", "staff"):
        raise PermissionError("Unauthorized.")

    cursor.execute("SELECT * FROM broadcast_messages WHERE message_id = ?", (message_id,))
    row = cursor.fetchone()
    if not row:
        raise ValueError("Broadcast message not found.")
    msg = dict(row)
    if role != "admin" and str(msg["sender_id"]).upper() != usn.upper():
        raise PermissionError("Unauthorized: You can only manage your own broadcast announcements.")

    act = (action or "").strip().lower()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if act == "archive":
        cursor.execute(
            "UPDATE broadcast_messages SET status = 'archived', archived_at = ? WHERE message_id = ?",
            (now_str, message_id),
        )
        conn.commit()
        _fb_sync_query(cursor, "broadcast_messages", "message_id", "SELECT * FROM broadcast_messages WHERE message_id = ?", (message_id,))
        return {"success": True, "message_id": message_id, "status": "archived"}
    elif act == "delete":
        cursor.execute("DELETE FROM broadcast_messages WHERE message_id = ?", (message_id,))
        conn.commit()
        _fb_delete_document("broadcast_messages", message_id)
        return {"success": True, "message_id": message_id, "status": "deleted"}
    raise ValueError("Unsupported action. Use 'archive' or 'delete'.")


def notify_registered_users_on_event_change(
    cursor,
    conn,
    sender: Dict[str, Any],
    old_event: Dict[str, Any],
    new_event: Dict[str, Any],
    cancelled: bool = False,
) -> Optional[Dict[str, Any]]:
    """
    Automatically notify all registered attendees (in-app + email) when an event's
    date, time, venue, instructions/description, or cancellation status changes.
    """
    changes: List[str] = []
    if cancelled:
        changes.append("This event has been CANCELLED by campus administration.")
    else:
        old_date = str(old_event.get("start_date") or old_event.get("date") or "").strip()
        new_date = str(new_event.get("start_date") or new_event.get("date") or "").strip()
        if old_date != new_date:
            changes.append(f"Date updated: {old_date} -> {new_date}")

        old_time = str(old_event.get("time") or "").strip()
        new_time = str(new_event.get("time") or "").strip()
        if old_time != new_time:
            changes.append(f"Time updated: {old_time} -> {new_time}")

        old_venue = str(old_event.get("venue") or "").strip()
        new_venue = str(new_event.get("venue") or "").strip()
        if old_venue != new_venue:
            changes.append(f"Venue updated: {old_venue} -> {new_venue}")

        old_desc = str(old_event.get("description") or "").strip()
        new_desc = str(new_event.get("description") or "").strip()
        if old_desc != new_desc and new_desc:
            changes.append(f"Updated event instructions: {new_desc}")

    if not changes:
        return None

    event_id = new_event.get("event_id") or old_event.get("event_id")
    event_title = new_event.get("title") or old_event.get("title") or "Campus Event"
    title = (
        f"Event Cancelled: {event_title}"
        if cancelled
        else f"Event Update: {event_title}"
    )
    content = "\n".join(changes)

    recipients, event_label = _resolve_broadcast_recipients(
        cursor, "event_registered", event_id, "All", None
    )
    if not recipients:
        return None

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    message_id = f"MSG-{uuid.uuid4().hex[:10].upper()}"
    sender_id = str((sender or {}).get("usn") or "ADMIN").strip()
    sender_name = str((sender or {}).get("name") or sender_id).strip()
    sender_role = str((sender or {}).get("role") or "admin").strip().lower()

    cursor.execute(
        """
        INSERT INTO broadcast_messages (
            message_id, title, content, sender_id, sender_name, sender_role,
            target_audience, event_id, target_department, target_user_ids_json,
            delivery_channel, scheduled_at, created_at, status
        ) VALUES (?, ?, ?, ?, ?, ?, 'event_registered', ?, 'All', '[]', 'both', '', ?, 'sending')
        """,
        (message_id, title, content, sender_id, sender_name, sender_role, event_id, now_str),
    )
    msg_row = {
        "message_id": message_id,
        "title": title,
        "content": content,
        "sender_id": sender_id,
        "sender_name": sender_name,
        "sender_role": sender_role,
        "target_audience": "event_registered",
        "event_id": event_id,
        "delivery_channel": "both",
    }
    return _execute_broadcast_delivery(cursor, conn, msg_row, recipients, event_label)


def get_student_notifications(cursor, usn: str, unread_only: bool = False, limit: int = 50):
    """Fetches recent notifications (scoped strictly to owner `usn`)."""
    clauses = ["UPPER(usn) = UPPER(?)"]
    params: List[Any] = [usn]
    if unread_only:
        clauses.append("COALESCE(is_read, 0) = 0")
    params.append(max(1, min(200, int(limit or 50))))
    cursor.execute(
        f"""
        SELECT * FROM notifications
        WHERE {' AND '.join(clauses)}
        ORDER BY created_at DESC, id DESC
        LIMIT ?
        """,
        params,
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

    sql = "SELECT log_id, recipient_email, usn, event_id, email_type, subject, body, delivery_mode, status, error_detail, created_at, dedup_key, provider, provider_message_id, retry_count, next_retry_at FROM email_logs"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY created_at DESC, rowid DESC LIMIT ?"
    params.append(max(1, min(200, int(limit or 50))))

    cursor.execute(sql, params)
    return [dict(row) for row in cursor.fetchall()]


def mark_as_read(cursor, conn, notif_id: int, usn: Optional[str] = None) -> int:
    """Marks a notification as read with timestamp, scoped to owner USN."""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if usn:
        cursor.execute(
            "UPDATE notifications SET is_read = 1, read_at = COALESCE(NULLIF(read_at, ''), ?) WHERE id = ? AND UPPER(usn) = UPPER(?)",
            (now_str, notif_id, usn),
        )
    else:
        cursor.execute(
            "UPDATE notifications SET is_read = 1, read_at = COALESCE(NULLIF(read_at, ''), ?) WHERE id = ?",
            (now_str, notif_id),
        )
    conn.commit()
    _fb_sync_query(cursor, "notifications", "id", "SELECT * FROM notifications WHERE id = ?", (notif_id,))
    return cursor.rowcount


def mark_all_as_read(cursor, conn, usn: str) -> int:
    """Marks all unread notifications for `usn` as read and syncs to Firestore."""
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute(
        "UPDATE notifications SET is_read = 1, read_at = COALESCE(NULLIF(read_at, ''), ?) WHERE UPPER(usn) = UPPER(?) AND COALESCE(is_read, 0) = 0",
        (now_str, usn),
    )
    updated = cursor.rowcount
    conn.commit()
    if updated > 0:
        _fb_sync_query(cursor, "notifications", "id", "SELECT * FROM notifications WHERE UPPER(usn) = UPPER(?)", (usn,))
    return updated
