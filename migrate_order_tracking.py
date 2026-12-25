
from sqlalchemy import text

from app.core.database import engine

with engine.connect() as connection:

    columns = [
        "customer_latitude",
        "customer_longitude"
    ]

    for column in columns:
        connection.execute(
            text(
                f"ALTER TABLE orders ADD COLUMN {column} FLOAT"
            )
        )

    connection.commit()

print("Order tracking columns added successfully!")
