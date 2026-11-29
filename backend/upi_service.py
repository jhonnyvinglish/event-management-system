"""
UPI Payment Gateway Integration Service
KLS VDIT Event Management System - Department of CSE (AI & ML)

Implements:
1. Dynamic Locked UPI Payment Intent generation following NPCI standards.
2. Simulated Gateway API Handshake (Razorpay / PhonePe) with server-validated amounts.
3. Locked Dynamic QR code generation with pre-filled, tamper-proof amounts.
4. Instant payment verification and automated ticket pass provisioning.
"""

import os
import json
import uuid
import urllib.parse
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List

from .database import (
    get_connection,
    next_sequential_id,
    sync_registration_to_joined_by,
    validate_user_ticket_quantity,
    validate_uploaded_id_for_user,
    validate_group_id_documents,
    REGISTRATION_LOCK,
)
from .pricing_engine import calculate_current_price
from .qr_service import generate_ticket_token, generate_qr_data_uri
from .notification_service import send_notification, send_registration_confirmation_email

# Institutional Payee Credentials (NPCI UPI Specification)
DEFAULT_MERCHANT_VPA = "klsvdit.events@upi"
DEFAULT_PAYEE_NAME = "KLS VDIT Campus Events"
DEFAULT_MERCHANT_CODE = "8220" # College / Educational Institution MCC
PAYMENT_TIMEOUT_MINUTES = 5


class PaymentTimeoutError(Exception):
    """Raised when a UPI payment exceeds the enforced 5-minute window."""
    pass


def generate_locked_upi_uri(
    order_id: str,
    amount: float,
    event_title: str,
    ticket_type: str,
    quantity: int,
    merchant_vpa: str = DEFAULT_MERCHANT_VPA,
    payee_name: str = DEFAULT_PAYEE_NAME
) -> str:
    """
    Constructs an NPCI-compliant locked dynamic UPI URI.
    The 'am' (amount) parameter locks the payable amount inside Google Pay,
    PhonePe, Paytm, and BHIM so the user cannot tamper with the price.
    """
    clean_title = event_title[:24].replace("&", "and")
    transaction_note = f"Pass-{clean_title} ({ticket_type} x{quantity})"
    encoded_note = urllib.parse.quote(transaction_note)
    encoded_payee = urllib.parse.quote(payee_name)
    
    # NPCI Deep Link Standard for Dynamic Locked Invoices
    upi_uri = (
        f"upi://pay?pa={merchant_vpa}"
        f"&pn={encoded_payee}"
        f"&mc={DEFAULT_MERCHANT_CODE}"
        f"&tr={order_id}"
        f"&tn={encoded_note}"
        f"&am={amount:.2f}"
        f"&cu=INR"
    )
    return upi_uri


def simulate_gateway_handshake(
    order_id: str,
    amount: float,
    event_id: str,
    usn: str,
    ticket_type: str,
    quantity: int
) -> Dict[str, Any]:
    """
    Simulates the server-to-server gateway API handshake with Razorpay and PhonePe,
    passing the server-validated variable amount.
    """
    amount_in_paise = int(round(amount * 100))

    # Razorpay Orders API payload simulation (https://api.razorpay.com/v1/orders)
    razorpay_order = {
        "id": f"order_{uuid.uuid4().hex[:14]}",
        "entity": "order",
        "amount": amount_in_paise,
        "amount_paid": 0,
        "amount_due": amount_in_paise,
        "currency": "INR",
        "receipt": f"rcpt_{order_id[-8:]}",
        "status": "created",
        "attempts": 0,
        "notes": {
            "college_order_id": order_id,
            "event_id": event_id,
            "attendee_usn": usn,
            "tier": ticket_type,
            "quantity": str(quantity)
        },
        "created_at": int(datetime.now().timestamp())
    }

    # PhonePe UPI Dynamic QR API payload simulation (https://api.phonepe.com/apis/hermes)
    phonepe_handshake = {
        "merchantId": "KLSVDITONLINE",
        "merchantTransactionId": order_id,
        "merchantUserId": usn,
        "amount": amount_in_paise,
        "redirectUrl": f"/api/payments/upi/callback?order_id={order_id}",
        "callbackUrl": f"/api/payments/upi/webhook",
        "paymentInstrument": {
            "type": "UPI_QR"
        }
    }

    return {
        "gateway_provider": "Razorpay & PhonePe Dual UPI Engine",
        "razorpay": razorpay_order,
        "phonepe": phonepe_handshake
    }


