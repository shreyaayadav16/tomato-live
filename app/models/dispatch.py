
from sqlalchemy import (
    Column,
    Integer,
    String,
    DateTime,
    ForeignKey,
    UniqueConstraint
)
from sqlalchemy.sql import func

from app.core.database import Base


class Dispatch(Base):
    __tablename__ = "dispatches"

    id = Column(Integer, primary_key=True, index=True)

    order_id = Column(
        Integer,
        ForeignKey("orders.id"),
        nullable=False
    )

    rider_id = Column(
        Integer,
        ForeignKey("riders.id"),
        nullable=False
    )

    status = Column(
        String(30),
        default="ASSIGNED",
        nullable=False
    )

    assigned_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    # Offer expiry
    expires_at = Column(DateTime(timezone=True), nullable=True)

    # Rider response timestamp
    responded_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        UniqueConstraint(
            "order_id",
            name="unique_order_dispatch"
        ),
    )
