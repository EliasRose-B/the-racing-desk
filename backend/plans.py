"""
plans.py - The Racing Desk's subscription plans.

Everything about a plan lives here: its price, how many questions a day it
gets, how long a question can be, and whether it sees every race day in the
calendar. The pricing page and the limits both read from this file, so to
change a plan, change it here only.

DEMO: choosing a plan switches it straight away. No payment is taken.
"""

PLANS = {
    "free": {
        "name": "Free",
        "price": 0,
        "tagline": "Get a feel for the desk.",
        "questions_per_day": 10,
        "question_chars": 500,
        "all_race_days": False,
        "features": [
            "10 questions to Ami a day",
            "The latest race day's racecards",
            "Horse profiles, odds and results",
            "Your own notebook",
        ],
    },
    "pro": {
        "name": "Pro",
        "price": 9.99,
        "tagline": "For regular race-day research.",
        "questions_per_day": 100,
        "question_chars": 500,
        "all_race_days": True,
        "highlight": True,              # shown as "Most popular"
        "features": [
            "100 questions to Ami a day",
            "Every race day in the calendar",
            "Horse profiles, odds and results",
            "Your own notebook",
        ],
    },
    "premium": {
        "name": "Premium",
        "price": 19.99,
        "tagline": "For serious form students.",
        "questions_per_day": 300,
        "question_chars": 1000,
        "all_race_days": True,
        "features": [
            "300 questions to Ami a day",
            "Longer, more detailed questions (1,000 characters)",
            "Every race day in the calendar",
            "Horse profiles, odds and results",
            "Your own notebook",
        ],
    },
}

DEFAULT_PLAN = "free"

# The longest question any plan allows. Older questions in a conversation are
# checked against this, so switching to a smaller plan doesn't break a chat.
LONGEST_QUESTION = max(plan["question_chars"] for plan in PLANS.values())


def get(plan_id):
    """The plan with this id, or the free plan if the id is unknown."""
    return PLANS.get(plan_id) or PLANS[DEFAULT_PLAN]


def public_list():
    """Every plan, in order, as the pricing page needs it."""
    return [{"id": plan_id, **plan} for plan_id, plan in PLANS.items()]
