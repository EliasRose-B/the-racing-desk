"""
app.py - The Racing Desk backend.
"""

import os
import secrets
from datetime import timedelta
from functools import wraps
from pathlib import Path

from flask import Flask, request, jsonify, send_from_directory, session, redirect
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"

load_dotenv(ROOT / ".env")

from ami import Ami
import racing_data
import users

app = Flask(__name__)


# ---------------------------------------------------------------
# LOGIN SETTINGS
# ---------------------------------------------------------------

# The secret key signs the login cookie so nobody can fake one.
# Put a long random SECRET_KEY in .env (see the instructions).
secret = os.getenv("SECRET_KEY")
if not secret:
    print("WARNING: SECRET_KEY is missing from .env. Using a temporary one, "
          "so everyone will be logged out whenever the app restarts.")
    secret = secrets.token_hex(32)

app.config.update(
    SECRET_KEY=secret,
    SESSION_COOKIE_HTTPONLY=True,          # page scripts can't read the cookie
    SESSION_COOKIE_SAMESITE="Lax",         # other sites can't use it
    PERMANENT_SESSION_LIFETIME=timedelta(days=7),
)

users.init_db()


def current_user():
    user_id = session.get("user_id")
    return users.get_user(user_id) if user_id else None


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
PUBLIC_FILES = {"login.html", "login.js", "style.css"}


@app.route("/")
def home():
    if not current_user():
        return redirect("/login")
    return send_from_directory(FRONTEND, "index.html")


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

@app.route("/api/signup", methods=["POST"])
def signup():
    data = request.get_json(silent=True) or {}
    user, error = users.create_user(
        data.get("username"), data.get("display_name"), data.get("password")
    )
    if error:
        return jsonify({"error": error}), 400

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
    return jsonify({"user": current_user()})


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
    return jsonify({"days": all_days, "latest": all_days[-1] if all_days else None})


# Racecourses running on a day, for the dropdown
@app.route("/api/tracks", methods=["GET"])
@login_required
def tracks():
    date = racing_data.resolve_day(request.args.get("date"))
    return jsonify({"date": date, "tracks": racing_data.list_tracks(date)})


# One day's races, runners and odds for one racecourse
@app.route("/api/racecard", methods=["GET"])
@login_required
def racecard():
    track = request.args.get("track", "belmont")
    card = racing_data.get_racecard(track, request.args.get("date"))

    if card is None:
        return jsonify({"error": "No racecard found for that track."}), 404

    return jsonify(card)


# Send messages to Ami
@app.route("/api/chat", methods=["POST"])
@login_required
def chat():
    data = request.get_json(silent=True) or {}
    messages = data.get("messages")

    if not isinstance(messages, list) or not messages:
        return jsonify({
            "error": "Please provide a list of messages."
        }), 400

    # Which racecard the user has open, so Ami can see it
    racecard_text = None
    track = data.get("track")
    if track:
        card = racing_data.get_racecard(track, data.get("date"))
        racecard_text = racing_data.racecard_for_ami(card, data.get("race"))

    try:
        ami = Ami()
        reply = ami.chat(messages, racecard=racecard_text)

        return jsonify({"response": reply})

    except ValueError as error:
        return jsonify({"error": str(error)}), 503

    except Exception as error:
        # TEMPORARY: shows the real error in the chat while we debug.
        # Change back to a friendly message before deploying.
        print("AMI ERROR:", repr(error))
        return jsonify({
            "error": "DEBUG: " + repr(error)
        }), 502


if __name__ == "__main__":
    # Check the race files for mistakes every time the app starts
    problems, notes = racing_data.check_all()
    for message in problems:
        print("RACE DATA ERROR:  ", message)
    for message in notes:
        print("RACE DATA WARNING:", message)

    app.run(debug=True, port=5000)
