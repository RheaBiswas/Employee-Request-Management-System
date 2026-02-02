from flask import Flask, render_template, request, redirect, session, flash
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import os, uuid
# APP CONFIG
app = Flask(__name__)
app.secret_key = "supersecretkey"
DATABASE = "LoginData.db"
UPLOAD_FOLDER = "static/uploads"
ALLOWED_EXTENSIONS = {"pdf", "png", "jpg", "jpeg", "docx"}
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
# DATABASE CONNECTION
def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn
def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
# LOGIN
@app.route("/")
def login():
    return render_template("login.html")
@app.route("/logic_validation", methods=["POST"])
def logic_validation():
    employee_id = request.form["employee_id"]
    password = request.form["password"]
    db = get_db()
    user = db.execute(
        "SELECT * FROM users WHERE employee_id = ?",
        (employee_id,)
    ).fetchone()
    if user and check_password_hash(user["password"], password):
        session["user_id"] = user["id"]
        session["role"] = user["role"]
        session["group"] = user["group_name"]
        return redirect("/admin" if user["role"] == "admin" else "/dashboard")
    flash("Invalid Employee ID or Password", "error")
    return redirect("/")
# SIGNUP
@app.route("/signUp")
def signup():
    return render_template("signup.html")
@app.route("/add_user", methods=["POST"])
def add_user():
    if request.form["password"] != request.form["confirm_password"]:
        flash("Passwords do not match", "error")
        return redirect("/signUp")
    try:
        db = get_db()
        db.execute("""
            INSERT INTO users
            (employee_id, first_name, last_name, password, role, group_name)
            VALUES (?, ?, ?, ?, 'user', ?)
        """, (
            request.form["employee_id"],
            request.form["first_name"],
            request.form["last_name"],
            generate_password_hash(request.form["password"]),
            request.form["group_name"]
        ))
        db.commit()
        flash("Account created successfully", "success")
        return redirect("/")
    except sqlite3.IntegrityError:
        flash("Employee ID already exists", "error")
        return redirect("/signUp")
# USER DASHBOARD
@app.route("/dashboard")
def dashboard():
    if "user_id" not in session:
        return redirect("/")
    db = get_db()
    user = db.execute(
        "SELECT * FROM users WHERE id = ?",
        (session["user_id"],)
    ).fetchone()
    if user["role"] == "admin":
        return redirect("/admin")
    # 🔥 CORRECT VISIBILITY LOGIC
    requests_data = db.execute("""
        SELECT r.*, u.first_name, u.last_name, u.group_name
        FROM requests r
        JOIN users u ON r.user_id = u.id
        WHERE r.visibility = 'all'
           OR (r.visibility = 'group' AND u.group_name = ?)
           OR (r.visibility = 'admin' AND r.user_id = ?)
        ORDER BY r.created_at DESC
    """, (session["group"], session["user_id"])).fetchall()
    comments = db.execute("""
        SELECT c.*, u.first_name, u.last_name
        FROM comments c
        JOIN users u ON c.user_id = u.id
        ORDER BY c.created_at ASC
    """).fetchall()
    return render_template(
        "dashboard.html",
        user=user,
        requests=requests_data,
        comments=comments
    )
# CREATE REQUEST
@app.route("/create_request", methods=["POST"])
def create_request():
    if "user_id" not in session:
        return redirect("/")
    file_path = None
    file = request.files.get("file")
    if file and file.filename:
        if not allowed_file(file.filename):
            flash("Invalid file type", "error")
            return redirect("/dashboard")

        filename = secure_filename(file.filename)
        unique_name = f"{uuid.uuid4()}_{filename}"
        file_path = f"uploads/{unique_name}"
        file.save(os.path.join("static", file_path))
    db = get_db()
    db.execute("""
        INSERT INTO requests
        (user_id, title, description, file_path, visibility)
        VALUES (?, ?, ?, ?, ?)
    """, (
        session["user_id"],
        request.form["title"],
        request.form.get("description"),
        file_path,
        request.form["visibility"]
    ))
    db.commit()
    flash("Request submitted successfully", "success")
    return redirect("/dashboard")
# ADD COMMENT
@app.route("/add_comment/<int:request_id>", methods=["POST"])
def add_comment(request_id):
    if "user_id" not in session:
        return redirect("/")
    db = get_db()
    db.execute("""
        INSERT INTO comments (request_id, user_id, comment)
        VALUES (?, ?, ?)
    """, (request_id, session["user_id"], request.form["comment"]))
    db.commit()
    return redirect(request.referrer)
# ADMIN DASHBOARD
@app.route("/admin")
def admin():
    if "user_id" not in session or session.get("role") != "admin":
        return redirect("/")
    db = get_db()
    requests_data = db.execute("""
        SELECT r.*, u.first_name, u.last_name, u.group_name
        FROM requests r
        JOIN users u ON r.user_id = u.id
        ORDER BY r.created_at DESC
    """).fetchall()
    stats = db.execute("""
        SELECT
            COUNT(*) AS total,
            SUM(status = 'open') AS open_count,
            SUM(status = 'closed') AS closed_count
        FROM requests
    """).fetchone()
    return render_template(
        "admin.html",
        requests=requests_data,
        stats=stats
    )
# RESOLVE REQUEST (ADMIN)
@app.route("/resolve_request/<int:request_id>", methods=["POST"])
def resolve_request(request_id):
    if "user_id" not in session or session.get("role") != "admin":
        return redirect("/")
    db = get_db()
    db.execute(
        "UPDATE requests SET status = 'closed' WHERE id = ?",
        (request_id,)
    )
    db.commit()
    flash("Request resolved", "success")
    return redirect("/admin")
# DELETE REQUEST (ADMIN)
@app.route("/delete_request/<int:request_id>", methods=["POST"])
def delete_request(request_id):
    if "user_id" not in session or session.get("role") != "admin":
        return redirect("/")
    db = get_db()
    db.execute("DELETE FROM requests WHERE id = ?", (request_id,))
    db.commit()

    flash("Request deleted", "success")
    return redirect("/admin")
# LOGOUT
@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")
# RUN APP
if __name__ == "__main__":
    app.run(debug=True)
