
import sqlite3

connection = sqlite3.connect("tomato_live.db")
cursor = connection.cursor()

cursor.execute("PRAGMA table_info(riders)")
columns = [column[1] for column in cursor.fetchall()]

if "capacity" not in columns:
    cursor.execute("""
        ALTER TABLE riders
        ADD COLUMN capacity INTEGER NOT NULL DEFAULT 2
    """)
    print("Added capacity column successfully!")
else:
    print("Capacity column already exists.")

connection.commit()
connection.close()

print("Rider database migration completed!")

