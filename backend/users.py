"""
users.py - User accounts for The Racing Desk.

Stores accounts in a SQLite database (data/racing_desk.db).
Passwords are never stored as typed: only a secure hash is saved.
"""

import re
import sqlite3
import time
from pathlib import Path

from werkzeug.security import generate_password_hash, check_password_hash

import plans

ROOT = Path(__file__).resolve().parent.parent
DB_FILE = ROOT / "data" / "racing_desk.db"

USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_]{3,30}$")
MIN_PASSWORD_LENGTH = 8


def get_db():
    connection = sqlite3.connect(DB_FILE)
    connection.row_factory = sqlite3.Row      # lets us use row["username"]
    return connection


def init_db():
    """Create the users table the first time the app runs."""
    with get_db() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                username      TEXT    NOT NULL UNIQUE COLLATE NOCASE,
                display_name  TEXT    NOT NULL,
                password_hash TEXT    NOT NULL,
                created_at    TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Accounts made before plans existed get a plan column (and start on Free)
        columns = [row["name"] for row in db.execute("PRAGMA table_info(users)")]
        if "plan" not in columns:
            db.execute(f"ALTER TABLE users ADD COLUMN plan TEXT NOT NULL DEFAULT '{plans.DEFAULT_PLAN}'")


def create_user(username, display_name, password):
    """
    Make a new account.
    Returns (user, None) on success or (None, "error message").
    """
    username = (username or "").strip()
    display_name = (display_name or "").strip() or username
    password = password or ""

    if not USERNAME_PATTERN.match(username):
        return None, "Usernames are 3–30 characters: letters, numbers and _ only."
    if len(display_name) > 40:
        return None, "Please keep your name under 40 characters."
    if len(password) < MIN_PASSWORD_LENGTH:
        return None, f"Passwords need at least {MIN_PASSWORD_LENGTH} characters."
    if len(password) > 200:
        return None, "That password is too long."

    try:
        with get_db() as db:
            cursor = db.execute(
                "INSERT INTO users (username, display_name, password_hash) VALUES (?, ?, ?)",
                (username, display_name, generate_password_hash(password))
            )
            user_id = cursor.lastrowid
    except sqlite3.IntegrityError:
        return None, "That username is taken. Try another."

    return get_user(user_id), None


def check_login(username, password):
    """Return the user if the username and password match, otherwise None."""
    with get_db() as db:
        row = db.execute(
            "SELECT * FROM users WHERE username = ?", ((username or "").strip(),)
        ).fetchone()

    if row and check_password_hash(row["password_hash"], password or ""):
        return public(row)
    return None


def get_user(user_id):
    with get_db() as db:
        row = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    return public(row) if row else None


def public(row):
    """The safe parts of a user to send to the browser (never the password hash)."""
    plan = row["plan"] if row["plan"] in plans.PLANS else plans.DEFAULT_PLAN
    return {"id": row["id"], "username": row["username"],
            "display_name": row["display_name"], "plan": plan}


def set_plan(user_id, plan_id):
    """Move a user to another plan. DEMO: no payment is involved."""
    if plan_id not in plans.PLANS:
        raise ValueError(f"Unknown plan: {plan_id}")
    with get_db() as db:
        db.execute("UPDATE users SET plan = ? WHERE id = ?", (plan_id, user_id))


# ---------------------------------------------------------------
# Slow down password guessing: after 5 wrong tries from one
# address, wait 5 minutes.
# ---------------------------------------------------------------

MAX_FAILED = 5
LOCKOUT_SECONDS = 300
_failed = {}


def is_locked_out(address):
    attempts = [t for t in _failed.get(address, []) if time.time() - t < LOCKOUT_SECONDS]
    _failed[address] = attempts
    return len(attempts) >= MAX_FAILED


def record_failure(address):
    _failed.setdefault(address, []).append(time.time())


def clear_failures(address):
    _failed.pop(address, None)


# ---------------------------------------------------------------
# Slow down account spam: at most 3 new accounts per hour
# from one address.
# ---------------------------------------------------------------

MAX_SIGNUPS = 3
SIGNUP_WINDOW_SECONDS = 3600
_signups = {}


def too_many_signups(address):
    recent = [t for t in _signups.get(address, []) if time.time() - t < SIGNUP_WINDOW_SECONDS]
    _signups[address] = recent
    return len(recent) >= MAX_SIGNUPS


def record_signup(address):
    _signups.setdefault(address, []).append(time.time())
