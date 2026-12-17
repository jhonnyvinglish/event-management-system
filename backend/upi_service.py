"""
Legacy UPI Simulation Notice Module (Retired)

Replaced by genuine Razorpay Standard Checkout integration in `backend/razorpay_service.py`.
Simulated payment confirmation is permanently disabled to prevent unverified ticket issuance.
"""

from .razorpay_service import PAYMENT_TIMEOUT_MINUTES, PaymentTimeoutError  # noqa: F401


def create_upi_payment_order(*args, **kwargs):
    raise ValueError(
        "Simulated UPI flow has been retired. Use /api/payments/razorpay/create-order instead."
    )


def verify_and_fulfill_upi_payment(*args, **kwargs):
    raise ValueError(
        "Simulated UPI verification is disabled. Payments must be verified via /api/payments/razorpay/verify."
    )
