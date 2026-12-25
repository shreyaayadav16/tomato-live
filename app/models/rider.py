
from sqlalchemy import (
    Column,
    Integer,
    String,
    Float,
    Boolean,
    DateTime
)
from sqlalchemy.sql import func

from app.core.database import Base


class Rider(Base):
    __tablename__ = "riders"

    id = Column(Integer, primary_key=True, index=True)

    name = Column(String(100), nullable=False)
    phone = Column(String(15), unique=True, nullable=False)

    is_online = Column(Boolean, default=False, nullable=False)

    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)

    last_location_at = Column(DateTime(timezone=True), nullable=True)

    # Maximum number of active deliveries
    capacity = Column(Integer, default=2, nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )
