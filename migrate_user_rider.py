
from sqlalchemy import text
from app.core.database import engine

with engine.connect() as connection:
    columns = connection.execute(
        text("PRAGMA table_info(users)")
    ).fetchall()

    column_names = [column[1] for column in columns]

    if "rider_id" not in column_names:
        connection.execute(
            text("""
                ALTER TABLE users
                ADD COLUMN rider_id INTEGER REFERENCES riders(id)
            """)
        )
        connection.commit()
        print("User rider_id column added successfully!")
    else:
        print("rider_id column already exists!")
