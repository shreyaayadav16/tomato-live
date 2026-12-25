
import math
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models.order import Order
from app.models.rider import Rider
from app.models.dispatch import Dispatch
from app.models.offer import Offer


# Configuration
OFFER_TIMEOUT_SECONDS = 30
RIDER_OFFLINE_SECONDS = 60
MAX_DISPATCH_RADIUS_KM = 5


# Calculate distance between two GPS locations
def calculate_distance(lat1, lon1, lat2, lon2):
    earth_radius = 6371

    lat1 = math.radians(lat1)
    lon1 = math.radians(lon1)
    lat2 = math.radians(lat2)
    lon2 = math.radians(lon2)

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1)
        * math.cos(lat2)
        * math.sin(dlon / 2) ** 2
    )

    c = 2 * math.atan2(
        math.sqrt(a),
        math.sqrt(1 - a)
    )

    return earth_radius * c


# Create an offer for the nearest eligible rider
def create_next_offer(db: Session, order_id: int):

    now = datetime.now(timezone.utc)

    # Find order
    order = db.query(Order).filter(
        Order.id == order_id
    ).first()

    if not order or order.status != "READY":
        return None

    # Check restaurant GPS coordinates
    if (
        order.restaurant_latitude is None
        or order.restaurant_longitude is None
    ):
        return None

    # Check if order is already assigned
    existing_dispatch = db.query(Dispatch).filter(
        Dispatch.order_id == order_id
    ).first()

    if existing_dispatch:
        return None

    # Prevent multiple active offers for the same order
    active_offer = db.query(Offer).filter(
        Offer.order_id == order_id,
        Offer.status == "PENDING",
        Offer.expires_at > now
    ).first()

    if active_offer:
        return None

    # Get riders who already received an offer
    previous_rider_ids = [
        row[0]
        for row in db.query(Offer.rider_id).filter(
            Offer.order_id == order_id
        ).all()
    ]

    # Find online riders with GPS locations
    riders = db.query(Rider).filter(
        Rider.is_online.is_(True),
        Rider.latitude.isnot(None),
        Rider.longitude.isnot(None),
        Rider.last_location_at.isnot(None)
    ).all()

    candidates = []

    for rider in riders:

        location_time = rider.last_location_at

        if location_time.tzinfo is None:
            location_time = location_time.replace(
                tzinfo=timezone.utc
            )

        # Ignore stale rider locations
        if (
            now - location_time
        ).total_seconds() > RIDER_OFFLINE_SECONDS:
            continue

        # Do not offer the same order to the same rider again
        if rider.id in previous_rider_ids:
            continue

        # Count active deliveries
        active_dispatches = db.query(Dispatch).filter(
            Dispatch.rider_id == rider.id,
            Dispatch.status.in_([
                "ASSIGNED",
                "ACCEPTED",
                "PICKED_UP"
            ])
        ).count()

        # Count active pending offers
        pending_offers = db.query(Offer).filter(
            Offer.rider_id == rider.id,
            Offer.status == "PENDING",
            Offer.expires_at > now
        ).count()

        # Check rider capacity
        if (
            active_dispatches + pending_offers
        ) >= rider.capacity:
            continue

        # Calculate distance
        distance = calculate_distance(
            order.restaurant_latitude,
            order.restaurant_longitude,
            rider.latitude,
            rider.longitude
        )

        # Only consider riders within 5 km
        if distance <= MAX_DISPATCH_RADIUS_KM:
            candidates.append((distance, rider))

    # No eligible riders found
    if not candidates:
        return None

    # Select nearest rider
    distance, nearest_rider = min(
        candidates,
        key=lambda item: item[0]
    )

    # Create 30-second offer
    offer = Offer(
        order_id=order_id,
        rider_id=nearest_rider.id,
        status="PENDING",
        expires_at=now + timedelta(
            seconds=OFFER_TIMEOUT_SECONDS
        )
    )

    db.add(offer)
    db.commit()
    db.refresh(offer)

    return {
        "offer_id": offer.id,
        "order_id": order_id,
        "rider_id": nearest_rider.id,
        "distance_km": round(distance, 2),
        "expires_at": offer.expires_at
    }
