
from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    DateTime,
    UniqueConstraint
)
from sqlalchemy.sql import func

from app.core.database import Base


class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)

    customer_name = Column(String(100), nullable=False)
    restaurant_name = Column(String(100), nullable=False)

    total_amount = Column(Float, nullable=False)

    # Restaurant GPS location
    restaurant_latitude = Column(Float, nullable=True)
    restaurant_longitude = Column(Float, nullable=True)

    # Customer delivery GPS location
    customer_latitude = Column(Float, nullable=True)
    customer_longitude = Column(Float, nullable=True)

    status = Column(
        String(30),
        default="PLACED",
        nullable=False
    )

    payment_status = Column(
        String(30),
        default="PENDING",
        nullable=False
    )

    payment_reference = Column(
        String(100),
        nullable=True,
        unique=True
    )

    idempotency_key = Column(
        String(100),
        nullable=True
    )

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    __table_args__ = (
        UniqueConstraint(
            "idempotency_key",
            name="unique_order_idempotency_key"
        ),
    )