def create_upi_payment_order(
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
    Step 1 of UPI Handshake:
    - Validates min/max ticket bounds per person, remaining capacity, and ID proofs for all attendees.
    - Calculates the secure current price using calculate_current_price().
    - Spins up a unique order ID and locked NPCI UPI string.
    - Generates a high-contrast dynamic QR code.
    - Saves order to database with strict 5-minute expiration window.
    """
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
                cursor.execute("SELECT usn, role, email, department, college FROM users WHERE UPPER(usn) = UPPER(?)", (usn,))
                u_row = cursor.fetchone()
                user_ctx = dict(u_row) if u_row else {"usn": usn, "role": "student"}
            per_ticket_docs = validate_group_id_documents(
                cursor, user_ctx, qty, id_doc_id, member_doc_ids
            )
            verified_doc = per_ticket_docs[0]
            verified_doc_id = verified_doc["doc_id"] if verified_doc else None
            verified_doc_type = verified_doc["doc_type"] if verified_doc else None
            stored_member_doc_ids = [
                (d["doc_id"] if d else None) for d in per_ticket_docs[1:]
            ]

            from .database import resolve_user_college
            resolved_college = resolve_user_college(
                college or user_ctx.get("college"),
                role=user_ctx.get("role"),
                email=user_ctx.get("email"),
                department=user_ctx.get("department"),
            )
            if college and str(college).strip():
                cursor.execute("UPDATE users SET college = ? WHERE UPPER(usn) = UPPER(?)", (resolved_college, usn))

            # 1. Authoritative Server-Side Pricing Evaluation
            pricing = calculate_current_price(
                event_id=event_id,
                quantity=qty,
                ticket_type=ticket_type,
                booking_date=booking_date,
                conn=conn
            )

            total_amount = pricing["total_amount"]
            order_id = f"UPI-ORD-{uuid.uuid4().hex[:10].upper()}"
            now_dt = datetime.now()
            now_str = now_dt.strftime("%Y-%m-%d %H:%M:%S")
            expires_at = (now_dt + timedelta(minutes=PAYMENT_TIMEOUT_MINUTES)).strftime("%Y-%m-%d %H:%M:%S")

            # 2. Build Locked Dynamic UPI URI
            upi_intent_uri = generate_locked_upi_uri(
                order_id=order_id,
                amount=total_amount,
                event_title=pricing["event_title"],
                ticket_type=ticket_type,
                quantity=quantity
            )

            # 3. Generate Locked Dynamic QR Code Image (Base64 PNG Data URI)
            qr_data_uri = generate_qr_data_uri(upi_intent_uri)

            # 4. Gateway Handshake Simulation
            gateway_data = simulate_gateway_handshake(
                order_id=order_id,
                amount=total_amount,
                event_id=event_id,
                usn=usn,
                ticket_type=ticket_type,
                quantity=quantity
            )

            # 5. Persist UPI Order in database
            cursor.execute("""
            INSERT INTO upi_orders (
                order_id, event_id, usn, ticket_type, quantity, unit_price,
                subtotal, discount_amount, total_amount, currency, upi_intent_uri,
                qr_data_uri, gateway, payment_status, id_doc_id, id_doc_type, college, member_doc_ids_json, created_at, expires_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'INR', ?, ?, ?, 'PENDING', ?, ?, ?, ?, ?, ?)
            """, (
                order_id, event_id, usn, ticket_type, qty, pricing["unit_price"],
                pricing["subtotal"], pricing["group_discount_amount"], total_amount,
                upi_intent_uri, qr_data_uri, gateway_data["gateway_provider"],
                verified_doc_id, verified_doc_type, resolved_college, json.dumps(stored_member_doc_ids), now_str, expires_at
            ))

            # Also log in legacy payments table for analytics synchronization
            cursor.execute("""
            INSERT INTO payments (
                payment_id, event_id, usn, upi_id, upi_ref_id, base_amount,
                discount_amount, final_amount, pricing_model_applied,
                pricing_breakdown_json, payment_status, payment_gateway, payment_timestamp
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'PENDING', 'UPI_DYNAMIC_QR', ?)
            """, (
                f"PAY-{order_id[-8:]}", event_id, usn, DEFAULT_MERCHANT_VPA, order_id,
                pricing["subtotal"], pricing["group_discount_amount"], total_amount,
                pricing["tier_applied"], json.dumps(pricing), now_str
            ))

            conn.commit()

            return {
                "success": True,
                "order_id": order_id,
                "event_id": event_id,
                "event_title": pricing["event_title"],
                "usn": usn,
                "ticket_type": ticket_type,
                "quantity": quantity,
                "pricing": pricing,
                "total_amount": total_amount,
                "currency": "INR",
                "merchant_vpa": DEFAULT_MERCHANT_VPA,
                "payee_vpa": DEFAULT_MERCHANT_VPA,
                "payee_name": DEFAULT_PAYEE_NAME,
                "upi_intent_uri": upi_intent_uri,
                "qr_data_uri": qr_data_uri,
                "timeout_seconds": PAYMENT_TIMEOUT_MINUTES * 60,
                "expires_at": expires_at,
                "gateway_handshake": gateway_data
            }
        finally:
            conn.close()


def verify_and_fulfill_upi_payment(
    order_id: str,
    utr_number: Optional[str] = None,
    simulate_success: bool = True,
    expected_usn: Optional[str] = None,
    is_admin_or_faculty: bool = False
) -> Dict[str, Any]:
    """
    Step 2 of UPI Handshake:
    - Verifies requester ownership, 5-minute expiration window, payment outcome, and capacity.
    - Marks payment as 'SUCCESS' (or 'FAILED' when declined/expired).
    - Provisions official registrations & generates digital QR ticket passes.
    """
    with REGISTRATION_LOCK:
        conn = get_connection()
        cursor = conn.cursor()

        try:
            cursor.execute("SELECT * FROM upi_orders WHERE order_id = ?", (order_id,))
            order_row = cursor.fetchone()
            if not order_row:
                raise ValueError(f"UPI Order '{order_id}' not found.")

            order = dict(order_row)
            if expected_usn and not is_admin_or_faculty and order["usn"] != expected_usn:
                raise PermissionError("Unauthorized: You can only verify your own UPI payment orders.")

            if order["payment_status"] == "SUCCESS":
                # Already fulfilled, return existing registration info
                cursor.execute("SELECT * FROM registrations WHERE usn = ? AND event_id = ?", (order["usn"], order["event_id"]))
                reg = cursor.fetchone()
                return {
                    "success": True,
                    "message": "Payment already confirmed and verified.",
                    "order_id": order_id,
                    "reg_id": reg["reg_id"] if reg else None,
                    "payment_status": "SUCCESS"
                }

            if order["payment_status"] == "FAILED":
                raise ValueError("This UPI order has already failed or expired. Please create a new order.")

            expires_at_str = (order.get("expires_at") or "").strip()
            if expires_at_str:
                try:
                    exp_dt = datetime.strptime(expires_at_str[:19], "%Y-%m-%d %H:%M:%S")
                except ValueError:
                    exp_dt = None
                if exp_dt is not None and datetime.now() > exp_dt:
                    cursor.execute("UPDATE upi_orders SET payment_status = 'FAILED' WHERE order_id = ?", (order_id,))
                    cursor.execute("UPDATE payments SET payment_status = 'Failed' WHERE upi_ref_id = ? OR payment_id LIKE ?", (order_id, f"%{order_id[-8:]}%"))
                    conn.commit()
                    raise PaymentTimeoutError("Time Limit Exceeded: The 5-minute UPI payment window has expired. Please start a new booking.")

            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            if not simulate_success:
                cursor.execute("UPDATE upi_orders SET payment_status = 'FAILED', completed_at = ? WHERE order_id = ?", (now_str, order_id))
                cursor.execute("UPDATE payments SET payment_status = 'Failed', payment_timestamp = ? WHERE upi_ref_id = ? OR payment_id LIKE ?", (now_str, order_id, f"%{order_id[-8:]}%"))
                conn.commit()
                raise ValueError("UPI transaction was declined or failed verification.")

            event_id = order["event_id"]
            quantity = max(1, int(order.get("quantity", 1)))
            usn = order["usn"]
            cursor.execute("SELECT * FROM events WHERE event_id = ?", (event_id,))
            evt_check = cursor.fetchone()
            if not evt_check:
                raise ValueError(f"Event '{event_id}' no longer exists.")
            validate_user_ticket_quantity(cursor, dict(evt_check), usn, quantity)

            utr_final = utr_number or f"UPI-UTR-{uuid.uuid4().hex[:12].upper()}"

            # 1. Update UPI Order Status
            cursor.execute("""
            UPDATE upi_orders
            SET payment_status = 'SUCCESS', utr_number = ?, completed_at = ?
            WHERE order_id = ?
            """, (utr_final, now_str, order_id))

            # Update legacy payments table
            cursor.execute("""
            UPDATE payments
            SET payment_status = 'Success', upi_ref_id = ?, payment_timestamp = ?
            WHERE upi_ref_id = ? OR payment_id LIKE ?
            """, (utr_final, now_str, order_id, f"%{order_id[-8:]}%"))

            # 2. Issue Registrations & Secure Digital QR Ticket Passes (1 per attendee)
            total_amount = float(order["total_amount"])
            unit_allocated_amount = round(total_amount / quantity, 2)
            order_doc_id = order.get("id_doc_id")
            order_doc_type = order.get("id_doc_type")
            order_college = order.get("college") or ""
            try:
                raw_member_ids = json.loads(order.get("member_doc_ids_json") or "[]")
            except Exception:
                raw_member_ids = []

            doc_meta_map: Dict[str, Dict[str, Any]] = {}
            all_lookup_ids = [did for did in ([order_doc_id] + list(raw_member_ids or [])) if did]
            if all_lookup_ids:
                placeholders = ",".join("?" for _ in all_lookup_ids)
                cursor.execute(f"SELECT doc_id, doc_type FROM id_documents WHERE doc_id IN ({placeholders})", all_lookup_ids)
                for dr in cursor.fetchall():
                    doc_meta_map[dr["doc_id"]] = {"doc_id": dr["doc_id"], "doc_type": dr["doc_type"]}

            issued_registrations = []
            for idx in range(quantity):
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

                cursor.execute("""
                INSERT INTO registrations (
                    reg_id, event_id, usn, registered_at, qr_token, attended,
                    payment_status, amount_paid, id_doc_id, id_doc_type, college
                ) VALUES (?, ?, ?, ?, ?, 0, 'Success', ?, ?, ?, ?)
                """, (cur_reg_id, event_id, usn, now_str, cur_qr_token, unit_allocated_amount, ticket_doc_id, ticket_doc_type, order_college))
                sync_registration_to_joined_by(cursor, cur_reg_id, event_id, usn, now_str)

                issued_registrations.append({
                    "reg_id": cur_reg_id,
                    "event_id": event_id,
                    "event_title": order.get("event_title", "Campus Event"),
                    "qr_token": cur_qr_token,
                    "qr_data_uri": cur_qr_data_uri,
                    "id_doc_id": ticket_doc_id,
                    "id_doc_type": ticket_doc_type,
                })

            primary_reg = issued_registrations[0]
            reg_id = primary_reg["reg_id"]
            qr_token = primary_reg["qr_token"]
            qr_data_uri = primary_reg["qr_data_uri"]

            # Increment registered_count on event
            cursor.execute("UPDATE events SET registered_count = registered_count + ? WHERE event_id = ?", (quantity, event_id))

            # Query event for notification & confirmation email
            cursor.execute("SELECT * FROM events WHERE event_id = ?", (event_id,))
            evt = cursor.fetchone()
            evt_info = dict(evt) if evt else {"event_id": event_id, "title": "Campus Event"}
            event_title = evt_info.get("title") or "Campus Event"

            # Update event titles in issued registrations
            for r in issued_registrations:
                r["event_title"] = event_title

            # Dispatch confirmation email to registrant's registered email
            confirmation_email = send_registration_confirmation_email(
                cursor=cursor,
                usn=usn,
                event_info=evt_info,
                issued_registrations=issued_registrations,
                total_amount=total_amount,
                utr_number=utr_final,
            )

            # Dispatch student notification
            send_notification(
                cursor, conn, usn,
                title=f"UPI Payment Confirmed: {event_title}",
                message=f"Received payment of ₹{total_amount:.2f} for {quantity} ticket(s) via UPI (UTR: {utr_final}). Passes are active in your wallet.",
                notif_type="ticket_confirmation"
            )

            conn.commit()

            return {
                "success": True,
                "payment_status": "SUCCESS",
                "message": f"UPI Payment of ₹{total_amount:.2f} verified successfully!",
                "order_id": order_id,
                "utr_number": utr_final,
                "reg_id": reg_id,
                "registrations": issued_registrations,
                "event_title": event_title,
                "amount_paid": total_amount,
                "ticket_type": order["ticket_type"],
                "quantity": quantity,
                "qr_token": qr_token,
                "qr_data_uri": qr_data_uri,
                "completed_at": now_str,
                "confirmation_email": confirmation_email,
            }
        finally:
            conn.close()
