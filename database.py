import sqlite3
from werkzeug.security import generate_password_hash
# CONNECT DATABASE
connection = sqlite3.connect("LoginData.db")
cursor = connection.cursor()
# Enable foreign key support
cursor.execute("PRAGMA foreign_keys = ON")

# USERS TABLE

cursor.execute("""
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id TEXT UNIQUE NOT NULL,
    first_name TEXT NOT NULL,
    last_name TEXT NOT NULL,
    password TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('admin', 'user')),
    group_name TEXT NOT NULL
)
""")

# REQUESTS TABLE

cursor.execute("""
CREATE TABLE IF NOT EXISTS requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    description TEXT,
    file_path TEXT,
    visibility TEXT NOT NULL CHECK(visibility IN ('all', 'group', 'admin')),
    status TEXT NOT NULL DEFAULT 'open',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
)
""")

# COMMENTS TABLE

cursor.execute("""
CREATE TABLE IF NOT EXISTS comments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    request_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    comment TEXT NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (request_id) REFERENCES requests(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
)
""")
# INSERT DEFAULT ADMIN

admin_password = generate_password_hash("admin123")

cursor.execute("""
INSERT OR IGNORE INTO users
(employee_id, first_name, last_name, password, role, group_name)
VALUES (?, ?, ?, ?, ?, ?)
""", (
    "ADMIN001",
    "Admin",
    "User",
    admin_password,
    "admin",
    "ALL"
))

# INSERT TEST EMPLOYEE
user_password = generate_password_hash("tester")

cursor.execute("""
INSERT OR IGNORE INTO users
(employee_id, first_name, last_name, password, role, group_name)
VALUES (?, ?, ?, ?, ?, ?)
""", (
    "EMP001",
    "Tester",
    "User",
    user_password,
    "user",
    "IT"
))
# COMMIT & VERIFY
connection.commit()

print("DB SETUP: USERS TABLE:")
print(cursor.execute(
    "SELECT id, employee_id, role, group_name FROM users"
).fetchall())

print("\nDB SETUP: REQUESTS TABLE STRUCTURE:")
print(cursor.execute("PRAGMA table_info(requests)").fetchall())

print("\nDB SETUP: COMMENTS TABLE STRUCTURE:")
print(cursor.execute("PRAGMA table_info(comments)").fetchall())

connection.close()
