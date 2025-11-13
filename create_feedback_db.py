import sqlite3

# Connect to the feedback database (will create if it doesn't exist)
conn = sqlite3.connect("feedback.db")
cur = conn.cursor()

# Create the feedback table if it doesn't exist
cur.execute("""
CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    username TEXT,
    district TEXT,
    rating INTEGER,
    text TEXT,
    sentiment TEXT,
    sentiment_score REAL,
    date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
""")

# Optional: check if the 'date' column exists and add it if missing
try:
    cur.execute("ALTER TABLE feedback ADD COLUMN date TIMESTAMP DEFAULT CURRENT_TIMESTAMP")
    print("Column 'date' added successfully!")
except sqlite3.OperationalError:
    print("Column 'date' already exists, no changes made.")

conn.commit()
conn.close()

print("Feedback database is ready.")
