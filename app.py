from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash
from transformers import pipeline
import datetime
import sqlite3

DB_PATH = "app.db"

def get_feedback_data():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT id, user, text, category, district, status, date FROM feedback")
    rows = cursor.fetchall()
    conn.close()
    # Convert to list of dicts for easier Jinja rendering
    return [
        {
            "id": r[0],
            "user": r[1],
            "text": r[2],
            "category": r[3],
            "district": r[4],
            "status": r[5],
            "date": r[6]
        } for r in rows
    ]

def mark_feedback_resolved(feedback_id):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("UPDATE feedback SET status='Resolved' WHERE id=?", (feedback_id,))
    conn.commit()
    conn.close()

# -----------------------------
# Sentiment analysis model
# -----------------------------
from transformers import AutoTokenizer, AutoModelForSequenceClassification, pipeline

tokenizer = AutoTokenizer.from_pretrained("cardiffnlp/twitter-roberta-base-sentiment")
model = AutoModelForSequenceClassification.from_pretrained("cardiffnlp/twitter-roberta-base-sentiment")
sentiment_model = pipeline("sentiment-analysis", model=model, tokenizer=tokenizer)


app = Flask(__name__)
app.secret_key = "supersecretkey"

# -----------------------------
# DATABASE CONNECTION FUNCTIONS
# -----------------------------
def get_user_db():
    conn = sqlite3.connect("user.db")
    conn.execute("""CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL,
                    email TEXT UNIQUE NOT NULL,
                    password TEXT NOT NULL)""")
    return conn

def get_admin_db():
    conn = sqlite3.connect("admin.db")
    conn.execute("""CREATE TABLE IF NOT EXISTS admins (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL,
                    email TEXT UNIQUE NOT NULL,
                    password TEXT NOT NULL)""")
    return conn

def get_feedback_db():
    conn = sqlite3.connect("feedback.db")
    conn.execute("""CREATE TABLE IF NOT EXISTS feedback (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    username TEXT,
                    district TEXT,
                    rating INTEGER,
                    text TEXT,
                    sentiment TEXT,
                    sentiment_score REAL,
                    date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""")
    return conn

from flask import Flask, render_template, request, redirect, url_for, jsonify
# from your_db_module import get_feedback_data, mark_feedback_resolved  # your DB functions

@app.route("/admin_feedback")
def admin_feedback():
    # Fetch all feedback from DB
    all_feedback = get_feedback_data()  # list of dicts with keys: id, user, text, category, district, status, date
    
    # Separate pending and resolved
    pending_feedback = [f for f in all_feedback if f['status'] == 'Pending']
    resolved_feedback = [f for f in all_feedback if f['status'] == 'Resolved']
    
    # Counts
    positive = sum(1 for f in all_feedback if f['category'] == 'positive')
    neutral  = sum(1 for f in all_feedback if f['category'] == 'neutral')
    negative = sum(1 for f in all_feedback if f['category'] == 'negative')
    resolved = len(resolved_feedback)
    
    # Region counts
    region_counts = {}
    for f in all_feedback:
        region_counts[f['district']] = region_counts.get(f['district'], 0) + 1
    
    districts = list(region_counts.keys())
    district_counts = list(region_counts.values())
    
    return render_template(
        "admin_dashboard_feedback.html",
        positive=positive,
        neutral=neutral,
        negative=negative,
        resolved=resolved,
        pending_feedback=pending_feedback,
        resolved_feedback=resolved_feedback,
        districts=districts,
        district_counts=district_counts
    )

@app.route("/mark_resolved", methods=["POST"])
def mark_resolved():
    fb_id = request.form.get("id")
    mark_feedback_resolved(fb_id)  # update status in DB
    return jsonify({"success": True})


# -----------------------------
# WELCOME PAGE
# -----------------------------
@app.route("/")
def welcome_page():
    return render_template("welcome_page.html")

# -----------------------------
# USER REGISTRATION
# -----------------------------
@app.route("/register_user", methods=["GET", "POST"])
def register_user():
    if request.method == "POST":
        username = request.form["username"]
        email = request.form["email"]
        password = generate_password_hash(request.form["password"])

        conn = get_user_db()
        try:
            conn.execute("INSERT INTO users (username, email, password) VALUES (?, ?, ?)",
                         (username, email, password))
            conn.commit()
            flash("Registration successful! Please log in.", "success")
            return redirect(url_for("login_user"))
        except sqlite3.IntegrityError:
            flash("Email already exists!", "danger")
        finally:
            conn.close()
    return render_template("registration_user.html")

