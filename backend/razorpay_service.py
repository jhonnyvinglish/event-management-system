"""
Razorpay Payment Gateway Integration Service
KLS VDIT Campus Events Management System

Implements real Razorpay Standard Checkout integration using the official Razorpay Python SDK:
1. Separate Test Mode & Live Mode credential resolution (Live disabled by default).
2. Authoritative server-side amount calculation using pricing_engine (Decimal -> integer paise).
3. Razorpay Orders API creation with strict capacity, ticket-limit, and ID-proof validation.
4. Cryptographic HMAC-SHA256 payment signature verification + server-to-server Razorpay payment status confirmation.
5. Atomic idempotent ticket & QR pass generation inside REGISTRATION_LOCK (never issues duplicate passes).
6. Server-to-server payment status polling (recovers payments even if the user closes Checkout early).
7. Secure Razorpay Webhook verification over raw request bytes with replay & out-of-order protection.
8. Admin payment transaction analytics, filtering, reconciliation, and official Razorpay API refunds.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import uuid
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional, Tuple

import razorpay
import requests
from razorpay.errors import (
    BadRequestError,
    GatewayError,
    ServerError,
    SignatureVerificationError,
)

from .database import (
    REGISTRATION_LOCK,
    get_connection,
    next_sequential_id,
    resolve_user_college,
    sync_registration_to_joined_by,
    validate_group_id_documents,
    validate_user_ticket_quantity,
)
from .firebase_service import sync_sqlite_query_to_firestore as _fb_sync_query
from .notification_service import send_notification, send_registration_confirmation_email
from .pricing_engine import calculate_current_price
from .qr_service import generate_qr_data_uri, generate_ticket_token

logger = logging.getLogger("razorpay_service")
if not logger.handlers:
    logging.basicConfig(level=logging.INFO)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_FILE_PATH = os.path.join(BASE_DIR, ".env")
_ENV_MTIME: Optional[float] = None
_LAST_DOTENV_VALUES: Dict[str, str] = {}
PAYMENT_TIMEOUT_MINUTES = 5
RAZORPAY_HTTP_TIMEOUT_SECONDS = 15

# Canonical payment state ordering to reject stale out-of-order regressions
PAYMENT_STATE_RANK = {
    "Pending": 1,
    "Authorized": 2,
    "Failed": 2,
    "Captured": 3,
    "Refunded": 4,
}


class PaymentConfigurationError(Exception):
    """Raised when Razorpay gateway credentials or mode configuration are invalid or missing."""


class PaymentGatewayNetworkError(Exception):
    """Raised when Razorpay API times out or cannot be reached over the network."""


class PaymentVerificationError(Exception):
    """Raised when payment signature, ownership, amount, or currency verification fails."""


class PaymentConflictError(Exception):
    """Raised when payment was captured but ticket fulfillment encountered a conflict (e.g. sold out)."""


class PaymentTimeoutError(Exception):
    """Raised when an unpaid order expires past its allowed checkout window."""


def _refresh_env_if_changed() -> None:
    """Reload .env entries whenever mtime changes, without clobbering external process overrides."""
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


def get_razorpay_config(mode_override: Optional[str] = None) -> Dict[str, Any]:
    """
    Resolve active Razorpay gateway credentials and safety flags.
    - Defaults strictly to 'test' mode.
    - Live mode stays disabled unless RAZORPAY_MODE=live AND RAZORPAY_ALLOW_LIVE=true.
    - Rejects mismatched key prefixes (e.g., rzp_live_ in test mode or rzp_test_ in live mode).
    """
    _refresh_env_if_changed()
    raw_mode = (mode_override or os.environ.get("RAZORPAY_MODE") or "test").strip().lower()
    if raw_mode not in ("test", "live"):
        raise PaymentConfigurationError(f"Unsupported RAZORPAY_MODE '{raw_mode}'. Expected 'test' or 'live'.")

    allow_live = (os.environ.get("RAZORPAY_ALLOW_LIVE") or "false").strip().lower() == "true"
    currency = (os.environ.get("RAZORPAY_CURRENCY") or "INR").strip().upper() or "INR"

    if raw_mode == "live":
        if not allow_live:
            raise PaymentConfigurationError(
                "Razorpay Live Mode is disabled by default. Complete merchant activation and webhook setup, "
                "then explicitly set RAZORPAY_ALLOW_LIVE=true."
            )
        key_id = (os.environ.get("RAZORPAY_LIVE_KEY_ID") or os.environ.get("RAZORPAY_KEY_ID") or "").strip()
        key_secret = (os.environ.get("RAZORPAY_LIVE_KEY_SECRET") or os.environ.get("RAZORPAY_KEY_SECRET") or "").strip()
        webhook_secret = (
            os.environ.get("RAZORPAY_LIVE_WEBHOOK_SECRET") or os.environ.get("RAZORPAY_WEBHOOK_SECRET") or ""
        ).strip()
        if not key_id or not key_secret:
            raise PaymentConfigurationError(
                "Razorpay Live credentials missing. Configure RAZORPAY_LIVE_KEY_ID and RAZORPAY_LIVE_KEY_SECRET."
            )
        if not key_id.startswith("rzp_live_"):
            raise PaymentConfigurationError(
                "Invalid Live Key ID: RAZORPAY_LIVE_KEY_ID must start with 'rzp_live_'."
            )
    else:
        key_id = (os.environ.get("RAZORPAY_TEST_KEY_ID") or os.environ.get("RAZORPAY_KEY_ID") or "").strip()
        key_secret = (os.environ.get("RAZORPAY_TEST_KEY_SECRET") or os.environ.get("RAZORPAY_KEY_SECRET") or "").strip()
        webhook_secret = (
            os.environ.get("RAZORPAY_TEST_WEBHOOK_SECRET") or os.environ.get("RAZORPAY_WEBHOOK_SECRET") or ""
        ).strip()
        if not key_id or not key_secret:
            raise PaymentConfigurationError(
                "Razorpay Test credentials not configured. Set RAZORPAY_TEST_KEY_ID and RAZORPAY_TEST_KEY_SECRET in .env."
            )
        if key_id.startswith("rzp_live_"):
            raise PaymentConfigurationError(
                "Safety check blocked: A live key (rzp_live_*) cannot be used while RAZORPAY_MODE=test."
            )
        if not key_id.startswith("rzp_test_"):
            raise PaymentConfigurationError(
                "Invalid Test Key ID: RAZORPAY_TEST_KEY_ID must start with 'rzp_test_'."
            )

    return {
        "mode": raw_mode,
        "allow_live": allow_live,
        "key_id": key_id,
        "key_secret": key_secret,
        "webhook_secret": webhook_secret,
        "currency": currency,
    }


def get_public_razorpay_config() -> Dict[str, Any]:
    """Return safe, non-secret gateway status for the frontend Checkout initializer."""
    _refresh_env_if_changed()
    raw_mode = (os.environ.get("RAZORPAY_MODE") or "test").strip().lower()
    allow_live = (os.environ.get("RAZORPAY_ALLOW_LIVE") or "false").strip().lower() == "true"
    currency = (os.environ.get("RAZORPAY_CURRENCY") or "INR").strip().upper() or "INR"
    try:
        cfg = get_razorpay_config()
        return {
            "configured": True,
            "mode": cfg["mode"],
            "live_enabled": bool(cfg["mode"] == "live" and cfg["allow_live"]),
            "key_id": cfg["key_id"],
            "currency": cfg["currency"],
            "webhook_configured": bool(cfg["webhook_secret"]),
            "message": f"Razorpay Standard Checkout ready ({cfg['mode'].upper()} mode).",
        }
    except PaymentConfigurationError as pce:
        return {
            "configured": False,
            "mode": raw_mode if raw_mode in ("test", "live") else "test",
            "live_enabled": allow_live,
            "key_id": None,
            "currency": currency,
            "webhook_configured": False,
            "message": str(pce),
        }


def _build_client(cfg: Optional[Dict[str, Any]] = None) -> Tuple[razorpay.Client, Dict[str, Any]]:
    resolved = cfg or get_razorpay_config()
    client = razorpay.Client(auth=(resolved["key_id"], resolved["key_secret"]))
    try:
        client.set_app_details({"title": "KLS VDIT Campus Events", "version": "2.0.0"})
    except Exception:
        pass
    return client, resolved


def _rupees_to_paise(amount: Any) -> int:
    dec = Decimal(str(amount or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return int(dec * 100)


def _paise_to_rupees(paise: Any) -> float:
    return float((Decimal(int(paise or 0)) / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _sanitize_order_for_client(order_row: Dict[str, Any]) -> Dict[str, Any]:
    """Strip internal secret signature hashes before returning order metadata to browsers."""
    clean = dict(order_row)
    clean.pop("razorpay_signature", None)
    clean.pop("member_doc_ids_json", None)
    clean.pop("notes_json", None)
    try:
        clean["ticket_ids"] = json.loads(clean.pop("ticket_ids_json", "[]") or "[]")
    except Exception:
        clean["ticket_ids"] = []
    return clean


def _parse_json_list(raw_val: Optional[str]) -> List[str]:
    if not raw_val:
        return []
    try:
        parsed = json.loads(raw_val)
        return list(parsed) if isinstance(parsed, list) else []
    except Exception:
        return []


def _extract_method_label(rzp_payment: Dict[str, Any]) -> str:
    """Return a clean payment method label without ever storing sensitive PAN, CVV, or PIN data."""
    method = (rzp_payment.get("method") or "").strip().lower()
    if method == "upi":
        return "upi"
    if method == "card":
        return "card"
    if method in ("netbanking", "wallet", "emi", "paylater"):
        return method
    return method or "razorpay"


def _sync_order_and_payment_to_firestore(cursor, internal_order_id: str, event_id: Optional[str] = None) -> None:
    _fb_sync_query(
        cursor,
        "payment_orders",
        "internal_order_id",
        "SELECT * FROM payment_orders WHERE internal_order_id = ?",
        (internal_order_id,),
    )
    _fb_sync_query(
        cursor,
        "payments",
        "payment_id",
        "SELECT * FROM payments WHERE payment_id = ?",
        (f"PAY-{internal_order_id[-10:]}",),
    )
    if event_id:
        _fb_sync_query(cursor, "events", "event_id", "SELECT * FROM events WHERE event_id = ?", (event_id,))


def _fulfill_paid_order_locked(
    cursor,
    conn,
    order: Dict[str, Any],
    razorpay_payment_id: str,
    payment_method: str,
    razorpay_signature: str = "",
) -> Dict[str, Any]:
    """
    Atomically confirm registration, issue unique ticket IDs & attendance QR codes,
    increment event registered_count, update analytics payment row, and send confirmation email.
    MUST be called while holding REGISTRATION_LOCK. Completely idempotent.
    """
    internal_order_id = order["internal_order_id"]
    event_id = order["event_id"]
    usn = order["usn"]
    qty = max(1, int(order.get("quantity") or 1))
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    total_amount = float(Decimal(str(order["payment_amount"])).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

    # Idempotency check 1: check order flag or existing registrations bound to this order_id
    cursor.execute(
        "SELECT * FROM registrations WHERE order_id = ? ORDER BY reg_id ASC",
        (internal_order_id,),
    )
    existing_regs = [dict(r) for r in cursor.fetchall()]
    if int(order.get("fulfilled") or 0) == 1 or len(existing_regs) >= qty:
        cursor.execute("SELECT title FROM events WHERE event_id = ?", (event_id,))
        evt_r = cursor.fetchone()
        evt_title = evt_r["title"] if evt_r else "Campus Event"
        hydrated = []
        for er in existing_regs:
            hydrated.append({
                "reg_id": er["reg_id"],
                "event_id": er["event_id"],
                "event_title": evt_title,
                "qr_token": er["qr_token"],
                "qr_data_uri": generate_qr_data_uri(er["qr_token"]),
                "id_doc_id": er.get("id_doc_id"),
                "id_doc_type": er.get("id_doc_type"),
            })
        if int(order.get("fulfilled") or 0) != 1:
            t_ids = [r["reg_id"] for r in hydrated]
            cursor.execute(
                """
                UPDATE payment_orders
                SET payment_status = 'Captured',
                    razorpay_payment_id = COALESCE(NULLIF(razorpay_payment_id, ''), ?),
                    payment_method = COALESCE(NULLIF(payment_method, ''), ?),
                    fulfilled = 1,
                    primary_ticket_id = ?,
                    ticket_ids_json = ?,
                    completed_at = COALESCE(NULLIF(completed_at, ''), ?),
                    updated_at = ?
                WHERE internal_order_id = ?
                """,
                (
                    razorpay_payment_id,
                    payment_method,
                    t_ids[0] if t_ids else "",
                    json.dumps(t_ids),
                    now_str,
                    now_str,
                    internal_order_id,
                ),
            )
            conn.commit()
            _sync_order_and_payment_to_firestore(cursor, internal_order_id, event_id)

        primary = hydrated[0] if hydrated else {}
        return {
            "success": True,
            "already_fulfilled": True,
            "payment_status": "Captured",
            "message": "Payment already verified and passes provisioned.",
            "internal_order_id": internal_order_id,
            "razorpay_order_id": order.get("razorpay_order_id") or "",
            "razorpay_payment_id": razorpay_payment_id or order.get("razorpay_payment_id") or "",
            "payment_method": payment_method or order.get("payment_method") or "razorpay",
            "amount_paid": total_amount,
            "currency": order.get("currency") or "INR",
            "event_id": event_id,
            "event_title": evt_title,
            "ticket_type": order.get("ticket_type") or "Standard",
            "quantity": qty,
            "reg_id": primary.get("reg_id"),
            "qr_token": primary.get("qr_token"),
            "qr_data_uri": primary.get("qr_data_uri"),
            "registrations": hydrated,
            "completed_at": order.get("completed_at") or now_str,
        }

    # Check event existence and capacity/quota right before ticket issuance
    cursor.execute("SELECT * FROM events WHERE event_id = ?", (event_id,))
    evt_row = cursor.fetchone()
    if not evt_row:
        cursor.execute(
            """
            UPDATE payment_orders
            SET payment_status = 'Captured',
                razorpay_payment_id = ?,
                razorpay_signature = COALESCE(NULLIF(?, ''), razorpay_signature),
                payment_method = ?,
                failure_reason = ?,
                completed_at = COALESCE(NULLIF(completed_at, ''), ?),
                updated_at = ?
            WHERE internal_order_id = ?
            """,
            (
                razorpay_payment_id,
                razorpay_signature,
                payment_method,
                "Payment captured, but target event was removed before ticket generation.",
                now_str,
                now_str,
                internal_order_id,
            ),
        )
        conn.commit()
        _sync_order_and_payment_to_firestore(cursor, internal_order_id)
        raise PaymentConflictError(
            "Payment was captured, but the event no longer exists. Contact an administrator for a refund."
        )

    evt_info = dict(evt_row)
    event_title = evt_info.get("title") or "Campus Event"
    try:
        validate_user_ticket_quantity(cursor, evt_info, usn, qty)
    except ValueError as ve:
        # Handle "Payment completed but ticket not generated" cleanly without losing captured status
        conflict_msg = f"Payment captured (ID: {razorpay_payment_id}), but ticket could not be generated: {ve}"
        cursor.execute(
            """
            UPDATE payment_orders
            SET payment_status = 'Captured',
                razorpay_payment_id = ?,
                razorpay_signature = COALESCE(NULLIF(?, ''), razorpay_signature),
                payment_method = ?,
                failure_reason = ?,
                completed_at = COALESCE(NULLIF(completed_at, ''), ?),
                updated_at = ?
            WHERE internal_order_id = ?
            """,
            (
                razorpay_payment_id,
                razorpay_signature,
                payment_method,
                conflict_msg,
                now_str,
                now_str,
                internal_order_id,
            ),
        )
        send_notification(
            cursor,
            conn,
            usn,
            title=f"Payment Captured — Ticket Action Needed: {event_title}",
            message=f"{conflict_msg} Please contact Admin with Order ID {internal_order_id} for ticket reconciliation or refund.",
            notif_type="warning",
        )
        conn.commit()
        _sync_order_and_payment_to_firestore(cursor, internal_order_id, event_id)
        raise PaymentConflictError(conflict_msg)

    # Record verified payment transaction before issuing tickets atomically
    unit_allocated_amount = float(
        (Decimal(str(total_amount)) / Decimal(qty)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    )
    order_doc_id = order.get("id_doc_id")
    order_doc_type = order.get("id_doc_type")
    order_college = order.get("college") or ""
    raw_member_ids = _parse_json_list(order.get("member_doc_ids_json"))

    doc_meta_map: Dict[str, Dict[str, Any]] = {}
    all_lookup_ids = [did for did in ([order_doc_id] + raw_member_ids) if did]
    if all_lookup_ids:
        placeholders = ",".join("?" for _ in all_lookup_ids)
        cursor.execute(f"SELECT doc_id, doc_type FROM id_documents WHERE doc_id IN ({placeholders})", all_lookup_ids)
        for dr in cursor.fetchall():
            doc_meta_map[dr["doc_id"]] = {"doc_id": dr["doc_id"], "doc_type": dr["doc_type"]}

    issued_registrations: List[Dict[str, Any]] = []
    for idx in range(qty):
        cur_reg_id = next_sequential_id(cursor, "registrations", "reg_id", "REG-", 4)
        cur_qr_token = generate_ticket_token(event_id, usn, cur_reg_id)
        cur_qr_data_uri = generate_qr_data_uri(cur_qr_token)

        if idx == 0:
            ticket_doc_id = order_doc_id
            ticket_doc_type = order_doc_type
        else:
            cand_id = raw_member_ids[idx - 1] if (idx - 1) < len(raw_member_ids) else None
            meta = doc_meta_map.get(cand_id or "", {})
            ticket_doc_id = meta.get("doc_id") or cand_id or order_doc_id
            ticket_doc_type = meta.get("doc_type") or (order_doc_type if ticket_doc_id == order_doc_id else None)

        cursor.execute(
            """
            INSERT INTO registrations (
                reg_id, event_id, usn, registered_at, qr_token, attended,
                payment_status, amount_paid, id_doc_id, id_doc_type, college,
                order_id, razorpay_order_id, razorpay_payment_id, payment_method
            ) VALUES (?, ?, ?, ?, ?, 0, 'Captured', ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                cur_reg_id,
                event_id,
                usn,
                now_str,
                cur_qr_token,
                unit_allocated_amount,
                ticket_doc_id,
                ticket_doc_type,
                order_college,
                internal_order_id,
                order.get("razorpay_order_id") or "",
                razorpay_payment_id,
                payment_method,
            ),
        )
        sync_registration_to_joined_by(cursor, cur_reg_id, event_id, usn, now_str)
        issued_registrations.append({
            "reg_id": cur_reg_id,
            "event_id": event_id,
            "event_title": event_title,
            "qr_token": cur_qr_token,
            "qr_data_uri": cur_qr_data_uri,
            "id_doc_id": ticket_doc_id,
            "id_doc_type": ticket_doc_type,
        })

    ticket_ids = [r["reg_id"] for r in issued_registrations]
    primary_reg = issued_registrations[0]

    cursor.execute("UPDATE events SET registered_count = registered_count + ? WHERE event_id = ?", (qty, event_id))

    cursor.execute(
        """
        UPDATE payment_orders
        SET payment_status = 'Captured',
            razorpay_payment_id = ?,
            razorpay_signature = COALESCE(NULLIF(?, ''), razorpay_signature),
            payment_method = ?,
            primary_ticket_id = ?,
            ticket_ids_json = ?,
            fulfilled = 1,
            failure_reason = '',
            completed_at = ?,
            updated_at = ?
        WHERE internal_order_id = ?
        """,
        (
            razorpay_payment_id,
            razorpay_signature,
            payment_method,
            primary_reg["reg_id"],
            json.dumps(ticket_ids),
            now_str,
            now_str,
            internal_order_id,
        ),
    )

    payment_row_id = f"PAY-{internal_order_id[-10:]}"
    pricing_summary = {
        "event_id": event_id,
        "unit_price": order.get("unit_price") or unit_allocated_amount,
        "quantity": qty,
        "total_amount": total_amount,
        "currency": order.get("currency") or "INR",
        "method": payment_method,
        "gateway_mode": order.get("gateway_mode") or "test",
    }
    cursor.execute(
        """
        INSERT INTO payments (
            payment_id, reg_id, event_id, usn, upi_id, upi_ref_id, base_amount,
            discount_amount, final_amount, pricing_model_applied, pricing_breakdown_json,
            payment_status, payment_gateway, payment_timestamp,
            razorpay_order_id, razorpay_payment_id, payment_method, refund_status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, 0.0, ?, ?, ?, 'Captured', 'Razorpay', ?, ?, ?, ?, 'None')
        ON CONFLICT(payment_id) DO UPDATE SET
            reg_id = excluded.reg_id,
            upi_ref_id = excluded.upi_ref_id,
            final_amount = excluded.final_amount,
            payment_status = 'Captured',
            payment_gateway = 'Razorpay',
            payment_timestamp = excluded.payment_timestamp,
            razorpay_order_id = excluded.razorpay_order_id,
            razorpay_payment_id = excluded.razorpay_payment_id,
            payment_method = excluded.payment_method
        """,
        (
            payment_row_id,
            primary_reg["reg_id"],
            event_id,
            usn,
            payment_method,
            razorpay_payment_id,
            total_amount,
            total_amount,
            order.get("ticket_type") or "Standard",
            json.dumps(pricing_summary),
            now_str,
            order.get("razorpay_order_id") or "",
            razorpay_payment_id,
            payment_method,
        ),
    )

    # Commit verified paid ticket passes durably BEFORE sending external email
    conn.commit()
    _sync_order_and_payment_to_firestore(cursor, internal_order_id, event_id)

    try:
        confirmation_email = send_registration_confirmation_email(
            cursor=cursor,
            usn=usn,
            event_info=evt_info,
            issued_registrations=issued_registrations,
            total_amount=total_amount,
            payment_id=razorpay_payment_id,
            payment_method=payment_method,
            dedup_key=f"confirm_pay:{internal_order_id}",
        )
    except Exception as email_exc:
        confirmation_email = {"status": "failed", "error_detail": str(email_exc)[:200]}

    send_notification(
        cursor,
        conn,
        usn,
        title=f"Payment Confirmed: {event_title}",
        message=(
            f"Razorpay payment of ₹{total_amount:.2f} via {payment_method.upper()} confirmed "
            f"(Payment ID: {razorpay_payment_id}). {qty} pass(es) issued."
        ),
        notif_type="ticket_confirmation",
        sender_id="SYSTEM",
        sender_name="Campus Events",
        sender_role="system",
        event_id=event_id,
    )

    conn.commit()

    return {
        "success": True,
        "already_fulfilled": False,
        "payment_status": "Captured",
        "message": f"Payment of ₹{total_amount:.2f} verified via Razorpay ({payment_method.upper()})!",
        "internal_order_id": internal_order_id,
        "razorpay_order_id": order.get("razorpay_order_id") or "",
        "razorpay_payment_id": razorpay_payment_id,
        "payment_method": payment_method,
        "amount_paid": total_amount,
        "currency": order.get("currency") or "INR",
        "event_id": event_id,
        "event_title": event_title,
        "ticket_type": order.get("ticket_type") or "Standard",
        "quantity": qty,
        "reg_id": primary_reg["reg_id"],
        "qr_token": primary_reg["qr_token"],
        "qr_data_uri": primary_reg["qr_data_uri"],
        "registrations": issued_registrations,
        "completed_at": now_str,
        "confirmation_email": confirmation_email,
    }


