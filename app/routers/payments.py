
import hashlib
import hmac
import json
import os
import time
import math

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.core.database import get_db
from app.models.order import Order
from app.models.payment_event import PaymentEvent

router = APIRouter(
    prefix="/payments",
    tags=["Payments"]
)

WEBHOOK_SECRET = os.getenv(
    "PAYMENT_WEBHOOK_SECRET",
    "whsec_aiopen_r2_test"
)

TIMESTAMP_TOLERANCE = 300


@router.post("/webhook")
async def payment_webhook(
    request: Request,
    x_signature: str = Header(..., alias="X-Signature"),
    db: Session = Depends(get_db)
):
    # Read the original request body
    raw_body = await request.body()

    # VERIFY SIGNATURE FORMAT
    try:
        parts = dict(
            item.strip().split("=", 1)
            for item in x_signature.split(",")
        )

        timestamp = parts["t"]
        received_signature = parts["v1"]

        timestamp_int = int(timestamp)

        if not received_signature:
            raise ValueError()

    except (ValueError, KeyError):
        raise HTTPException(
            status_code=400,
            detail="Invalid signature format"
        )

    # VERIFY TIMESTAMP
    if abs(int(time.time()) - timestamp_int) > TIMESTAMP_TOLERANCE:
        raise HTTPException(
            status_code=400,
            detail="Webhook timestamp expired"
        )

    # VERIFY HMAC-SHA256 SIGNATURE
    try:
        body_text = raw_body.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(
            status_code=400,
            detail="Invalid request body encoding"
        )

    signed_payload = timestamp + "." + body_text

    expected_signature = hmac.new(
        WEBHOOK_SECRET.encode("utf-8"),
        signed_payload.encode("utf-8"),
        hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(
        expected_signature,
        received_signature
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid webhook signature"
        )

    # PARSE WEBHOOK BODY
    try:
        payload = json.loads(raw_body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise HTTPException(
            status_code=400,
            detail="Invalid JSON body"
        )

    if not isinstance(payload, dict):
        raise HTTPException(
            status_code=400,
            detail="Webhook body must be a JSON object"
        )

    if payload.get("type") != "payment.succeeded":
        raise HTTPException(
            status_code=400,
            detail="Unsupported payment event"
        )

    # VALIDATE EVENT ID
    event_id = payload.get("id")

    if (
        not isinstance(event_id, str)
        or not event_id.strip()
        or len(event_id) > 150
    ):
        raise HTTPException(
            status_code=400,
            detail="Valid payment event ID is required"
        )

    data = payload.get("data")

    if not isinstance(data, dict):
        raise HTTPException(
            status_code=400,
            detail="Invalid payment data"
        )

    order_id = data.get("order_id")
    amount = data.get("amount")

    if order_id is None or amount is None:
        raise HTTPException(
            status_code=400,
            detail="Order ID and amount are required"
        )

    # VALIDATE PAYMENT DETAILS
    try:
        if isinstance(order_id, bool):
            raise ValueError()

        order_id = int(order_id)

        if isinstance(amount, bool):
            raise ValueError()

        amount = float(amount)

        if not math.isfinite(amount) or amount <= 0:
            raise ValueError()

    except (ValueError, TypeError, OverflowError):
        raise HTTPException(
            status_code=400,
            detail="Invalid payment details"
        )

    # CHECK DUPLICATE PAYMENT EVENT
    existing_event = db.query(PaymentEvent).filter(
        PaymentEvent.event_id == event_id
    ).first()

    if existing_event:
        return {
            "message": "Payment event already processed",
            "order_id": existing_event.order_id,
            "status": "DUPLICATE"
        }

    # FIND ORDER
    order = db.query(Order).filter(
        Order.id == order_id
    ).with_for_update().first()

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    if order.payment_status == "SUCCEEDED":
        raise HTTPException(
            status_code=409,
            detail="Order already has a successful payment"
        )

    if order.payment_status != "PENDING":
        raise HTTPException(
            status_code=409,
            detail="Payment cannot be processed"
        )

    # VERIFY PAYMENT AMOUNT
    if abs(order.total_amount - amount) > 0.01:
        raise HTTPException(
            status_code=400,
            detail="Payment amount does not match order total"
        )

    # SAVE PAYMENT EVENT AND UPDATE ORDER
    payment_event = PaymentEvent(
        event_id=event_id,
        order_id=order.id,
        event_type="payment.succeeded"
    )

    order.payment_status = "SUCCEEDED"
    order.payment_reference = event_id

    db.add(payment_event)

    try:
        db.commit()

    except IntegrityError:
        db.rollback()

        existing_event = db.query(PaymentEvent).filter(
            PaymentEvent.event_id == event_id
        ).first()

        if existing_event:
            return {
                "message": "Payment event already processed",
                "order_id": existing_event.order_id,
                "status": "DUPLICATE"
            }

        raise HTTPException(
            status_code=409,
            detail="Payment could not be processed"
        )

    return {
        "message": "Payment successful",
        "order_id": order.id,
        "payment_status": order.payment_status,
        "event_id": event_id
    }
