
import secrets

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(
    prefix="/eval",
    tags=["Evaluation"]
)


class NearLocation(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


class ActorRequest(BaseModel):
    riders: int = Field(ge=0, le=500)
    restaurants: int = Field(ge=0, le=100)
    customers: int = Field(ge=0, le=500)
    near: NearLocation
    rider_capacity: int = Field(default=2, ge=1, le=10)


@router.post("/actors")
def create_test_actors(data: ActorRequest):

    return {
        "riders": [
            {
                "id": f"test-rider-{i + 1}",
                "token": secrets.token_urlsafe(32),
                "capacity": data.rider_capacity
            }
            for i in range(data.riders)
        ],

        "restaurants": [
            {
                "id": f"test-restaurant-{i + 1}",
                "token": secrets.token_urlsafe(32)
            }
            for i in range(data.restaurants)
        ],

        "customers": [
            {
                "id": f"test-customer-{i + 1}",
                "token": secrets.token_urlsafe(32)
            }
            for i in range(data.customers)
        ]
    }
