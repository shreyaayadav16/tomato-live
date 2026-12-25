
import sqlite3

connection = sqlite3.connect("tomato_live.db")
cursor = connection.cursor()

cursor.execute("PRAGMA table_info(orders)")
columns = [column[1] for column in cursor.fetchall()]

new_columns = {
    "payment_status": "VARCHAR(30) DEFAULT 'PENDING'",
    "payment_reference": "VARCHAR(100)",
    "idempotency_key": "VARCHAR(100)"
}

for column_name, column_type in new_columns.items():
    if column_name not in columns:
        cursor.execute(
            f"ALTER TABLE orders ADD COLUMN {column_name} {column_type}"
        )
        print(f"Added {column_name}")
    else:
        print(f"{column_name} already exists")

cursor.execute("""
    CREATE UNIQUE INDEX IF NOT EXISTS
    unique_order_idempotency_key
    ON orders(idempotency_key)
""")

cursor.execute("""
    CREATE UNIQUE INDEX IF NOT EXISTS
    unique_payment_reference
    ON orders(payment_reference)
""")

connection.commit()
connection.close()

print("Order database migration completed!")