def create_razorpay_order(
    event_id: str,
    usn: str,
    quantity: int = 1,
    ticket_type: str = "Standard",
    booking_date: Optional[str] = None,
    id_doc_id: Optional[str] = None,
    member_doc_ids: Optional[List[str]] = None,
    user: Optional[Dict[str, Any]] = None,
    college: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Create a genuine Razorpay Order via the official Orders API after authoritative server-side
    validation of event state, ticket limits, attendee ID proofs, and fixed pricing.
    """
    client, cfg = _build_client()

    with REGISTRATION_LOCK:
        conn = get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT * FROM events WHERE event_id = ?", (event_id,))
            cap_row = cursor.fetchone()
            if not cap_row:
                raise ValueError(f"Event with ID '{event_id}' not found.")

            qty, _, _ = validate_user_ticket_quantity(cursor, dict(cap_row), usn, quantity)

            user_ctx = user
            if user_ctx is None:
                cursor.execute(
                    "SELECT usn, name, role, email, department, college FROM users WHERE UPPER(usn) = UPPER(?)",
                    (usn,),
                )
                u_row = cursor.fetchone()
                user_ctx = dict(u_row) if u_row else {"usn": usn, "role": "student"}

            per_ticket_docs = validate_group_id_documents(cursor, user_ctx, qty, id_doc_id, member_doc_ids)
            verified_doc = per_ticket_docs[0]
            verified_doc_id = verified_doc["doc_id"] if verified_doc else None
            verified_doc_type = verified_doc["doc_type"] if verified_doc else None
            stored_member_doc_ids = [(d["doc_id"] if d else None) for d in per_ticket_docs[1:]]

            resolved_college = resolve_user_college(
                college or user_ctx.get("college"),
                role=user_ctx.get("role"),
                email=user_ctx.get("email"),
                department=user_ctx.get("department"),
            )
            if college and str(college).strip():
                cursor.execute("UPDATE users SET college = ? WHERE UPPER(usn) = UPPER(?)", (resolved_college, usn))

            pricing = calculate_current_price(
                event_id=event_id,
                quantity=qty,
                ticket_type=ticket_type,
                booking_date=booking_date,
                conn=conn,
            )
            total_amount = float(pricing["total_amount"])
            if total_amount <= 0:
                raise ValueError("This is a free event. Register directly without payment checkout.")

            amount_paise = _rupees_to_paise(total_amount)
            currency = cfg["currency"]
            internal_order_id = f"ORD-RZP-{uuid.uuid4().hex[:10].upper()}"
            receipt = f"rcpt_{internal_order_id[-12:]}"
            now_dt = datetime.now()
            now_str = now_dt.strftime("%Y-%m-%d %H:%M:%S")
            expires_at = (now_dt + timedelta(minutes=PAYMENT_TIMEOUT_MINUTES)).strftime("%Y-%m-%d %H:%M:%S")

            notes_payload = {
                "internal_order_id": internal_order_id,
                "event_id": event_id,
                "user_id": usn,
                "ticket_type": pricing["ticket_type"],
                "quantity": str(qty),
                "mode": cfg["mode"],
            }

            try:
                rzp_order = client.order.create(
                    {
                        "amount": amount_paise,
                        "currency": currency,
                        "receipt": receipt,
                        "payment_capture": 1,
                        "notes": notes_payload,
                    },
                    timeout=RAZORPAY_HTTP_TIMEOUT_SECONDS,
                )
            except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as net_exc:
                logger.warning("Razorpay order creation network error for %s: %s", internal_order_id, net_exc)
                raise PaymentGatewayNetworkError(
                    "Unable to reach Razorpay servers (network timeout). Please try again shortly."
                ) from net_exc
            except BadRequestError as br_exc:
                logger.warning("Razorpay rejected order creation for %s: %s", internal_order_id, br_exc)
                raise PaymentConfigurationError(
                    f"Payment gateway rejected order setup: {br_exc}"
                ) from br_exc
            except (GatewayError, ServerError) as gw_exc:
                logger.warning("Razorpay server/gateway error on order create: %s", gw_exc)
                raise PaymentGatewayNetworkError(
                    "Razorpay gateway is temporarily unavailable. Please retry in a moment."
                ) from gw_exc
            except Exception as exc:
                logger.exception("Unexpected Razorpay SDK order creation error")
                raise PaymentGatewayNetworkError("Unexpected error initializing Razorpay order.") from exc

            rzp_order_id = str((rzp_order or {}).get("id") or "").strip()
            if not rzp_order_id or int((rzp_order or {}).get("amount") or -1) != amount_paise:
                raise PaymentGatewayNetworkError("Invalid order response received from Razorpay.")

            cursor.execute(
                """
                INSERT INTO payment_orders (
                    internal_order_id, razorpay_order_id, usn, event_id, ticket_type,
                    quantity, unit_price, amount_paise, payment_amount, currency,
                    payment_status, gateway_mode, receipt, id_doc_id, id_doc_type,
                    college, member_doc_ids_json, fulfilled, notes_json,
                    created_at, expires_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Pending', ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?)
                """,
                (
                    internal_order_id,
                    rzp_order_id,
                    usn,
                    event_id,
                    pricing["ticket_type"],
                    qty,
                    pricing["unit_price"],
                    amount_paise,
                    total_amount,
                    currency,
                    cfg["mode"],
                    receipt,
                    verified_doc_id,
                    verified_doc_type,
                    resolved_college,
                    json.dumps(stored_member_doc_ids),
                    json.dumps(notes_payload),
                    now_str,
                    expires_at,
                    now_str,
                ),
            )

            payment_row_id = f"PAY-{internal_order_id[-10:]}"
            cursor.execute(
                """
                INSERT INTO payments (
                    payment_id, event_id, usn, upi_id, upi_ref_id, base_amount,
                    discount_amount, final_amount, pricing_model_applied,
                    pricing_breakdown_json, payment_status, payment_gateway,
                    payment_timestamp, razorpay_order_id, payment_method, refund_status
                ) VALUES (?, ?, ?, ?, ?, ?, 0.0, ?, ?, ?, 'Pending', 'Razorpay', ?, ?, '', 'None')
                """,
                (
                    payment_row_id,
                    event_id,
                    usn,
                    "razorpay_checkout",
                    internal_order_id,
                    pricing["subtotal"],
                    total_amount,
                    pricing["tier_applied"],
                    json.dumps(pricing),
                    now_str,
                    rzp_order_id,
                ),
            )

            conn.commit()
            _sync_order_and_payment_to_firestore(cursor, internal_order_id)
            if college and str(college).strip():
                _fb_sync_query(cursor, "users", "usn", "SELECT * FROM users WHERE UPPER(usn) = UPPER(?)", (usn,))

            return {
                "success": True,
                "internal_order_id": internal_order_id,
                "razorpay_order_id": rzp_order_id,
                "key_id": cfg["key_id"],
                "mode": cfg["mode"],
                "amount_paise": amount_paise,
                "total_amount": total_amount,
                "currency": currency,
                "receipt": receipt,
                "event_id": event_id,
                "event_title": pricing["event_title"],
                "ticket_type": pricing["ticket_type"],
                "quantity": qty,
                "pricing": pricing,
                "timeout_seconds": PAYMENT_TIMEOUT_MINUTES * 60,
                "expires_at": expires_at,
                "prefill": {
                    "name": user_ctx.get("name") or usn,
                    "email": user_ctx.get("email") or "",
                },
                "notes": notes_payload,
            }
        finally:
            conn.close()


def _verify_and_sync_gateway_payment(
    client: razorpay.Client,
    order: Dict[str, Any],
    razorpay_payment_id: str,
) -> Dict[str, Any]:
    """Fetch live payment entity from Razorpay and confirm order_id, amount, currency, and capture state."""
    try:
        rzp_payment = client.payment.fetch(razorpay_payment_id, timeout=RAZORPAY_HTTP_TIMEOUT_SECONDS)
    except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as net_exc:
        raise PaymentGatewayNetworkError("Network timeout while confirming payment status with Razorpay.") from net_exc
    except BadRequestError as br_exc:
        raise PaymentVerificationError(f"Invalid Razorpay payment reference: {br_exc}") from br_exc
    except (GatewayError, ServerError) as gw_exc:
        raise PaymentGatewayNetworkError("Razorpay gateway unavailable while checking payment status.") from gw_exc

    if not rzp_payment:
        raise PaymentVerificationError("Payment details could not be retrieved from Razorpay.")

    gw_order_id = str(rzp_payment.get("order_id") or "").strip()
    if gw_order_id != order["razorpay_order_id"]:
        raise PaymentVerificationError("Order mismatch: Payment does not belong to this Razorpay order.")

    gw_amount = int(rzp_payment.get("amount") or -1)
    if gw_amount != int(order["amount_paise"]):
        raise PaymentVerificationError("Amount mismatch detected between gateway payment and order.")

    gw_currency = str(rzp_payment.get("currency") or "").strip().upper()
    if gw_currency != str(order.get("currency") or "INR").strip().upper():
        raise PaymentVerificationError("Currency mismatch detected between gateway payment and order.")

    gw_status = str(rzp_payment.get("status") or "").strip().lower()
    if gw_status == "authorized":
        try:
            captured_resp = client.payment.capture(
                razorpay_payment_id,
                int(order["amount_paise"]),
                {"currency": order.get("currency") or "INR"},
                timeout=RAZORPAY_HTTP_TIMEOUT_SECONDS,
            )
            if captured_resp:
                rzp_payment = captured_resp
                gw_status = str(rzp_payment.get("status") or "").strip().lower()
        except BadRequestError:
            # May already be captured concurrently; re-fetch authoritative state
            rzp_payment = client.payment.fetch(razorpay_payment_id, timeout=RAZORPAY_HTTP_TIMEOUT_SECONDS)
            gw_status = str(rzp_payment.get("status") or "").strip().lower()
        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError):
            pass

    return rzp_payment


def verify_razorpay_checkout_payment(
    internal_order_id: str,
    razorpay_order_id: str,
    razorpay_payment_id: str,
    razorpay_signature: str,
    expected_usn: str,
    is_admin_or_faculty: bool = False,
) -> Dict[str, Any]:
    """
    Verify Razorpay Checkout signature + live gateway status and issue tickets ONLY after confirmed capture.
    """
    client, cfg = _build_client()

    # Step 1: Load and validate order ownership first
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT * FROM payment_orders WHERE internal_order_id = ?", (internal_order_id,))
        order_row = cursor.fetchone()
        if not order_row:
            raise ValueError(f"Payment order '{internal_order_id}' not found.")
        order = dict(order_row)
    finally:
        conn.close()

    if expected_usn and not is_admin_or_faculty and order["usn"].upper() != expected_usn.upper():
        raise PermissionError("Unauthorized: You can only verify your own payment orders.")

    if order.get("gateway_mode") and order["gateway_mode"] != cfg["mode"]:
        raise PaymentConfigurationError(
            f"Order was created in '{order['gateway_mode']}' mode, cannot verify in '{cfg['mode']}' mode."
        )

    if str(razorpay_order_id or "").strip() != str(order.get("razorpay_order_id") or "").strip():
        raise PaymentVerificationError("Razorpay order_id does not match the server order.")

    # Step 2: Cryptographic HMAC-SHA256 signature verification using Key Secret on server
    try:
        client.utility.verify_payment_signature(
            {
                "razorpay_order_id": razorpay_order_id,
                "razorpay_payment_id": razorpay_payment_id,
                "razorpay_signature": razorpay_signature,
            }
        )
    except SignatureVerificationError as sig_exc:
        logger.warning("Razorpay signature verification failed for order %s: %s", internal_order_id, sig_exc)
        with REGISTRATION_LOCK:
            conn = get_connection()
            cursor = conn.cursor()
            try:
                now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                cursor.execute(
                    """
                    UPDATE payment_orders
                    SET failure_reason = ?, updated_at = ?
                    WHERE internal_order_id = ? AND payment_status = 'Pending'
                    """,
                    ("Payment signature verification failed.", now_str, internal_order_id),
                )
                conn.commit()
            finally:
                conn.close()
        raise PaymentVerificationError("Payment signature verification failed. Ticket not issued.") from sig_exc

    # Step 3: Fetch live gateway status (never trust frontend callback alone)
    rzp_payment = _verify_and_sync_gateway_payment(client, order, razorpay_payment_id)
    gw_status = str(rzp_payment.get("status") or "").strip().lower()
    method_label = _extract_method_label(rzp_payment)

    with REGISTRATION_LOCK:
        conn = get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT * FROM payment_orders WHERE internal_order_id = ?", (internal_order_id,))
            latest_row = cursor.fetchone()
            if not latest_row:
                raise ValueError(f"Payment order '{internal_order_id}' not found.")
            latest = dict(latest_row)

            if latest["payment_status"] == "Refunded":
                raise PaymentVerificationError("This payment has already been refunded.")

            if gw_status == "captured" or (latest["payment_status"] == "Captured" and int(latest.get("fulfilled") or 0) == 1):
                return _fulfill_paid_order_locked(
                    cursor,
                    conn,
                    latest,
                    razorpay_payment_id=razorpay_payment_id,
                    payment_method=method_label,
                    razorpay_signature=razorpay_signature,
                )

            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            if gw_status == "authorized":
                if PAYMENT_STATE_RANK.get(latest["payment_status"], 0) < PAYMENT_STATE_RANK["Authorized"]:
                    cursor.execute(
                        """
                        UPDATE payment_orders
                        SET payment_status = 'Authorized',
                            razorpay_payment_id = ?,
                            razorpay_signature = ?,
                            payment_method = ?,
                            updated_at = ?
                        WHERE internal_order_id = ?
                        """,
                        (razorpay_payment_id, razorpay_signature, method_label, now_str, internal_order_id),
                    )
                    cursor.execute(
                        """
                        UPDATE payments
                        SET payment_status = 'Authorized',
                            razorpay_payment_id = ?,
                            payment_method = ?,
                            upi_ref_id = ?,
                            payment_timestamp = ?
                        WHERE payment_id = ?
                        """,
                        (razorpay_payment_id, method_label, razorpay_payment_id, now_str, f"PAY-{internal_order_id[-10:]}"),
                    )
                    conn.commit()
                    _sync_order_and_payment_to_firestore(cursor, internal_order_id)
                return {
                    "success": False,
                    "payment_status": "Authorized",
                    "message": "Payment is authorized and awaiting capture confirmation from Razorpay.",
                    "internal_order_id": internal_order_id,
                    "razorpay_order_id": latest["razorpay_order_id"],
                    "razorpay_payment_id": razorpay_payment_id,
                    "payment_method": method_label,
                    "amount_paid": latest["payment_amount"],
                    "currency": latest["currency"],
                }

            if gw_status == "failed":
                err_desc = str(rzp_payment.get("error_description") or rzp_payment.get("error_reason") or "Payment failed at bank/UPI.")
                if latest["payment_status"] == "Pending":
                    cursor.execute(
                        """
                        UPDATE payment_orders
                        SET payment_status = 'Failed',
                            razorpay_payment_id = ?,
                            payment_method = ?,
                            failure_reason = ?,
                            updated_at = ?
                        WHERE internal_order_id = ?
                        """,
                        (razorpay_payment_id, method_label, err_desc, now_str, internal_order_id),
                    )
                    cursor.execute(
                        """
                        UPDATE payments
                        SET payment_status = 'Failed',
                            razorpay_payment_id = ?,
                            payment_method = ?
                        WHERE payment_id = ?
                        """,
                        (razorpay_payment_id, method_label, f"PAY-{internal_order_id[-10:]}"),
                    )
                    conn.commit()
                    _sync_order_and_payment_to_firestore(cursor, internal_order_id)
                raise PaymentVerificationError(f"Payment failed: {err_desc}")

            # Payment still created / pending at gateway
            return {
                "success": False,
                "payment_status": "Pending",
                "message": "Payment is still pending confirmation at Razorpay. Please check status again in a few seconds.",
                "internal_order_id": internal_order_id,
                "razorpay_order_id": latest["razorpay_order_id"],
                "razorpay_payment_id": razorpay_payment_id,
                "payment_method": method_label,
                "amount_paid": latest["payment_amount"],
                "currency": latest["currency"],
            }
        finally:
            conn.close()


def sync_razorpay_order_status(
    internal_order_id: str,
    caller_usn: str,
    is_admin_or_faculty: bool = False,
) -> Dict[str, Any]:
    """
    Reconcile live payment status with Razorpay for a given internal order ID.
    Safely completes ticket issuance if the user paid inside Razorpay Checkout and closed the tab
    before the frontend callback ran.
    """
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT * FROM payment_orders WHERE internal_order_id = ?", (internal_order_id,))
        order_row = cursor.fetchone()
        if not order_row:
            raise ValueError(f"Payment order '{internal_order_id}' not found.")
        order = dict(order_row)
    finally:
        conn.close()

    if caller_usn and not is_admin_or_faculty and order["usn"].upper() != caller_usn.upper():
        raise PermissionError("Unauthorized: You can only check status of your own payment orders.")

    if order["payment_status"] == "Captured" and int(order.get("fulfilled") or 0) == 1:
        with REGISTRATION_LOCK:
            conn = get_connection()
            cursor = conn.cursor()
            try:
                cursor.execute("SELECT * FROM payment_orders WHERE internal_order_id = ?", (internal_order_id,))
                refreshed = dict(cursor.fetchone())
                return _fulfill_paid_order_locked(
                    cursor,
                    conn,
                    refreshed,
                    razorpay_payment_id=refreshed.get("razorpay_payment_id") or "",
                    payment_method=refreshed.get("payment_method") or "razorpay",
                )
            finally:
                conn.close()

    if order["payment_status"] == "Refunded":
        sanitized = _sanitize_order_for_client(order)
        sanitized["success"] = True
        return sanitized

    # Query Razorpay API for payments attached to this order_id
    client, _ = _build_client(get_razorpay_config(mode_override=order.get("gateway_mode") or None))
    try:
        payments_resp = client.order.payments(order["razorpay_order_id"], timeout=RAZORPAY_HTTP_TIMEOUT_SECONDS)
    except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as net_exc:
        raise PaymentGatewayNetworkError("Network timeout checking payment status with Razorpay.") from net_exc
    except (GatewayError, ServerError, BadRequestError) as gw_exc:
        raise PaymentGatewayNetworkError(f"Unable to check Razorpay order status: {gw_exc}") from gw_exc

    items = list((payments_resp or {}).get("items") or [])
    captured_item = next((p for p in items if str(p.get("status") or "").lower() == "captured"), None)
    authorized_item = next((p for p in items if str(p.get("status") or "").lower() == "authorized"), None)
    failed_items = [p for p in items if str(p.get("status") or "").lower() == "failed"]

    chosen = captured_item or authorized_item
    if authorized_item and not captured_item:
        verified = _verify_and_sync_gateway_payment(client, order, str(authorized_item.get("id") or ""))
        if str(verified.get("status") or "").lower() == "captured":
            captured_item = verified
        chosen = verified

    with REGISTRATION_LOCK:
        conn = get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT * FROM payment_orders WHERE internal_order_id = ?", (internal_order_id,))
            latest = dict(cursor.fetchone())
            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            if captured_item:
                pid = str(captured_item.get("id") or "")
                method_label = _extract_method_label(captured_item)
                return _fulfill_paid_order_locked(
                    cursor, conn, latest, razorpay_payment_id=pid, payment_method=method_label
                )

            if authorized_item or (chosen and str(chosen.get("status") or "").lower() == "authorized"):
                pid = str((chosen or authorized_item).get("id") or "")
                method_label = _extract_method_label(chosen or authorized_item)
                if PAYMENT_STATE_RANK.get(latest["payment_status"], 0) < PAYMENT_STATE_RANK["Authorized"]:
                    cursor.execute(
                        """
                        UPDATE payment_orders
                        SET payment_status = 'Authorized',
                            razorpay_payment_id = ?,
                            payment_method = ?,
                            updated_at = ?
                        WHERE internal_order_id = ?
                        """,
                        (pid, method_label, now_str, internal_order_id),
                    )
                    conn.commit()
                    _sync_order_and_payment_to_firestore(cursor, internal_order_id)
                return {
                    "success": False,
                    "payment_status": "Authorized",
                    "message": "Payment is authorized and awaiting capture.",
                    "internal_order_id": internal_order_id,
                    "razorpay_order_id": latest["razorpay_order_id"],
                    "razorpay_payment_id": pid,
                    "payment_method": method_label,
                    "amount_paid": latest["payment_amount"],
                    "currency": latest["currency"],
                }

            # Check expiration when there is still no successful/authorized payment
            exp_str = (latest.get("expires_at") or "").strip()
            is_expired = False
            if exp_str:
                try:
                    is_expired = datetime.now() > datetime.strptime(exp_str[:19], "%Y-%m-%d %H:%M:%S")
                except ValueError:
                    is_expired = False

            if failed_items and latest["payment_status"] == "Pending":
                last_fail = failed_items[-1]
                err_desc = str(last_fail.get("error_description") or last_fail.get("error_reason") or "Payment failed.")
                pid = str(last_fail.get("id") or "")
                method_label = _extract_method_label(last_fail)
                cursor.execute(
                    """
                    UPDATE payment_orders
                    SET payment_status = 'Failed',
                        razorpay_payment_id = ?,
                        payment_method = ?,
                        failure_reason = ?,
                        updated_at = ?
                    WHERE internal_order_id = ?
                    """,
                    (pid, method_label, err_desc, now_str, internal_order_id),
                )
                cursor.execute(
                    "UPDATE payments SET payment_status = 'Failed', razorpay_payment_id = ?, payment_method = ? WHERE payment_id = ?",
                    (pid, method_label, f"PAY-{internal_order_id[-10:]}"),
                )
                conn.commit()
                _sync_order_and_payment_to_firestore(cursor, internal_order_id)
                return {
                    "success": False,
                    "payment_status": "Failed",
                    "message": err_desc,
                    "internal_order_id": internal_order_id,
                    "razorpay_order_id": latest["razorpay_order_id"],
                    "razorpay_payment_id": pid,
                    "amount_paid": latest["payment_amount"],
                    "currency": latest["currency"],
                }

            if is_expired and latest["payment_status"] == "Pending":
                cursor.execute(
                    """
                    UPDATE payment_orders
                    SET payment_status = 'Failed',
                        failure_reason = 'Checkout payment window expired before completion.',
                        updated_at = ?
                    WHERE internal_order_id = ?
                    """,
                    (now_str, internal_order_id),
                )
                cursor.execute(
                    "UPDATE payments SET payment_status = 'Failed' WHERE payment_id = ?",
                    (f"PAY-{internal_order_id[-10:]}",),
                )
                conn.commit()
                _sync_order_and_payment_to_firestore(cursor, internal_order_id)
                return {
                    "success": False,
                    "payment_status": "Failed",
                    "expired": True,
                    "message": "Time Limit Exceeded: The 5-minute payment window expired without a completed payment.",
                    "internal_order_id": internal_order_id,
                    "razorpay_order_id": latest["razorpay_order_id"],
                }

            return {
                "success": False,
                "payment_status": latest["payment_status"],
                "message": "Payment is currently Pending. Complete checkout or recheck shortly.",
                "internal_order_id": internal_order_id,
                "razorpay_order_id": latest["razorpay_order_id"],
                "razorpay_payment_id": latest.get("razorpay_payment_id") or "",
                "amount_paid": latest["payment_amount"],
                "currency": latest["currency"],
                "failure_reason": latest.get("failure_reason") or "",
            }
        finally:
            conn.close()


def mark_razorpay_order_failed(
    internal_order_id: str,
    caller_usn: str,
    reason: str = "Payment failed or cancelled by user.",
    razorpay_payment_id: str = "",
) -> Dict[str, Any]:
    """Safely record checkout payment failure from client callback (only downgrades Pending orders)."""
    with REGISTRATION_LOCK:
        conn = get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT * FROM payment_orders WHERE internal_order_id = ?", (internal_order_id,))
            row = cursor.fetchone()
            if not row:
                raise ValueError("Payment order not found.")
            order = dict(row)
            if order["usn"].upper() != caller_usn.upper():
                raise PermissionError("Unauthorized order update.")

            if order["payment_status"] in ("Captured", "Authorized", "Refunded"):
                return {
                    "success": True,
                    "payment_status": order["payment_status"],
                    "message": f"Order already in '{order['payment_status']}' state.",
                }

            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            clean_reason = (reason or "Payment failed.").strip()[:300]
            cursor.execute(
                """
                UPDATE payment_orders
                SET payment_status = 'Failed',
                    razorpay_payment_id = COALESCE(NULLIF(?, ''), razorpay_payment_id),
                    failure_reason = ?,
                    updated_at = ?
                WHERE internal_order_id = ? AND payment_status = 'Pending'
                """,
                (razorpay_payment_id, clean_reason, now_str, internal_order_id),
            )
            cursor.execute(
                "UPDATE payments SET payment_status = 'Failed' WHERE payment_id = ? AND payment_status = 'Pending'",
                (f"PAY-{internal_order_id[-10:]}",),
            )
            conn.commit()
            _sync_order_and_payment_to_firestore(cursor, internal_order_id)
            return {
                "success": True,
                "payment_status": "Failed",
                "message": clean_reason,
                "internal_order_id": internal_order_id,
            }
        finally:
            conn.close()


def _apply_refund_state_locked(
    cursor,
    conn,
    order: Dict[str, Any],
    refund_id: str,
    refund_amount_rupees: float,
    now_str: str,
) -> Dict[str, Any]:
    """Update order, registrations, event seat count, and payment history when a refund completes."""
    internal_order_id = order["internal_order_id"]
    event_id = order["event_id"]

    # Update registrations only if not already marked Refunded (prevents double seat decrement)
    cursor.execute(
        """
        UPDATE registrations
        SET payment_status = 'Refunded'
        WHERE order_id = ? AND LOWER(COALESCE(payment_status, '')) != 'refunded'
        """,
        (internal_order_id,),
    )
    affected_regs = cursor.rowcount
    if affected_regs > 0:
        cursor.execute(
            "UPDATE events SET registered_count = MAX(0, COALESCE(registered_count, 0) - ?) WHERE event_id = ?",
            (affected_regs, event_id),
        )

    cursor.execute(
        """
        UPDATE payment_orders
        SET payment_status = 'Refunded',
            refund_status = 'Processed',
            refund_id = ?,
            refund_amount = ?,
            refunded_at = ?,
            updated_at = ?
        WHERE internal_order_id = ?
        """,
        (refund_id, refund_amount_rupees, now_str, now_str, internal_order_id),
    )
    cursor.execute(
        """
        UPDATE payments
        SET payment_status = 'Refunded',
            refund_id = ?,
            refund_status = 'Processed',
            refund_amount = ?
        WHERE payment_id = ? OR razorpay_order_id = ?
        """,
        (refund_id, refund_amount_rupees, f"PAY-{internal_order_id[-10:]}", order.get("razorpay_order_id") or ""),
    )

    cursor.execute("SELECT title FROM events WHERE event_id = ?", (event_id,))
    evt_r = cursor.fetchone()
    event_title = evt_r["title"] if evt_r else event_id

    send_notification(
        cursor,
        conn,
        order["usn"],
        title=f"Refund Processed: {event_title}",
        message=(
            f"Refund of ₹{refund_amount_rupees:.2f} (Refund ID: {refund_id}) has been processed for Order {internal_order_id}."
        ),
        notif_type="info",
    )

    conn.commit()
    _sync_order_and_payment_to_firestore(cursor, internal_order_id, event_id)
    if affected_regs > 0:
        _fb_sync_query(
            cursor,
            "registrations",
            "reg_id",
            "SELECT * FROM registrations WHERE order_id = ?",
            (internal_order_id,),
        )
    return {
        "success": True,
        "internal_order_id": internal_order_id,
        "razorpay_order_id": order.get("razorpay_order_id") or "",
        "razorpay_payment_id": order.get("razorpay_payment_id") or "",
        "payment_status": "Refunded",
        "refund_status": "Processed",
        "refund_id": refund_id,
        "refund_amount": refund_amount_rupees,
        "refunded_at": now_str,
    }


def process_razorpay_webhook(
    raw_body: bytes,
    signature_header: str,
    event_id_header: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Verify Razorpay webhook authenticity over the exact raw request body bytes,
    enforce idempotency, and process lifecycle events safely despite duplicates or out-of-order arrivals.
    """
    if not raw_body:
        raise PaymentVerificationError("Empty webhook request body.")
    if not signature_header or not signature_header.strip():
        raise PaymentVerificationError("Missing X-Razorpay-Signature header.")

    try:
        raw_text = raw_body.decode("utf-8")
    except UnicodeDecodeError as ude:
        raise PaymentVerificationError("Webhook body must be UTF-8 encoded JSON.") from ude

    cfg = get_razorpay_config()
    webhook_secret = (cfg.get("webhook_secret") or "").strip()
    if not webhook_secret:
        raise PaymentConfigurationError(
            f"Razorpay webhook secret not configured for {cfg['mode']} mode."
        )

    client, _ = _build_client(cfg)
    try:
        client.utility.verify_webhook_signature(raw_text, signature_header.strip(), webhook_secret)
    except SignatureVerificationError as sig_exc:
        logger.warning("Rejected invalid Razorpay webhook signature.")
        raise PaymentVerificationError("Invalid Razorpay webhook signature.") from sig_exc

    try:
        payload = json.loads(raw_text)
    except json.JSONDecodeError as jde:
        raise ValueError("Invalid JSON webhook payload.") from jde

    event_type = str(payload.get("event") or "").strip()
    payload_obj = payload.get("payload") or {}
    payment_entity = ((payload_obj.get("payment") or {}).get("entity")) or {}
    order_entity = ((payload_obj.get("order") or {}).get("entity")) or {}
    refund_entity = ((payload_obj.get("refund") or {}).get("entity")) or {}

    rzp_order_id = str(
        payment_entity.get("order_id")
        or order_entity.get("id")
        or refund_entity.get("payment_id") and payment_entity.get("order_id")
        or ""
    ).strip()
    rzp_payment_id = str(payment_entity.get("id") or refund_entity.get("payment_id") or "").strip()
    entity_id = str(refund_entity.get("id") or payment_entity.get("id") or order_entity.get("id") or "")

    payload_hash = hashlib.sha256(raw_body).hexdigest()
    event_key = (
        f"hdr:{event_id_header.strip()}"
        if event_id_header and event_id_header.strip()
        else f"evt:{event_type}:{entity_id}:{payload_hash[:24]}"
    )

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    with REGISTRATION_LOCK:
        conn = get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT 1 FROM razorpay_webhook_events WHERE event_key = ?", (event_key,))
            if cursor.fetchone():
                return {"success": True, "status": "duplicate_ignored", "event": event_type}

            # Locate order either by razorpay_order_id or by razorpay_payment_id (for refund.processed)
            order_row = None
            if rzp_order_id:
                cursor.execute("SELECT * FROM payment_orders WHERE razorpay_order_id = ?", (rzp_order_id,))
                order_row = cursor.fetchone()
            if not order_row and rzp_payment_id:
                cursor.execute("SELECT * FROM payment_orders WHERE razorpay_payment_id = ?", (rzp_payment_id,))
                order_row = cursor.fetchone()

            if not order_row:
                cursor.execute(
                    """
                    INSERT OR IGNORE INTO razorpay_webhook_events (
                        event_key, event_type, razorpay_order_id, razorpay_payment_id, payload_hash, status, received_at
                    ) VALUES (?, ?, ?, ?, ?, 'ignored_unknown_order', ?)
                    """,
                    (event_key, event_type, rzp_order_id, rzp_payment_id, payload_hash, now_str),
                )
                conn.commit()
                return {"success": True, "status": "ignored_unknown_order", "event": event_type}

            order = dict(order_row)
            internal_order_id = order["internal_order_id"]
            action_result = "processed"

            if event_type in ("payment.captured", "order.paid"):
                # Validate gateway amount/currency if present in entity
                entity_amount = payment_entity.get("amount") or order_entity.get("amount_paid") or order_entity.get("amount")
                if entity_amount is not None and int(entity_amount) != int(order["amount_paise"]):
                    raise PaymentVerificationError("Webhook amount mismatch detected.")
                method_label = _extract_method_label(payment_entity) if payment_entity else (order.get("payment_method") or "razorpay")
                effective_pid = rzp_payment_id or order.get("razorpay_payment_id") or ""
                if order["payment_status"] != "Refunded":
                    _fulfill_paid_order_locked(
                        cursor, conn, order, razorpay_payment_id=effective_pid, payment_method=method_label
                    )

            elif event_type == "payment.authorized":
                # Do not downgrade Captured or Refunded states on late delivery
                if PAYMENT_STATE_RANK.get(order["payment_status"], 0) < PAYMENT_STATE_RANK["Authorized"]:
                    method_label = _extract_method_label(payment_entity)
                    cursor.execute(
                        """
                        UPDATE payment_orders
                        SET payment_status = 'Authorized',
                            razorpay_payment_id = COALESCE(NULLIF(?, ''), razorpay_payment_id),
                            payment_method = COALESCE(NULLIF(?, ''), payment_method),
                            updated_at = ?
                        WHERE internal_order_id = ?
                        """,
                        (rzp_payment_id, method_label, now_str, internal_order_id),
                    )
                    cursor.execute(
                        "UPDATE payments SET payment_status = 'Authorized', razorpay_payment_id = ?, payment_method = ? WHERE payment_id = ?",
                        (rzp_payment_id, method_label, f"PAY-{internal_order_id[-10:]}"),
                    )
                    conn.commit()
                    _sync_order_and_payment_to_firestore(cursor, internal_order_id)
                else:
                    action_result = "ignored_out_of_order"

            elif event_type == "payment.failed":
                # Never mark Authorized/Captured/Refunded order as Failed due to out-of-order failed retry event
                if order["payment_status"] == "Pending":
                    err_desc = str(
                        payment_entity.get("error_description")
                        or payment_entity.get("error_reason")
                        or "Payment failed at Razorpay."
                    )
                    method_label = _extract_method_label(payment_entity) if payment_entity else ""
                    cursor.execute(
                        """
                        UPDATE payment_orders
                        SET payment_status = 'Failed',
                            razorpay_payment_id = COALESCE(NULLIF(?, ''), razorpay_payment_id),
                            payment_method = COALESCE(NULLIF(?, ''), payment_method),
                            failure_reason = ?,
                            updated_at = ?
                        WHERE internal_order_id = ?
                        """,
                        (rzp_payment_id, method_label, err_desc, now_str, internal_order_id),
                    )
                    cursor.execute(
                        "UPDATE payments SET payment_status = 'Failed', razorpay_payment_id = ?, payment_method = ? WHERE payment_id = ?",
                        (rzp_payment_id, method_label, f"PAY-{internal_order_id[-10:]}"),
                    )
                    conn.commit()
                    _sync_order_and_payment_to_firestore(cursor, internal_order_id)
                else:
                    action_result = "ignored_out_of_order"

            elif event_type == "refund.processed":
                rfnd_id = str(refund_entity.get("id") or "").strip()
                rfnd_amt_paise = refund_entity.get("amount") or order["amount_paise"]
                rfnd_rupees = _paise_to_rupees(rfnd_amt_paise)
                if order["payment_status"] != "Refunded":
                    _apply_refund_state_locked(cursor, conn, order, rfnd_id, rfnd_rupees, now_str)
                else:
                    action_result = "already_refunded"
            else:
                action_result = "unhandled_event_type"

            cursor.execute(
                """
                INSERT OR IGNORE INTO razorpay_webhook_events (
                    event_key, event_type, razorpay_order_id, razorpay_payment_id, payload_hash, status, received_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (event_key, event_type, order.get("razorpay_order_id") or rzp_order_id, rzp_payment_id, payload_hash, action_result, now_str),
            )
            conn.commit()
            _fb_sync_query(
                cursor,
                "razorpay_webhook_events",
                "event_key",
                "SELECT * FROM razorpay_webhook_events WHERE event_key = ?",
                (event_key,),
            )
            return {"success": True, "status": action_result, "event": event_type, "internal_order_id": internal_order_id}
        finally:
            conn.close()


def issue_razorpay_refund(
    internal_order_id: str,
    admin_usn: str,
    reason: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Issue a full refund via the official Razorpay Refunds API for a Captured payment.
    Must be restricted to authorized administrators only.
    """
    with REGISTRATION_LOCK:
        conn = get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT * FROM payment_orders WHERE internal_order_id = ?", (internal_order_id,))
            row = cursor.fetchone()
            if not row:
                raise ValueError(f"Payment order '{internal_order_id}' not found.")
            order = dict(row)
        finally:
            conn.close()

    if order["payment_status"] == "Refunded" or order.get("refund_status") == "Processed":
        raise ValueError("This payment has already been refunded.")
    if order["payment_status"] != "Captured":
        raise ValueError(f"Only Captured payments can be refunded (current status: {order['payment_status']}).")

    rzp_payment_id = str(order.get("razorpay_payment_id") or "").strip()
    if not rzp_payment_id:
        raise ValueError("Missing Razorpay Payment ID; cannot initiate gateway refund.")

    client, _ = _build_client(get_razorpay_config(mode_override=order.get("gateway_mode") or None))
    refund_payload = {
        "amount": int(order["amount_paise"]),
        "notes": {
            "internal_order_id": internal_order_id,
            "initiated_by_admin": admin_usn,
            "reason": (reason or "Admin requested refund")[:200],
        },
    }

    try:
        rzp_refund = client.payment.refund(rzp_payment_id, refund_payload, timeout=RAZORPAY_HTTP_TIMEOUT_SECONDS)
    except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as net_exc:
        raise PaymentGatewayNetworkError("Network timeout while requesting refund from Razorpay.") from net_exc
    except BadRequestError as br_exc:
        raise ValueError(f"Razorpay rejected refund request: {br_exc}") from br_exc
    except (GatewayError, ServerError) as gw_exc:
        raise PaymentGatewayNetworkError("Razorpay gateway unavailable while processing refund.") from gw_exc

    refund_id = str((rzp_refund or {}).get("id") or "").strip()
    if not refund_id:
        raise PaymentGatewayNetworkError("Invalid refund response received from Razorpay.")

    refund_amount = _paise_to_rupees((rzp_refund or {}).get("amount") or order["amount_paise"])
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    with REGISTRATION_LOCK:
        conn = get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT * FROM payment_orders WHERE internal_order_id = ?", (internal_order_id,))
            latest = dict(cursor.fetchone())
            return _apply_refund_state_locked(cursor, conn, latest, refund_id, refund_amount, now_str)
        finally:
            conn.close()


def reconcile_paid_order(internal_order_id: str) -> Dict[str, Any]:
    """Admin recovery utility when payment was captured on Razorpay yet ticket generation did not complete."""
    with REGISTRATION_LOCK:
        conn = get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT * FROM payment_orders WHERE internal_order_id = ?", (internal_order_id,))
            row = cursor.fetchone()
            if not row:
                raise ValueError(f"Payment order '{internal_order_id}' not found.")
            order = dict(row)
            if order["payment_status"] != "Captured":
                raise ValueError("Order is not in Captured status.")
            return _fulfill_paid_order_locked(
                cursor,
                conn,
                order,
                razorpay_payment_id=order.get("razorpay_payment_id") or "",
                payment_method=order.get("payment_method") or "razorpay",
            )
        finally:
            conn.close()


def get_user_payment_history(usn: str) -> List[Dict[str, Any]]:
    """Return payment history for a specific user (sanitized, without gateway signatures)."""
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            SELECT po.*, e.title AS event_title
            FROM payment_orders po
            LEFT JOIN events e ON po.event_id = e.event_id
            WHERE UPPER(po.usn) = UPPER(?)
            ORDER BY po.created_at DESC
            """,
            (usn,),
        )
        return [_sanitize_order_for_client(dict(r)) for r in cursor.fetchall()]
    finally:
        conn.close()


def get_admin_payment_transactions(
    event_id: Optional[str] = None,
    status: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    search: Optional[str] = None,
) -> Dict[str, Any]:
    """Return summary KPIs and filtered payment transactions for the Admin Tickets dashboard."""
    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """
            SELECT po.*,
                   e.title AS event_title,
                   e.fee AS event_fee,
                   u.name AS user_name,
                   u.email AS user_email,
                   u.role AS user_role,
                   u.department AS user_department
            FROM payment_orders po
            LEFT JOIN events e ON po.event_id = e.event_id
            LEFT JOIN users u ON UPPER(po.usn) = UPPER(u.usn)
            ORDER BY po.created_at DESC
            """
        )
        all_rows = [dict(r) for r in cursor.fetchall()]
    finally:
        conn.close()

    clean_eid = (event_id or "").strip()
    filter_event = bool(clean_eid and clean_eid.lower() != "all")
    clean_status = (status or "").strip().lower()
    filter_status = bool(clean_status and clean_status != "all")
    d_from = (date_from or "").strip()[:10]
    d_to = (date_to or "").strip()[:10]
    q = (search or "").strip().lower()

    # Global summary reflects all event/date-filtered transactions or overall portfolio
    base_rows = []
    for row in all_rows:
        if filter_event and row.get("event_id") != clean_eid:
            continue
        row_date = str(row.get("completed_at") or row.get("created_at") or "")[:10]
        if d_from and row_date and row_date < d_from:
            continue
        if d_to and row_date and row_date > d_to:
            continue
        base_rows.append(row)

    summary = {
        "total_tickets_sold": sum(
            int(r.get("quantity") or 0)
            for r in base_rows
            if r.get("payment_status") == "Captured" and int(r.get("fulfilled") or 0) == 1
        ),
        "successful_payments": sum(1 for r in base_rows if r.get("payment_status") == "Captured"),
        "pending_payments": sum(1 for r in base_rows if r.get("payment_status") in ("Pending", "Authorized")),
        "failed_payments": sum(1 for r in base_rows if r.get("payment_status") == "Failed"),
        "refunded_payments": sum(1 for r in base_rows if r.get("payment_status") == "Refunded"),
        "total_collected_amount": round(
            sum(float(r.get("payment_amount") or 0.0) for r in base_rows if r.get("payment_status") == "Captured"),
            2,
        ),
        "total_refunded_amount": round(
            sum(float(r.get("refund_amount") or r.get("payment_amount") or 0.0) for r in base_rows if r.get("payment_status") == "Refunded"),
            2,
        ),
    }

    filtered = []
    for row in base_rows:
        if filter_status and str(row.get("payment_status") or "").lower() != clean_status:
            continue
        if q:
            hay = " ".join(
                str(row.get(k) or "")
                for k in (
                    "internal_order_id",
                    "razorpay_order_id",
                    "razorpay_payment_id",
                    "refund_id",
                    "usn",
                    "user_name",
                    "user_email",
                    "event_title",
                    "payment_method",
                )
            ).lower()
            if q not in hay:
                continue
        clean = _sanitize_order_for_client(row)
        clean["transaction_date"] = row.get("completed_at") or row.get("refunded_at") or row.get("created_at") or ""
        filtered.append(clean)

    return {
        "summary": summary,
        "transactions": filtered,
        "total_count": len(filtered),
    }
