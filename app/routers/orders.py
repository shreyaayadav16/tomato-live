
import asyncio
import json
import math

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Header
)
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from pydantic import BaseModel, Field

from app.core.database import get_db, SessionLocal
from app.core.auth import require_api_roles
from app.models.order import Order
from app.models.dispatch import Dispatch
from app.models.rider import Rider

router = APIRouter(
    prefix="/orders",
    tags=["Orders"]
)


class OrderCreate(BaseModel):
    customer_name: str
    restaurant_name: str
    total_amount: float = Field(gt=0)

    restaurant_latitude: float = Field(ge=-90, le=90)
    restaurant_longitude: float = Field(ge=-180, le=180)

    customer_latitude: float | None = Field(
        default=None,
        ge=-90,
        le=90
    )
    customer_longitude: float | None = Field(
        default=None,
        ge=-180,
        le=180
    )


class OrderStatusUpdate(BaseModel):
    new_status: str


class OrderLocationUpdate(BaseModel):
    restaurant_latitude: float = Field(ge=-90, le=90)
    restaurant_longitude: float = Field(ge=-180, le=180)


def calculate_distance(lat1, lon1, lat2, lon2):
    """Calculate distance between two GPS points in kilometres."""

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


def calculate_eta(rider, order):
    """Estimate travel time using a simple average-speed assumption."""

    if (
        rider.latitude is None
        or rider.longitude is None
        or order.customer_latitude is None
        or order.customer_longitude is None
    ):
        return None

    distance = calculate_distance(
        rider.latitude,
        rider.longitude,
        order.customer_latitude,
        order.customer_longitude
    )

    # Assumed average travel speed: 25 km/hour.
    average_speed = 25

    eta = math.ceil(
        (distance / average_speed) * 60
    )

    return max(1, eta)


def order_response(order):
    return {
        "id": order.id,
        "order_id": order.id,
        "customer_name": order.customer_name,
        "restaurant_name": order.restaurant_name,
        "status": order.status,
        "total": order.total_amount,
        "total_amount": order.total_amount,
        "payment_status": order.payment_status,
        "restaurant_latitude": order.restaurant_latitude,
        "restaurant_longitude": order.restaurant_longitude,
        "customer_latitude": order.customer_latitude,
        "customer_longitude": order.customer_longitude
    }


# CREATE ORDER
@router.post("/")
def create_order(
    order: OrderCreate,
    idempotency_key: str = Header(
        ...,
        alias="Idempotency-Key",
        min_length=1,
        max_length=100
    ),
    db: Session = Depends(get_db),
    current_user=Depends(
        require_api_roles("customer", "admin")
    )
):
    existing = db.query(Order).filter(
        Order.idempotency_key == idempotency_key
    ).first()

    if existing:
        return order_response(existing)

    new_order = Order(
        customer_name=order.customer_name,
        restaurant_name=order.restaurant_name,
        total_amount=order.total_amount,
        restaurant_latitude=order.restaurant_latitude,
        restaurant_longitude=order.restaurant_longitude,
        customer_latitude=order.customer_latitude,
        customer_longitude=order.customer_longitude,
        idempotency_key=idempotency_key,
        payment_status="PENDING",
        status="PLACED"
    )

    try:
        db.add(new_order)
        db.commit()
        db.refresh(new_order)

    except IntegrityError:
        db.rollback()

        existing = db.query(Order).filter(
            Order.idempotency_key == idempotency_key
        ).first()

        if existing:
            return order_response(existing)

        raise HTTPException(
            status_code=409,
            detail="Could not create order"
        )

    return order_response(new_order)


# GET ALL ORDERS
@router.get("/")
def get_orders(
    db: Session = Depends(get_db),
    current_user=Depends(
        require_api_roles("admin", "restaurant")
    )
):
    return [
        order_response(order)
        for order in db.query(Order).all()
    ]


# GET SINGLE ORDER
@router.get("/{order_id}")
def get_order(
    order_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_api_roles(
            "customer",
            "restaurant",
            "rider",
            "admin"
        )
    )
):
    order = db.query(Order).filter(
        Order.id == order_id
    ).first()

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    return order_response(order)


