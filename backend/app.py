"""
app.py - The Racing Desk backend.
"""

import hmac
import os
import secrets
from datetime import timedelta
from functools import wraps
from pathlib import Path

from flask import Flask, request, jsonify, send_from_directory, session, redirect
from werkzeug.middleware.proxy_fix import ProxyFix
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"

load_dotenv(ROOT / ".env")

from ami import Ami
import limits
import plans
import racing_data
import users

app = Flask(__name__)

# PRODUCTION=1 in the server's settings (e.g. on Render) turns on the
# extra protection a public site needs. Leave it out on your own computer.
PRODUCTION = os.getenv("PRODUCTION", "").strip().lower() in ("1", "true", "yes")

if PRODUCTION:
    # Render sits in front of the app. This makes request.remote_addr the
    # visitor's real address instead of Render's, so the login lockout
    # blocks the person guessing passwords, not every visitor at once.
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)


# ---------------------------------------------------------------
# LIMITS ON QUESTIONS TO AMI
# ---------------------------------------------------------------

# How long a question can be depends on the user's plan (see plans.py).
# The chat box reads the number from /api/me.

# Ami's replies come back from the browser as conversation history.
# They're never longer than this, so anything bigger has been tampered with.
MAX_REPLY_CHARS = 8000

# Only the most recent messages are sent to Claude, to keep each request small.
MAX_HISTORY_MESSAGES = 30


def check_messages(messages, max_question_chars):
    """
    Make sure the conversation from the browser is the right shape and size.
    The new question must fit the user's plan; earlier ones just mustn't be
    longer than any plan allows (so changing plan doesn't break a chat).
    Returns (messages_to_send, None) or (None, "error message").
    """
    if not isinstance(messages, list) or not messages:
        return None, "Please provide a list of messages."

    for message in messages:
        if not isinstance(message, dict) or message.get("role") not in ("user", "assistant"):
            return None, "Each message needs a role of user or assistant."
        content = message.get("content")
        if not isinstance(content, str) or not content.strip():
            return None, "Messages can't be empty."
        if message["role"] == "user" and len(content) > plans.LONGEST_QUESTION:
            return None, f"Please keep questions to {max_question_chars} characters or fewer."
        if message["role"] == "assistant" and len(content) > MAX_REPLY_CHARS:
            return None, "That conversation looks too long. Please refresh the page and start again."

    if messages[-1]["role"] != "user":
        return None, "The last message should be your question."
    if len(messages[-1]["content"]) > max_question_chars:
        return None, f"Please keep questions to {max_question_chars} characters or fewer."

    # Keep only recent history, starting on a question (Claude expects that)
    recent = messages[-MAX_HISTORY_MESSAGES:]
    while recent[0]["role"] != "user":
        recent = recent[1:]

    return [{"role": m["role"], "content": m["content"]} for m in recent], None


# ---------------------------------------------------------------
# LOGIN SETTINGS
# ---------------------------------------------------------------

# The secret key signs the login cookie so nobody can fake one.
# Put a long random SECRET_KEY in .env (see the instructions).
secret = os.getenv("SECRET_KEY")
if not secret and PRODUCTION:
    raise RuntimeError("SECRET_KEY must be set when PRODUCTION is on.")
if not secret:
    print("WARNING: SECRET_KEY is missing from .env. Using a temporary one, "
          "so everyone will be logged out whenever the app restarts.")
    secret = secrets.token_hex(32)

app.config.update(
    SECRET_KEY=secret,
    SESSION_COOKIE_HTTPONLY=True,          # page scripts can't read the cookie
    SESSION_COOKIE_SAMESITE="Lax",         # other sites can't use it
    SESSION_COOKIE_SECURE=PRODUCTION,      # only sent over https on the live site
    MAX_CONTENT_LENGTH=256 * 1024,         # refuse request bodies over 256 KB
    PERMANENT_SESSION_LIFETIME=timedelta(days=7),
)

users.init_db()
limits.init_db()

# If SIGNUP_CODE is set in .env, new accounts need that code (an invite
# code you give to people). Leave it empty to let anyone sign up.
SIGNUP_CODE = os.getenv("SIGNUP_CODE", "").strip()


