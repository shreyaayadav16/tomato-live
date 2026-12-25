
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.core.database import get_db
from app.core.auth import require_api_roles
from app.models.offer import Offer
from app.models.rider import Rider
from app.models.order import Order
from app.models.dispatch import Dispatch

router = APIRouter(
    prefix="/riders",
    tags=["Rider Offers"]
)


def utc_datetime(value):
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


# GET OFFERS FOR A RIDER
@router.get("/{rider_id}/offers")
def get_rider_offers(
    rider_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_api_roles("rider", "admin")
    )
):
    rider = db.query(Rider).filter(
        Rider.id == rider_id
    ).first()

    if not rider:
        raise HTTPException(
            status_code=404,
            detail="Rider not found"
        )

    now = datetime.now(timezone.utc)

    offers = db.query(Offer).filter(
        Offer.rider_id == rider_id,
        Offer.status == "PENDING",
        Offer.expires_at > now
    ).all()

    return {
        "offers": [
            {
                "offer_id": offer.id,
                "order_id": offer.order_id
            }
            for offer in offers
        ]
    }


# ACCEPT AN ORDER OFFER
@router.post("/{rider_id}/offers/{offer_id}/accept")
def accept_offer(
    rider_id: int,
    offer_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_api_roles("rider", "admin")
    )
):
    now = datetime.now(timezone.utc)

    offer = db.query(Offer).filter(
        Offer.id == offer_id,
        Offer.rider_id == rider_id
    ).first()

    if not offer:
        raise HTTPException(
            status_code=404,
            detail="Offer not found"
        )

    if (
        offer.status != "PENDING"
        or utc_datetime(offer.expires_at) <= now
    ):
        raise HTTPException(
            status_code=409,
            detail="Offer has expired or already been processed"
        )

    order = db.query(Order).filter(
        Order.id == offer.order_id
    ).first()

    if not order or order.status != "READY":
        raise HTTPException(
            status_code=409,
            detail="Order is no longer available"
        )

    if order.payment_status != "SUCCEEDED":
        raise HTTPException(
            status_code=409,
            detail="Order payment is not completed"
        )

    rider = db.query(Rider).filter(
        Rider.id == rider_id
    ).first()

    if not rider or not rider.is_online:
        raise HTTPException(
            status_code=409,
            detail="Rider is not online"
        )

    active_dispatches = db.query(Dispatch).filter(
        Dispatch.rider_id == rider_id,
        Dispatch.status.in_([
            "ASSIGNED",
            "ACCEPTED",
            "PICKED_UP"
        ])
    ).count()

    if active_dispatches >= rider.capacity:
        raise HTTPException(
            status_code=409,
            detail="Rider capacity reached"
        )

    # Atomically claim this offer.
    claimed = db.query(Offer).filter(
        Offer.id == offer_id,
        Offer.status == "PENDING",
        Offer.expires_at > now
    ).update(
        {
            "status": "ACCEPTED",
            "responded_at": now
        },
        synchronize_session=False
    )

    if claimed != 1:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Offer was already processed"
        )

    dispatch = Dispatch(
        order_id=order.id,
        rider_id=rider_id,
        status="ACCEPTED"
    )

    order.status = "ACCEPTED"

    db.add(dispatch)

    try:
        db.commit()
        db.refresh(dispatch)

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Order has already been assigned"
        )

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Could not process offer"
        )

    return {
        "message": "Offer accepted successfully",
        "offer_id": offer_id,
        "dispatch_id": dispatch.id,
        "order_id": order.id,
        "rider_id": rider_id,
        "status": "ACCEPTED"
    }
