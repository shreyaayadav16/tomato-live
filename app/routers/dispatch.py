
import math

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel

from app.core.database import get_db
from app.core.auth import require_api_roles
from app.models.order import Order
from app.models.rider import Rider
from app.models.dispatch import Dispatch

from app.services.dispatch_service import create_next_offer


router = APIRouter(
    prefix="/dispatch",
    tags=["Dispatch"]
)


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


# CREATE OFFER FOR NEAREST AVAILABLE RIDER
@router.post("/{order_id}")
def assign_rider(
    order_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_api_roles("restaurant", "admin")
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

    if order.status != "READY":
        raise HTTPException(
            status_code=400,
            detail="Order must be READY before dispatch"
        )

    if order.payment_status != "SUCCEEDED":
        raise HTTPException(
            status_code=400,
            detail="Order payment must be completed first"
        )

    result = create_next_offer(db, order_id)

    if not result:
        raise HTTPException(
            status_code=404,
            detail="No eligible rider available or order already assigned"
        )

    return {
        "message": "Delivery offer created successfully",
        **result,
        "status": "PENDING"
    }


# GET DISPATCH DETAILS BY ORDER ID
@router.get("/{order_id}")
def get_dispatch(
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
    dispatch = db.query(Dispatch).filter(
        Dispatch.order_id == order_id
    ).first()

    if not dispatch:
        raise HTTPException(
            status_code=404,
            detail="Dispatch not found"
        )

    rider = db.query(Rider).filter(
        Rider.id == dispatch.rider_id
    ).first()

    return {
        "dispatch_id": dispatch.id,
        "order_id": dispatch.order_id,
        "rider_id": dispatch.rider_id,
        "rider_name": rider.name if rider else None,
        "status": dispatch.status,
        "assigned_at": dispatch.assigned_at
    }


# RIDER REQUEST SCHEMA
class DispatchAccept(BaseModel):
    rider_id: int


# ACCEPT DISPATCH (LEGACY ENDPOINT)
@router.put("/{dispatch_id}/accept")
def accept_dispatch(
    dispatch_id: int,
    data: DispatchAccept,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_api_roles("rider", "admin")
    )
):
    dispatch = db.query(Dispatch).filter(
        Dispatch.id == dispatch_id
    ).first()

    if not dispatch:
        raise HTTPException(
            status_code=404,
            detail="Dispatch not found"
        )

    if dispatch.rider_id != data.rider_id:
        raise HTTPException(
            status_code=403,
            detail="This dispatch belongs to another rider"
        )

    updated = db.query(Dispatch).filter(
        Dispatch.id == dispatch_id,
        Dispatch.status == "ASSIGNED"
    ).update(
        {"status": "ACCEPTED"},
        synchronize_session=False
    )

    if updated == 0:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Dispatch already accepted or processed"
        )

    db.commit()

    return {
        "message": "Dispatch accepted successfully",
        "dispatch_id": dispatch_id,
        "rider_id": data.rider_id,
        "status": "ACCEPTED"
    }


# REJECT DISPATCH (LEGACY ENDPOINT)
@router.put("/{dispatch_id}/reject")
def reject_dispatch(
    dispatch_id: int,
    data: DispatchAccept,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_api_roles("rider", "admin")
    )
):
    dispatch = db.query(Dispatch).filter(
        Dispatch.id == dispatch_id
    ).first()

    if not dispatch:
        raise HTTPException(
            status_code=404,
            detail="Dispatch not found"
        )

    if dispatch.rider_id != data.rider_id:
        raise HTTPException(
            status_code=403,
            detail="This dispatch belongs to another rider"
        )

    updated = db.query(Dispatch).filter(
        Dispatch.id == dispatch_id,
        Dispatch.status == "ASSIGNED"
    ).update(
        {"status": "REJECTED"},
        synchronize_session=False
    )

    if updated == 0:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Only assigned dispatches can be rejected"
        )

    db.commit()

    return {
        "message": "Dispatch rejected successfully",
        "dispatch_id": dispatch_id,
        "rider_id": data.rider_id,
        "status": "REJECTED"
    }


# PICKUP ORDER
@router.put("/{dispatch_id}/pickup")
def pickup_dispatch(
    dispatch_id: int,
    data: DispatchAccept,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_api_roles("rider", "admin")
    )
):
    dispatch = db.query(Dispatch).filter(
        Dispatch.id == dispatch_id
    ).first()

    if not dispatch:
        raise HTTPException(
            status_code=404,
            detail="Dispatch not found"
        )

    if dispatch.rider_id != data.rider_id:
        raise HTTPException(
            status_code=403,
            detail="This dispatch belongs to another rider"
        )

    if dispatch.status != "ACCEPTED":
        raise HTTPException(
            status_code=409,
            detail="Only accepted dispatches can be picked up"
        )

    order = db.query(Order).filter(
        Order.id == dispatch.order_id
    ).first()

    if not order or order.status != "ACCEPTED":
        raise HTTPException(
            status_code=409,
            detail="Order must be ACCEPTED before pickup"
        )

    dispatch.status = "PICKED_UP"
    order.status = "PICKED_UP"

    db.commit()
    db.refresh(dispatch)

    return {
        "message": "Order picked up successfully",
        "dispatch_id": dispatch.id,
        "order_id": order.id,
        "status": dispatch.status
    }


# DELIVER ORDER
@router.put("/{dispatch_id}/deliver")
def deliver_dispatch(
    dispatch_id: int,
    data: DispatchAccept,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_api_roles("rider", "admin")
    )
):
    dispatch = db.query(Dispatch).filter(
        Dispatch.id == dispatch_id
    ).first()

    if not dispatch:
        raise HTTPException(
            status_code=404,
            detail="Dispatch not found"
        )

    if dispatch.rider_id != data.rider_id:
        raise HTTPException(
            status_code=403,
            detail="This dispatch belongs to another rider"
        )

    if dispatch.status != "PICKED_UP":
        raise HTTPException(
            status_code=409,
            detail="Order must be picked up before delivery"
        )

    order = db.query(Order).filter(
        Order.id == dispatch.order_id
    ).first()

    if not order or order.status != "PICKED_UP":
        raise HTTPException(
            status_code=409,
            detail="Order must be PICKED_UP before delivery"
        )

    dispatch.status = "DELIVERED"
    order.status = "DELIVERED"

    db.commit()
    db.refresh(dispatch)

    return {
        "message": "Order delivered successfully",
        "dispatch_id": dispatch.id,
        "order_id": order.id,
        "rider_id": dispatch.rider_id,
        "status": dispatch.status
    }


# GET ALL DISPATCHES
@router.get("/")
def get_all_dispatches(
    db: Session = Depends(get_db),
    current_user=Depends(
        require_api_roles("admin", "restaurant")
    )
):
    dispatches = db.query(Dispatch).all()

    return [
        {
            "dispatch_id": dispatch.id,
            "order_id": dispatch.order_id,
            "rider_id": dispatch.rider_id,
            "status": dispatch.status,
            "assigned_at": dispatch.assigned_at
        }
        for dispatch in dispatches
    ]