# ---------------------------------------------------------------
# SECURITY HEADERS ON EVERY RESPONSE
# ---------------------------------------------------------------

CONTENT_SECURITY_POLICY = "; ".join([
    "default-src 'self'",          # only load things from this site
    "img-src 'self' data:",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",      # nobody can put the desk inside their page
])


@app.after_request
def security_headers(response):
    response.headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    if PRODUCTION:
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    # Signed-in pages and API answers shouldn't be kept in shared caches
    if request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


def current_user():
    user_id = session.get("user_id")
    return users.get_user(user_id) if user_id else None


def current_plan():
    user = current_user()
    return plans.get(user["plan"] if user else None)


def allowed_day(date):
    """
    The race day this user may see. Plans with the full calendar get the day
    they asked for; the others always get the latest day.
    """
    if current_plan()["all_race_days"]:
        return racing_data.resolve_day(date)
    return racing_data.resolve_day(None)


def account_summary(user):
    """What the desk needs to know about the signed-in user and their plan."""
    plan = plans.get(user["plan"])
    return {
        "user": user,
        "plan": {"id": user["plan"], "name": plan["name"], "price": plan["price"]},
        "limits": {
            "question_chars": plan["question_chars"],
            "questions_per_day": plan["questions_per_day"],
            "questions_left_today": limits.remaining_today(user["id"], plan["questions_per_day"]),
            "all_race_days": plan["all_race_days"],
        },
    }


