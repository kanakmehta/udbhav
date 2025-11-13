import sqlite3
from werkzeug.security import generate_password_hash

conn = sqlite3.connect('admin.db')
c = conn.cursor()

# Add password_hash column if it doesn't exist
try:
    c.execute("ALTER TABLE admins ADD COLUMN password_hash TEXT")
except sqlite3.OperationalError:
    pass  # column already exists

admin_user = "superadmin"
admin_pass = generate_password_hash("Admin123!")  # choose a strong password
c.execute("INSERT OR IGNORE INTO admins (username, password_hash) VALUES (?,?)",
          (admin_user, admin_pass))

conn.commit()
conn.close()
print("Admin added successfully!")
