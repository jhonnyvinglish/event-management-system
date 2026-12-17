"""
Standard Event Pricing Module
KLS VDIT Event Management System - Department of CSE (AI & ML)

Computes fixed server-side ticket totals directly from each event's base entry fee
with no dynamic pricing tiers or bulk/group discount rules.

Uses Decimal for all monetary calculations to avoid floating-point precision errors.
"""

from datetime import datetime
from typing import Optional, Dict, Any, Union
from decimal import Decimal, ROUND_HALF_UP
from pydantic import BaseModel, Field, ConfigDict

from .database import get_connection


class PriceCalculationRequest(BaseModel):
    """Input schema for server-side pass price calculation."""
    event_id: str = Field(..., alias="eventId")
    quantity: int = Field(default=1, ge=1, le=500)
    ticket_type: str = Field(default="Standard", alias="ticketType")
    booking_date: Optional[str] = Field(default=None, alias="bookingDate")

    model_config = ConfigDict(populate_by_name=True)


def parse_iso_datetime(dt_val: Optional[Union[datetime, str]]) -> datetime:
    """Parse a date string or datetime into a timezone-naive local datetime object."""
    if dt_val is None:
        return datetime.now()
    if isinstance(dt_val, datetime):
        return dt_val.astimezone().replace(tzinfo=None) if dt_val.tzinfo is not None else dt_val
    dt_str = str(dt_val).strip()
    if not dt_str:
        return datetime.now()

    for fmt in (
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%dT%H:%M",
        "%Y-%m-%dT%H:%M:%S.%f",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M:%S.%f",
        "%Y-%m-%d",
    ):
        try:
            return datetime.strptime(dt_str, fmt)
        except ValueError:
            continue
    try:
        parsed = datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
        if parsed.tzinfo is not None:
            parsed = parsed.astimezone().replace(tzinfo=None)
        return parsed
    except Exception:
        return datetime.now()


def calculate_current_price(
    event_id: str,
    quantity: int = 1,
    ticket_type: str = "Standard",
    booking_date: Optional[Union[datetime, str]] = None,
    conn=None
) -> Dict[str, Any]:
    """Compute fixed ticket totals from the event's standard fee without dynamic tiers or bulk discounts."""
    quantity = max(1, int(quantity))
    booking_time = parse_iso_datetime(booking_date)
    booking_date_iso = booking_time.isoformat()

    should_close = False
    if conn is None:
        conn = get_connection()
        should_close = True

    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM events WHERE event_id = ?", (event_id,))
        event_row = cursor.fetchone()
        if not event_row:
            raise ValueError(f"Event with ID '{event_id}' not found.")

        event = dict(event_row)
        # Use Decimal for all monetary calculations to avoid floating-point precision errors
        fee = event.get("fee", 0) or event.get("base_price", 0) or 0
        # Defensive check: ensure fee/base_price is not negative (should be validated at create/update)
        if fee < 0:
            fee = 0
        unit_price = Decimal(str(fee)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        subtotal = (unit_price * quantity).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        total_amount = max(Decimal('0'), subtotal)

        if total_amount == 0:
            summary_text = f"Free Event Admission ({quantity} ticket{'s' if quantity > 1 else ''})"
        else:
            summary_text = (
                f"Standard Entry Fee: ₹{unit_price:.2f} × {quantity} ticket{'s' if quantity > 1 else ''} "
                f"= ₹{total_amount:.2f} Total"
            )

        return {
            "success": True,
            "event_id": event_id,
            "event_title": event.get("title", "Campus Event"),
            "category": event.get("category", "General"),
            "quantity": quantity,
            "ticket_type": "Standard",
            "tier_applied": "Standard",
            "booking_date": booking_date_iso,
            "base_event_fee": float(unit_price),
            "unit_price": float(unit_price),
            "subtotal": float(subtotal),
            "min_group_size": 1,
            "group_discount_applied": False,
            "group_discount_pct": 0.0,
            "group_discount_amount": 0.0,
            "total_amount": float(total_amount),
            "currency": "INR",
            "is_free": total_amount == 0,
            "rule_id": None,
            "rule_name": "Standard Entry Fee",
            "breakdown_summary": summary_text
        }
    finally:
        if should_close:
            conn.close()


def calculateCurrentPrice(
    eventId: str,
    quantity: int = 1,
    ticketType: str = "Standard",
    bookingDate: Optional[Union[datetime, str]] = None,
    conn=None
) -> Dict[str, Any]:
    """CamelCase wrapper for fixed server-side ticket price calculation."""
    return calculate_current_price(
        event_id=eventId,
        quantity=quantity,
        ticket_type=ticketType,
        booking_date=bookingDate,
        conn=conn
    )
