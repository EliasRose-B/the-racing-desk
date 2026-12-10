"""
limits.py - How often people can ask Ami questions.

Every question costs Claude tokens, so each account gets a per-minute
allowance and a per-day allowance (which depends on their plan, see
plans.py), and the whole site gets a daily cap as a safety net (in case
someone makes lots of accounts). Usage is saved in the database, so
restarting the app doesn't reset anyone's allowance.

Change the per-minute and site-wide numbers in .env (see .env.example).
"""

import os
import time

import users

MINUTE = 60
DAY = 24 * 60 * 60


def _setting(name, default):
    """A whole number from .env, or the default if it's missing or not a number."""
    try:
        return max(1, int(os.getenv(name, default)))
    except ValueError:
        return default


PER_USER_PER_MINUTE = _setting("AMI_QUESTIONS_PER_MINUTE", 5)
SITE_PER_DAY = _setting("AMI_SITE_QUESTIONS_PER_DAY", 500)


def init_db():
    """Create the table that records when each question was asked."""
    with users.get_db() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS ami_usage (
                user_id  INTEGER NOT NULL,
                asked_at REAL    NOT NULL
            )
        """)
        db.execute("CREATE INDEX IF NOT EXISTS ami_usage_time ON ami_usage (asked_at)")


def _wait_text(seconds):
    if seconds < 90:
        return f"{max(1, round(seconds))} seconds"
    if seconds < 90 * 60:
        return f"{round(seconds / 60)} minutes"
    return f"{round(seconds / 3600)} hours"


def use_question(user_id, per_day, plan_name="your"):
    """
    Check the limits, and if there's room, count one question for this user.
    per_day comes from the user's plan.
    Returns None when the question may go ahead, or a message saying why not.
    """
    now = time.time()

    with users.get_db() as db:
        # Forget usage older than a day: it no longer counts towards anything
        db.execute("DELETE FROM ami_usage WHERE asked_at < ?", (now - DAY,))

        site_today = db.execute("SELECT COUNT(*) FROM ami_usage").fetchone()[0]
        if site_today >= SITE_PER_DAY:
            return "Ami has answered all the questions she can for today. Please try again tomorrow."

        mine = [row[0] for row in db.execute(
            "SELECT asked_at FROM ami_usage WHERE user_id = ? ORDER BY asked_at", (user_id,)
        )]

        if len(mine) >= per_day:
            wait = mine[-per_day] + DAY - now
            return (f"You've used all {per_day} of today's questions on the {plan_name} plan. "
                    f"You can ask again in about {_wait_text(wait)}, "
                    "or see the Plans page for more questions a day.")

        last_minute = [t for t in mine if t > now - MINUTE]
        if len(last_minute) >= PER_USER_PER_MINUTE:
            wait = last_minute[-PER_USER_PER_MINUTE] + MINUTE - now
            return f"You're asking quickly! Please wait {_wait_text(wait)} before your next question."

        db.execute("INSERT INTO ami_usage (user_id, asked_at) VALUES (?, ?)", (user_id, now))

    return None


def remaining_today(user_id, per_day):
    """How many questions this user has left today (for showing on the page)."""
    with users.get_db() as db:
        used = db.execute(
            "SELECT COUNT(*) FROM ami_usage WHERE user_id = ? AND asked_at >= ?",
            (user_id, time.time() - DAY)
        ).fetchone()[0]
    return max(0, per_day - used)