# -----------------------------
# USER LOGIN
# -----------------------------
@app.route("/login_user", methods=["GET", "POST"])
def login_user():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        conn = get_user_db()
        cur = conn.cursor()
        cur.execute("SELECT * FROM users WHERE email=?", (email,))
        user = cur.fetchone()
        conn.close()

        if user and check_password_hash(user[3], password):
            session["user_id"] = user[0]
            session["user_name"] = user[1]
            return redirect(url_for("user_dashboard"))
        else:
            flash("Invalid credentials!", "danger")
    return render_template("login_user.html")

# -----------------------------
# USER DASHBOARD + SUBPAGES
# -----------------------------
@app.route("/user_dashboard")
def user_dashboard():
    if "user_id" not in session:
        return redirect(url_for("login_user"))
    return render_template("user_dashboard.html", username=session.get("user_name"))

@app.route("/user/feedback", methods=["GET", "POST"])
def user_feedback():
    if "user_id" not in session:
        flash("Please login first!", "danger")
        return redirect(url_for("login_user"))

    if request.method == "POST":
        feedback_text = request.form.get("feedbackText")
        district = request.form.get("district")
        rating = int(request.form.get("rating", 0)) if request.form.get("rating") else 0
        urgent = request.form.get("urgent", "off") == "on"
        username = session.get("user_name")
        user_id = session.get("user_id")

        if not feedback_text:
            flash("Feedback cannot be empty!", "danger")
            return redirect(url_for("user_feedback"))

        # Sentiment analysis
        result = sentiment_model(feedback_text[:512])[0]
        label_map = {"POSITIVE": "positive", "NEGATIVE": "negative", "NEUTRAL": "neutral"}
        sentiment_label = label_map.get(result['label'].upper(), "neutral")
        sentiment_score = float(result['score'])

        # Save to feedback.db
        conn = get_feedback_db()
        try:
            conn.execute("""
                INSERT INTO feedback (user_id, username, district, rating, text, sentiment, sentiment_score)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (user_id, username, district, rating, feedback_text, sentiment_label, sentiment_score))
            conn.commit()
        finally:
            conn.close()

        flash("Feedback submitted successfully!", "success")
        return redirect(url_for("user_feedback"))

    return render_template("user_dashboard_feedback.html")

# -----------------------------
# USER ANALYSIS (placeholder)
# -----------------------------
@app.route("/user/analysis")
def user_analysis():
    if "user_id" not in session:
        return redirect(url_for("login_user"))
    return render_template("user_dashboard_analysis.html")  # create this template if not exists

# -----------------------------
# USER RATINGS (placeholder)
# -----------------------------
@app.route("/user/ratings")
def user_ratings():
    if "user_id" not in session:
        return redirect(url_for("login_user"))
    return render_template("user_dashboard_ratings.html")  # create this template if not exists

# -----------------------------
# USER TOP COMPLAINTS (placeholder)
# -----------------------------
@app.route("/user/topcomplaints")
def user_topcomplaints():
    if "user_id" not in session:
        return redirect(url_for("login_user"))
    return render_template("user_dashboard_topcomplaints.html")  # create this template if not exists

# -----------------------------
# ADMIN REGISTRATION
# -----------------------------
@app.route("/register_admin", methods=["GET", "POST"])
def register_admin():
    if request.method == "POST":
        username = request.form["username"]
        email = request.form["email"]
        password = generate_password_hash(request.form["password"])

        conn = get_admin_db()
        try:
            conn.execute("INSERT INTO admins (username, email, password) VALUES (?, ?, ?)",
                         (username, email, password))
            conn.commit()
            flash("Admin registered successfully!", "success")
            return redirect(url_for("login_admin"))
        except sqlite3.IntegrityError:
            flash("Admin email already exists!", "danger")
        finally:
            conn.close()
    return render_template("registration_admin.html")

# -----------------------------
# ADMIN LOGIN
# -----------------------------
@app.route("/login_admin", methods=["GET", "POST"])
def login_admin():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        conn = get_admin_db()
        cur = conn.cursor()
        cur.execute("SELECT * FROM admins WHERE email=?", (email,))
        admin = cur.fetchone()
        conn.close()

        if admin and check_password_hash(admin[3], password):
            session["admin_id"] = admin[0]
            session["admin_name"] = admin[1]
            return redirect(url_for("admin_dashboard"))
        else:
            flash("Invalid admin credentials!", "danger")
    return render_template("login_admin.html")

# -----------------------------
# ADMIN DASHBOARD + SUBPAGES
# -----------------------------
@app.route("/admin_dashboard")
def admin_dashboard():
    if "admin_id" not in session:
        return redirect(url_for("login_admin"))
    return render_template("admin_dashboard.html", adminname=session.get("admin_name"))

@app.route("/admin_dashboard_feedback")
def admin_dashboard_feedback():
    if "admin_id" not in session:
        return redirect(url_for("login_admin"))

    conn = sqlite3.connect("feedback.db")
    cur = conn.cursor()

    # ----------------------------
    # Sentiment summary counts
    # ----------------------------
    cur.execute("SELECT sentiment, COUNT(*) FROM feedback GROUP BY sentiment")
    sentiment_data = dict(cur.fetchall())
    positive = sentiment_data.get("positive", 0)
    neutral = sentiment_data.get("neutral", 0)
    negative = sentiment_data.get("negative", 0)

    # ----------------------------
    # District-wise complaint counts
    # ----------------------------
    cur.execute("SELECT district, COUNT(*) FROM feedback GROUP BY district")
    district_data = cur.fetchall()
    districts = [d[0] for d in district_data]
    district_counts = [d[1] for d in district_data]

    # ----------------------------
    # Pending complaints (resolved = 0)
    # ----------------------------
    cur.execute("""
        SELECT id, username, district, text, sentiment, date
        FROM feedback
        WHERE resolved = 0
        ORDER BY date DESC
    """)
    pending_feedback = [
        {
            "id": row[0],
            "user": row[1],
            "district": row[2],
            "text": row[3],
            "category": row[4],
            "date": row[5]
        } 
        for row in cur.fetchall()
    ]

    # ----------------------------
    # Resolved complaints (resolved = 1)
    # ----------------------------
    cur.execute("""
        SELECT id, username, district, text, sentiment, date
        FROM feedback
        WHERE resolved = 1
        ORDER BY date DESC
    """)
    resolved_feedback = [
        {
            "id": row[0],
            "user": row[1],
            "district": row[2],
            "text": row[3],
            "category": row[4],
            "date": row[5]
        } 
        for row in cur.fetchall()
    ]

    conn.close()

    return render_template(
        "admin_dashboard_feedback.html",
        positive=positive,
        neutral=neutral,
        negative=negative,
        districts=districts,
        district_counts=district_counts,
        pending_feedback=pending_feedback,
        resolved_feedback=resolved_feedback
    )



@app.route("/admin_dashboard_analysis")
def admin_dashboard_analysis():
    return render_template("admin_dashboard_analysis.html")

@app.route("/admin_dashboard_peoplerating")
def admin_dashboard_peoplerating():
    return render_template("admin_dashboard_peoplerating.html")

@app.route("/admin_dashboard_commonproblems")
def admin_dashboard_commonproblems():
    return render_template("admin_dashboard_commonproblems.html")


@app.route("/mark_resolved/<int:fid>", methods=["POST"])
def mark_resolved_by_id(fid):
    if "admin_id" not in session:
        return {"status":"fail"}, 403
    conn = sqlite3.connect("feedback.db")
    cur = conn.cursor()
    cur.execute("UPDATE feedback SET resolved=1 WHERE id=?", (fid,))
    conn.commit()
    conn.close()
    return {"status":"ok"}



# -----------------------------
# LOGOUT
# -----------------------------
@app.route("/logout")
def logout():
    session.clear()
    flash("Logged out successfully.", "info")
    return redirect(url_for("welcome_page"))

# -----------------------------
# RUN APP
# -----------------------------
if __name__ == "__main__":
    app.run(debug=True)
