
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field

from app.core.database import get_db
from app.core.auth import require_api_roles
from app.models.rider import Rider
from app.models.user import User

router = APIRouter(
    prefix="/riders",
    tags=["Riders"]
)


class RiderCreate(BaseModel):
    name: str
    phone: str
    capacity: int = Field(default=2, ge=1, le=10)


class RiderUpdate(BaseModel):
    name: str
    phone: str
    capacity: int = Field(default=2, ge=1, le=10)


class RiderLocation(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class RiderAccountLink(BaseModel):
    user_id: int = Field(gt=0)


def rider_response(rider):
    return {
        "id": rider.id,
        "name": rider.name,
        "phone": rider.phone,
        "is_online": rider.is_online,
        "latitude": rider.latitude,
        "longitude": rider.longitude,
        "last_location_at": rider.last_location_at,
        "capacity": rider.capacity
    }


# CREATE RIDER
@router.post("/")
def create_rider(
    data: RiderCreate,
    db: Session = Depends(get_db),
    current_user=Depends(require_api_roles("admin"))
):
    existing = db.query(Rider).filter(
        Rider.phone == data.phone
    ).first()

    if existing:
        raise HTTPException(
            status_code=400,
            detail="Phone number already registered"
        )

    rider = Rider(
        name=data.name,
        phone=data.phone,
        capacity=data.capacity,
        is_online=False
    )

    db.add(rider)
    db.commit()
    db.refresh(rider)

    return {
        "message": "Rider created successfully",
        "rider": rider_response(rider)
    }


# LINK RIDER LOGIN ACCOUNT
@router.put("/{rider_id}/link-account")
def link_rider_account(
    rider_id: int,
    data: RiderAccountLink,
    db: Session = Depends(get_db),
    current_user=Depends(require_api_roles("admin"))
):
    rider = db.query(Rider).filter(
        Rider.id == rider_id
    ).first()

    if not rider:
        raise HTTPException(
            status_code=404,
            detail="Rider not found"
        )

    user = db.query(User).filter(
        User.id == data.user_id
    ).first()

    if not user:
        raise HTTPException(
            status_code=404,
            detail="User account not found"
        )

    if user.role != "rider":
        raise HTTPException(
            status_code=400,
            detail="Only rider accounts can be linked"
        )

    if user.rider_id is not None:
        raise HTTPException(
            status_code=409,
            detail="This account is already linked to a rider"
        )

    existing_link = db.query(User).filter(
        User.rider_id == rider_id
    ).first()

    if existing_link:
        raise HTTPException(
            status_code=409,
            detail="This rider already has a linked account"
        )

    user.rider_id = rider_id

    db.commit()
    db.refresh(user)

    return {
        "message": "Rider account linked successfully",
        "user_id": user.id,
        "rider_id": rider.id
    }


# GET ALL RIDERS
@router.get("/")
def get_riders(
    db: Session = Depends(get_db),
    current_user=Depends(
        require_api_roles("admin", "restaurant")
    )
):
    return [
        rider_response(rider)
        for rider in db.query(Rider).all()
    ]


# GET RIDER BY ID
@router.get("/{rider_id}")
def get_rider(
    rider_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_api_roles("admin", "restaurant", "rider")
    )
):
    if current_user and current_user.role == "rider":
        if current_user.rider_id != rider_id:
            raise HTTPException(
                status_code=403,
                detail="You can only access your own rider account"
            )

    rider = db.query(Rider).filter(
        Rider.id == rider_id
    ).first()

    if not rider:
        raise HTTPException(
            status_code=404,
            detail="Rider not found"
        )

    return rider_response(rider)


# UPDATE RIDER
@router.put("/{rider_id}")
def update_rider(
    rider_id: int,
    data: RiderUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(require_api_roles("admin"))
):
    rider = db.query(Rider).filter(
        Rider.id == rider_id
    ).first()

    if not rider:
        raise HTTPException(
            status_code=404,
            detail="Rider not found"
        )

    duplicate = db.query(Rider).filter(
        Rider.phone == data.phone,
        Rider.id != rider_id
    ).first()

    if duplicate:
        raise HTTPException(
            status_code=400,
            detail="Phone number already registered"
        )

    rider.name = data.name
    rider.phone = data.phone
    rider.capacity = data.capacity

    db.commit()
    db.refresh(rider)

    return {
        "message": "Rider updated successfully",
        "rider": rider_response(rider)
    }


# UPDATE RIDER ONLINE STATUS
@router.put("/{rider_id}/status")
def update_rider_status(
    rider_id: int,
    is_online: bool,
    db: Session = Depends(get_db),
    current_user=Depends(require_api_roles("admin"))
):
    rider = db.query(Rider).filter(
        Rider.id == rider_id
    ).first()

    if not rider:
        raise HTTPException(
            status_code=404,
            detail="Rider not found"
        )

    rider.is_online = is_online

    db.commit()
    db.refresh(rider)

    return {
        "message": "Rider status updated",
        "is_online": rider.is_online
    }


# UPDATE RIDER GPS LOCATION
@router.post("/{rider_id}/location")
def update_rider_location(
    rider_id: int,
    data: RiderLocation,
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

    # Riders can update only their own location.
    if current_user and current_user.role == "rider":

        if current_user.rider_id is None:
            raise HTTPException(
                status_code=403,
                detail="Your account is not linked to a rider"
            )

        if current_user.rider_id != rider_id:
            raise HTTPException(
                status_code=403,
                detail="You can only update your own location"
            )

    now = datetime.now(timezone.utc)

    rider.latitude = data.latitude
    rider.longitude = data.longitude
    rider.last_location_at = now
    rider.is_online = True

    db.commit()
    db.refresh(rider)

    return {
        "message": "Rider location updated successfully",
        "rider_id": rider.id,
        "latitude": rider.latitude,
        "longitude": rider.longitude,
        "is_online": rider.is_online,
        "last_location_at": rider.last_location_at,
        "next_update_seconds": 5
    }


# MARK RIDERS OFFLINE AFTER 60 SECONDS WITHOUT GPS
@router.post("/maintenance/mark-offline")
def mark_inactive_riders_offline(
    db: Session = Depends(get_db),
    current_user=Depends(require_api_roles("admin"))
):
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=60)

    riders = db.query(Rider).filter(
        Rider.is_online.is_(True),
        Rider.last_location_at < cutoff
    ).all()

    for rider in riders:
        rider.is_online = False

    db.commit()

    return {
        "message": "Inactive riders marked offline",
        "updated_count": len(riders)
    }


# DELETE RIDER
@router.delete("/{rider_id}")
def delete_rider(
    rider_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(require_api_roles("admin"))
):
    rider = db.query(Rider).filter(
        Rider.id == rider_id
    ).first()

    if not rider:
        raise HTTPException(
            status_code=404,
            detail="Rider not found"
        )

    db.delete(rider)
    db.commit()

    return {
        "message": "Rider deleted successfully"
    }
