
import sqlite3

connection = sqlite3.connect("tomato_live.db")
cursor = connection.cursor()

cursor.execute("PRAGMA table_info(dispatches)")
columns = [column[1] for column in cursor.fetchall()]

new_columns = {
    "expires_at": "DATETIME",
    "responded_at": "DATETIME"
}

for column_name, column_type in new_columns.items():
    if column_name not in columns:
        cursor.execute(
            f"ALTER TABLE dispatches ADD COLUMN {column_name} {column_type}"
        )
        print(f"Added {column_name} successfully!")
    else:
        print(f"{column_name} already exists.")

connection.commit()
connection.close()

print("Dispatch migration completed!")
