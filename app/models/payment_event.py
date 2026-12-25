
from sqlalchemy import (
    Column,
    Integer,
    String,
    DateTime,
    UniqueConstraint
)
from sqlalchemy.sql import func

from app.core.database import Base


class PaymentEvent(Base):
    __tablename__ = "payment_events"

    id = Column(
        Integer,
        primary_key=True,
        index=True
    )

    event_id = Column(
        String(150),
        nullable=False,
        unique=True
    )

    order_id = Column(
        Integer,
        nullable=False
    )

    event_type = Column(
        String(50),
        nullable=False
    )

    processed_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    __table_args__ = (
        UniqueConstraint(
            "event_id",
            name="unique_payment_event_id"
        ),
    )
