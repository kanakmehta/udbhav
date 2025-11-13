import sqlite3

conn = sqlite3.connect("feedback.db")
cur = conn.cursor()

try:
    cur.execute("ALTER TABLE feedback ADD COLUMN resolved INTEGER DEFAULT 0")
    print("Column 'resolved' added successfully!")
except sqlite3.OperationalError:
    print("Column 'resolved' already exists, no changes made.")

conn.commit()
conn.close()