def login_required(view):
    """Put @login_required on any API route that needs a signed-in user."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not current_user():
            return jsonify({"error": "Please sign in."}), 401
        return view(*args, **kwargs)
    return wrapper


# ---------------------------------------------------------------
# PAGES
# ---------------------------------------------------------------

# Files anyone can load, even before signing in
PUBLIC_FILES = {"login.html", "login.js", "pricing.html", "pricing.js", "style.css"}


@app.route("/")
def home():
    if not current_user():
        return redirect("/login")
    return send_from_directory(FRONTEND, "index.html")


# Anyone can see the plans, signed in or not
@app.route("/pricing")
def pricing_page():
    return send_from_directory(FRONTEND, "pricing.html")


@app.route("/login")
def login_page():
    if current_user():
        return redirect("/")
    return send_from_directory(FRONTEND, "login.html")


# Serve CSS, JavaScript and images
@app.route("/<path:filename>")
def static_files(filename):
    is_public = filename in PUBLIC_FILES or filename.startswith("images/")
    if not is_public and not current_user():
        return redirect("/login")
    return send_from_directory(FRONTEND, filename)


# ---------------------------------------------------------------
# ACCOUNT API
# ---------------------------------------------------------------

# Tells the sign-in page whether to ask for an invite code
@app.route("/api/signup-info", methods=["GET"])
def signup_info():
    return jsonify({"invite_required": bool(SIGNUP_CODE)})


@app.route("/api/signup", methods=["POST"])
def signup():
    address = request.remote_addr or "unknown"
    if users.too_many_signups(address):
        return jsonify({"error": "Too many new accounts from here. Please try again later."}), 429

    data = request.get_json(silent=True) or {}

    if SIGNUP_CODE:
        code = str(data.get("invite_code") or "").strip()
        # compare_digest takes the same time however much of the code is right
        if not hmac.compare_digest(code.encode(), SIGNUP_CODE.encode()):
            return jsonify({"error": "That invite code isn't right."}), 403

    user, error = users.create_user(
        data.get("username"), data.get("display_name"), data.get("password")
    )
    if error:
        return jsonify({"error": error}), 400

    users.record_signup(address)

    session.clear()
    session["user_id"] = user["id"]
    session.permanent = True
    return jsonify({"user": user})


@app.route("/api/login", methods=["POST"])
def login():
    address = request.remote_addr or "unknown"
    if users.is_locked_out(address):
        return jsonify({"error": "Too many attempts. Please wait a few minutes and try again."}), 429

    data = request.get_json(silent=True) or {}
    user = users.check_login(data.get("username"), data.get("password"))

    if not user:
        users.record_failure(address)
        # Same message either way, so nobody can find out which usernames exist
        return jsonify({"error": "That username and password don't match."}), 401

    users.clear_failures(address)
    session.clear()
    session["user_id"] = user["id"]
    session.permanent = True
    return jsonify({"user": user})


@app.route("/api/logout", methods=["POST"])
def logout():
    session.clear()
    return jsonify({"ok": True})


@app.route("/api/me", methods=["GET"])
@login_required
def me():
    return jsonify(account_summary(current_user()))


# ---------------------------------------------------------------
# PLANS API (DEMO: switching plan takes no payment)
# ---------------------------------------------------------------

# Every plan, for the pricing page. Also says which one you're on, if signed in.
@app.route("/api/plans", methods=["GET"])
def list_plans():
    user = current_user()
    return jsonify({
        "plans": plans.public_list(),
        "current": user["plan"] if user else None,
        "demo": True,
    })


# Switch the signed-in user to another plan
@app.route("/api/plan", methods=["POST"])
@login_required
def choose_plan():
    data = request.get_json(silent=True) or {}
    plan_id = data.get("plan")
    if plan_id not in plans.PLANS:
        return jsonify({"error": "That plan doesn't exist."}), 400

    users.set_plan(session["user_id"], plan_id)
    return jsonify(account_summary(current_user()))


# ---------------------------------------------------------------
# DESK API
# ---------------------------------------------------------------

# Check whether the backend is running
@app.route("/api/health", methods=["GET"])
def health():
    return jsonify({
        "status": "ok",
        "message": "The Racing Desk is running!"
    })


# Race days we have data for, for the calendar.
# An empty list means only the undated demo data exists.
@app.route("/api/days", methods=["GET"])
@login_required
def days():
    all_days = racing_data.list_days()
    latest = all_days[-1] if all_days else None

    # Plans without the full calendar only see the latest day
    if current_plan()["all_race_days"] or not all_days:
        return jsonify({"days": all_days, "latest": latest, "locked_days": 0})
    return jsonify({"days": [latest], "latest": latest, "locked_days": len(all_days) - 1})


# Racecourses running on a day, for the dropdown
@app.route("/api/tracks", methods=["GET"])
@login_required
def tracks():
    date = allowed_day(request.args.get("date"))
    return jsonify({"date": date, "tracks": racing_data.list_tracks(date)})


# One day's races, runners and odds for one racecourse
@app.route("/api/racecard", methods=["GET"])
@login_required
def racecard():
    track = request.args.get("track", "belmont")
    card = racing_data.get_racecard(track, allowed_day(request.args.get("date")))

    if card is None:
        return jsonify({"error": "No racecard found for that track."}), 404

    return jsonify(card)


# Send messages to Ami
@app.route("/api/chat", methods=["POST"])
@login_required
def chat():
    data = request.get_json(silent=True) or {}
    plan = current_plan()
    messages, error = check_messages(data.get("messages"), plan["question_chars"])

    if error:
        return jsonify({"error": error}), 400

    # Count this question against the user's daily allowance (and the site's)
    user_id = session["user_id"]
    refused = limits.use_question(user_id, plan["questions_per_day"], plan["name"])
    if refused:
        return jsonify({"error": refused}), 429

    # Which racecard the user has open, so Ami can see it
    racecard_text = None
    track = data.get("track")
    if track:
        card = racing_data.get_racecard(track, allowed_day(data.get("date")))
        racecard_text = racing_data.racecard_for_ami(card, data.get("race"))

    try:
        ami = Ami()
        reply = ami.chat(messages, racecard=racecard_text)

        return jsonify({
            "response": reply,
            "questions_left_today": limits.remaining_today(user_id, plan["questions_per_day"])
        })

    except Exception as error:
        # The details go to the server log only: they can mention keys,
        # settings or internals that visitors shouldn't see.
        print("AMI ERROR:", repr(error))
        return jsonify({
            "error": "Ami can't answer right now. Please try again in a moment."
        }), 502


if __name__ == "__main__":
    # Check the race files for mistakes every time the app starts
    problems, notes = racing_data.check_all()
    for message in problems:
        print("RACE DATA ERROR:  ", message)
    for message in notes:
        print("RACE DATA WARNING:", message)

    # Debug mode shows code and a console on errors: fine on your own
    # computer, never on a public site.
    app.run(debug=not PRODUCTION, port=5000)