# LIVE ORDER TRACKING - SERVER SENT EVENTS
@router.get("/{order_id}/track")
async def track_order(
    order_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_api_roles(
            "customer",
            "restaurant",
            "rider",
            "admin"
        )
    )
):
    order = db.query(Order).filter(
        Order.id == order_id
    ).first()

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    async def tracking_stream():

        while True:
            stream_db = SessionLocal()

            try:
                order = stream_db.query(Order).filter(
                    Order.id == order_id
                ).first()

                if not order:
                    break

                dispatch = stream_db.query(Dispatch).filter(
                    Dispatch.order_id == order_id
                ).first()

                rider_data = None
                eta_minutes = None

                if dispatch:
                    rider = stream_db.query(Rider).filter(
                        Rider.id == dispatch.rider_id
                    ).first()

                    if rider:
                        eta_minutes = calculate_eta(
                            rider,
                            order
                        )

                        rider_data = {
                            "rider_id": rider.id,
                            "rider_name": rider.name,
                            "latitude": rider.latitude,
                            "longitude": rider.longitude,
                            "last_location_at": rider.last_location_at,
                            "is_online": rider.is_online,
                            "dispatch_status": dispatch.status
                        }

                tracking_data = {
                    "order_id": order.id,
                    "order_status": order.status,
                    "payment_status": order.payment_status,
                    "customer_latitude": order.customer_latitude,
                    "customer_longitude": order.customer_longitude,
                    "rider": rider_data,
                    "eta_minutes": eta_minutes,
                    "eta_message": (
                        f"Estimated delivery in {eta_minutes} minutes"
                        if eta_minutes is not None
                        else "Waiting for rider or customer GPS location."
                    )
                }

                yield (
                    "event: tracking\n"
                    f"data: {json.dumps(tracking_data, default=str)}\n\n"
                )

                if order.status in ["DELIVERED", "CANCELLED"]:
                    break

            finally:
                stream_db.close()

            await asyncio.sleep(3)

    return StreamingResponse(
        tracking_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )


# CHALLENGE ORDER STATE MACHINE
@router.post("/{order_id}/status")
def update_order_status(
    order_id: int,
    status_update: OrderStatusUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_api_roles(
            "restaurant",
            "rider",
            "admin"
        )
    )
):
    order = db.query(Order).filter(
        Order.id == order_id
    ).first()

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    allowed_transitions = {
        "PLACED": ["ACCEPTED", "CANCELLED"],
        "ACCEPTED": ["READY", "CANCELLED"],
        "READY": ["PICKED_UP"],
        "PICKED_UP": ["DELIVERED"],
        "DELIVERED": [],
        "CANCELLED": []
    }

    new_status = status_update.new_status.upper()

    if new_status not in allowed_transitions.get(order.status, []):
        raise HTTPException(
            status_code=400,
            detail="Invalid order status transition"
        )

    if new_status in ["ACCEPTED", "READY", "CANCELLED"]:
        if current_user.role not in ["restaurant", "admin"]:
            raise HTTPException(
                status_code=403,
                detail="Only restaurant or admin can perform this action"
            )

    if new_status in ["PICKED_UP", "DELIVERED"]:
        if current_user.role not in ["rider", "admin"]:
            raise HTTPException(
                status_code=403,
                detail="Only rider or admin can perform this action"
            )

    if new_status == "ACCEPTED" and order.payment_status != "SUCCEEDED":
        raise HTTPException(
            status_code=402,
            detail="Payment must succeed before order acceptance"
        )

    order.status = new_status

    db.commit()
    db.refresh(order)

    return {
        "message": "Order status updated successfully",
        **order_response(order)
    }


# LEGACY FRONTEND STATUS ROUTE
@router.put("/{order_id}/status")
def update_legacy_order_status(
    order_id: int,
    status_update: OrderStatusUpdate,
    db: Session = Depends(get_db)
):
    order = db.query(Order).filter(
        Order.id == order_id
    ).first()

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    legacy_transitions = {
        "PLACED": ["CONFIRMED"],
        "CONFIRMED": ["PREPARING"],
        "PREPARING": ["READY"],
        "READY": ["PICKED_UP"],
        "PICKED_UP": ["DELIVERED"],
        "DELIVERED": []
    }

    new_status = status_update.new_status.upper()

    if new_status not in legacy_transitions.get(order.status, []):
        raise HTTPException(
            status_code=400,
            detail="Invalid order status transition"
        )

    order.status = new_status

    db.commit()
    db.refresh(order)

    return {
        "message": "Order status updated successfully",
        "order_id": order.id,
        "status": order.status
    }


# UPDATE RESTAURANT GPS LOCATION
@router.put("/{order_id}/location")
def update_order_location(
    order_id: int,
    location: OrderLocationUpdate,
    db: Session = Depends(get_db)
):
    order = db.query(Order).filter(
        Order.id == order_id
    ).first()

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    order.restaurant_latitude = location.restaurant_latitude
    order.restaurant_longitude = location.restaurant_longitude

    db.commit()
    db.refresh(order)

    return {
        "message": "Restaurant location updated successfully",
        "order_id": order.id,
        "latitude": order.restaurant_latitude,
        "longitude": order.restaurant_longitude
    }
