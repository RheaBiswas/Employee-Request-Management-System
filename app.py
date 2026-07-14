from flask import Flask, render_template, request, redirect, session, flash, g, send_from_directory
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import os, uuid, shutil

# APP CONFIG
app = Flask(__name__)
app.secret_key = "supersecretkey"

DATABASE = "LoginData.db"
# Vercel compatibility: copy database to writable /tmp directory
if os.environ.get("VERCEL"):
    DATABASE_TMP = "/tmp/LoginData.db"
    if not os.path.exists(DATABASE_TMP):
        try:
            shutil.copyfile("LoginData.db", DATABASE_TMP)
        except Exception as e:
            print(f"Error copying DB to /tmp: {e}")
    DATABASE = DATABASE_TMP

UPLOAD_FOLDER = "/tmp/uploads" if os.environ.get("VERCEL") else "static/uploads"
ALLOWED_EXTENSIONS = {"pdf", "png", "jpg", "jpeg", "docx"}
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
# DATABASE CONNECTION
def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
    return db

@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
# LOGIN
@app.route("/")
def login():
    if "user_id" in session:
        return redirect("/admin" if session.get("role") == "admin" else "/dashboard")
    return render_template("login.html")
@app.route("/logic_validation", methods=["POST"])
def logic_validation():
    employee_id = request.form.get("employee_id", "").strip()
    password = request.form.get("password", "")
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
    if "user_id" in session:
        return redirect("/admin" if session.get("role") == "admin" else "/dashboard")
    return render_template("signup.html")
@app.route("/add_user", methods=["POST"])
def add_user():
    employee_id = request.form.get("employee_id", "").strip()
    first_name = request.form.get("first_name", "").strip()
    last_name = request.form.get("last_name", "").strip()
    group_name = request.form.get("group_name", "").strip()
    password = request.form.get("password", "")
    confirm_password = request.form.get("confirm_password", "")

    if not employee_id or not first_name or not last_name or not group_name or not password:
        flash("All fields are required", "error")
        return redirect("/signUp")

    if password != confirm_password:
        flash("Passwords do not match", "error")
        return redirect("/signUp")
    try:
        db = get_db()
        db.execute("""
            INSERT INTO users
            (employee_id, first_name, last_name, password, role, group_name)
            VALUES (?, ?, ?, ?, 'user', ?)
        """, (
            employee_id,
            first_name,
            last_name,
            generate_password_hash(password),
            group_name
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
    
    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip()
    visibility = request.form.get("visibility", "").strip()
    
    if not title or not visibility:
        flash("Title and visibility are required fields.", "error")
        return redirect("/dashboard")

    file_path = None
    file = request.files.get("file")
    if file and file.filename:
        if not allowed_file(file.filename):
            flash("Invalid file type", "error")
            return redirect("/dashboard")

        filename = secure_filename(file.filename)
        unique_name = f"{uuid.uuid4()}_{filename}"
        file_path = f"uploads/{unique_name}"
        file.save(os.path.join(UPLOAD_FOLDER, unique_name))
    db = get_db()
    db.execute("""
        INSERT INTO requests
        (user_id, title, description, file_path, visibility)
        VALUES (?, ?, ?, ?, ?)
    """, (
        session["user_id"],
        title,
        description,
        file_path,
        visibility
    ))
    db.commit()
    flash("Request submitted successfully", "success")
    return redirect("/dashboard")
# ADD COMMENT
@app.route("/add_comment/<int:request_id>", methods=["POST"])
def add_comment(request_id):
    if "user_id" not in session:
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return {"error": "Unauthorized"}, 401
        return redirect("/")
        
    comment_text = request.form.get("comment", "").strip()
    if not comment_text:
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return {"error": "Comment content is required"}, 400
        return redirect(request.referrer or "/dashboard")

    db = get_db()
    db.execute("""
        INSERT INTO comments (request_id, user_id, comment)
        VALUES (?, ?, ?)
    """, (request_id, session["user_id"], comment_text))
    db.commit()

    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        user = db.execute("SELECT first_name, last_name, role FROM users WHERE id = ?", (session["user_id"],)).fetchone()
        return {
            "success": True,
            "first_name": user["first_name"],
            "last_name": user["last_name"],
            "role": user["role"],
            "comment": comment_text,
            "created_at": "Just now"
        }

    return redirect(request.referrer or "/dashboard")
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
            COALESCE(SUM(status = 'open'), 0) AS open_count,
            COALESCE(SUM(status = 'closed'), 0) AS closed_count
        FROM requests
    """).fetchone()
    comments = db.execute("""
        SELECT c.*, u.first_name, u.last_name, u.role
        FROM comments c
        JOIN users u ON c.user_id = u.id
        ORDER BY c.created_at ASC
    """).fetchall()
    return render_template(
        "admin.html",
        requests=requests_data,
        stats=stats,
        comments=comments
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
# SERVE UPLOADS (Vercel Support)
@app.route("/static/uploads/<path:filename>")
def serve_uploads(filename):
    return send_from_directory(UPLOAD_FOLDER, filename)
# FAVICON ROUTE
@app.route("/favicon.ico")
@app.route("/favicon.png")
def favicon():
    return send_from_directory(os.path.join(app.root_path, "static"), "loginLogo.png", mimetype="image/png")
# RUN APP
if __name__ == "__main__":
    app.run(debug=True)
