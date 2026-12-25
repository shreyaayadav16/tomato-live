import sqlite3

connection = sqlite3.connect("tomato_live.db")
cursor = connection.cursor()

cursor.execute("PRAGMA table_info(riders)")
columns = [column[1] for column in cursor.fetchall()]

if "last_location_at" not in columns:
    cursor.execute(
        "ALTER TABLE riders ADD COLUMN last_location_at DATETIME"
    )
    print("Added last_location_at column successfully!")
else:
    print("last_location_at column already exists.")

connection.commit()
connection.close()

print("Database migration completed!")