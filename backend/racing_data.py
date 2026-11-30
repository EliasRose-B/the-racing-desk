"""
racing_data.py - Where The Racing Desk gets its racecards and odds.

Everything the frontend (and Ami) knows about races, horses and odds comes
through get_racecard(). Right now it reads data/races.json, which you can
fill with a real past race day (see data/README.md).

To use a live data provider later, fill in fetch_from_provider() and add
the provider's key to .env. Nothing else needs to change.

Check races.json for mistakes at any time with:
    python backend/racing_data.py
"""

import json
import os
import re
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = ROOT / "data" / "races.json"

# Keep provider results for a few minutes so we don't hit API limits
CACHE_SECONDS = 300
_cache = {}


# ---------------------------------------------------------------
# 1. LIVE PROVIDER (optional, for later)
# ---------------------------------------------------------------

def fetch_from_provider(track):
    """
    Ask a live racing-data provider for today's card at `track`.

    Must return a dict in the SAME shape as one track in data/races.json.
    Returns None when no provider is set up, so races.json is used.
    """
    api_key = os.getenv("RACING_API_KEY")

    if not api_key:
        return None

    # TODO: call the provider here and convert its response.
    raise NotImplementedError("Racing data provider not connected yet.")


# ---------------------------------------------------------------
# 2. races.json
# ---------------------------------------------------------------

def load_data():
    with open(DATA_FILE, encoding="utf-8") as file:
        return json.load(file)


def list_tracks():
    """Track ids and names, for the racecourse dropdown."""
    tracks = load_data()["tracks"]
    return [{"id": track_id, "name": info["name"]} for track_id, info in tracks.items()]


# ---------------------------------------------------------------
# 3. WHAT app.py CALLS
# ---------------------------------------------------------------

def get_racecard(track):
    """
    Return the card for a track, plus where the data came from.
    Tries a live provider first, then falls back to races.json.
    """
    now = time.time()

    cached = _cache.get(track)
    if cached and now - cached["time"] < CACHE_SECONDS:
        return cached["card"]

    try:
        live = fetch_from_provider(track)
    except Exception as error:
        print("RACING DATA ERROR:", repr(error))
        live = None

    if live:
        card = {"source": "live", "source_label": "Live data", "track": track, **live}
        _cache[track] = {"time": now, "card": card}
        return card

    data = load_data()
    info = data["tracks"].get(track)

    if info is None:
        return None

    return {
        "source": data.get("source", "demo"),
        "source_label": data.get("source_label", "Demonstration data"),
        "track": track,
        **info
    }


# ---------------------------------------------------------------
# 4. A SUMMARY OF THE RACECARD FOR AMI
# ---------------------------------------------------------------

def racecard_for_ami(card, race_number=None):
    """
    Turn a racecard into plain text Ami can read.
    The race the user is looking at is listed first and marked.
    """
    if not card:
        return ""

    races = card["races"]
    if race_number is not None:
        races = sorted(races, key=lambda r: r["number"] != race_number)

    lines = [
        f"Track: {card['name']}",
        f"Data source: {card.get('source_label', card.get('source', 'unknown'))}",
    ]
    if card.get("source") == "demo":
        lines.append("NOTE: these are FICTIONAL demo horses, not real ones. Say so if asked about them.")

    for race in races:
        marker = "  <-- the race the user is currently viewing" if race["number"] == race_number else ""
        lines.append("")
        lines.append(
            f"RACE {race['number']}: {race['name']}{marker}\n"
            f"Post {race.get('post_time', '?')} | {race.get('distance', '?')} | "
            f"{race.get('surface', '?')} | {race.get('class', '?')} | Purse {race.get('purse', '?')}"
        )
        for h in race["runners"]:
            parts = [f"#{h.get('program', '?')} {h['name']}"]
            if h.get("scratched"):
                parts.append("SCRATCHED")
            for label, key in [("age", "age"), ("sex", "sex"), ("trainer", "trainer"),
                               ("jockey", "jockey"), ("form", "form"),
                               ("morning line", "morning_line"), ("final/live odds", "live_odds"),
                               ("finished", "finish")]:
                if h.get(key) not in (None, ""):
                    parts.append(f"{label} {h[key]}")
            if h.get("sire") or h.get("dam"):
                parts.append(f"by {h.get('sire', '?')} out of {h.get('dam', '?')}")
            if h.get("note"):
                parts.append(f"note: {h['note']}")
            lines.append("  - " + "; ".join(str(p) for p in parts))

    return "\n".join(lines)


# ---------------------------------------------------------------
# 5. CHECKING races.json FOR MISTAKES
# ---------------------------------------------------------------

ODDS_PATTERN = re.compile(r"^\d+(\.\d+)?(\s*[-/]\s*\d+(\.\d+)?)?$")   # 5-2, 5/2 or 3.40 (= 3.40-1)

RACE_REQUIRED = ["number", "name", "post_time", "distance", "surface", "class", "purse", "runners"]
RUNNER_REQUIRED = ["program", "name", "morning_line"]
RUNNER_KNOWN = RUNNER_REQUIRED + ["age", "sex", "colour", "sire", "dam", "trainer", "jockey",
                                  "form", "live_odds", "finish", "scratched", "note"]


def check_data(data=None):
    """
    Look for mistakes in races.json.
    Returns (errors, warnings). Errors will break a page; warnings might just look wrong.
    """
    errors, warnings = [], []

    if data is None:
        try:
            data = load_data()
        except FileNotFoundError:
            return [f"Can't find {DATA_FILE}"], []
        except json.JSONDecodeError as error:
            return [f"races.json isn't valid JSON (line {error.lineno}, column {error.colno}): {error.msg}. "
                    "Often a missing comma or an extra comma before } or ]."], []

    if data.get("source") not in ("demo", "historical", "live"):
        warnings.append('Top-level "source" should be "demo" or "historical".')
    if not data.get("source_label"):
        warnings.append('Add a top-level "source_label", e.g. "Historical race day: Churchill Downs, 2 May 2026. Source: Equibase."')

    tracks = data.get("tracks")
    if not isinstance(tracks, dict) or not tracks:
        return errors + ['races.json needs a "tracks" section with at least one track.'], warnings

    for track_id, track in tracks.items():
        where_t = f"Track '{track_id}'"
        if not track.get("name"):
            errors.append(f"{where_t}: missing \"name\".")
        races = track.get("races")
        if not isinstance(races, list) or not races:
            errors.append(f"{where_t}: needs a \"races\" list with at least one race.")
            continue

        seen_numbers = set()
        for race in races:
            where_r = f"{where_t}, race {race.get('number', '?')}"
            for field in RACE_REQUIRED:
                if field not in race:
                    errors.append(f"{where_r}: missing \"{field}\".")
            if race.get("number") in seen_numbers:
                errors.append(f"{where_r}: two races share this number.")
            seen_numbers.add(race.get("number"))

            runners = race.get("runners") or []
            programs, finishes = [], []
            for h in runners:
                where_h = f"{where_r}, horse '{h.get('name', '?')}'"
                for field in RUNNER_REQUIRED:
                    if field not in h or h[field] in (None, ""):
                        errors.append(f"{where_h}: missing \"{field}\".")
                for key in h:
                    if key not in RUNNER_KNOWN:
                        warnings.append(f"{where_h}: unknown field \"{key}\" (typo?). Known fields: {', '.join(RUNNER_KNOWN)}.")
                for key in ("morning_line", "live_odds"):
                    value = h.get(key)
                    if value not in (None, "") and not ODDS_PATTERN.match(str(value)):
                        errors.append(f"{where_h}: \"{key}\" is \"{value}\". Use the form 5-2, or a chart number like 3.40. "
                                      "Even money is 1-1.")
                finish = h.get("finish")
                if finish is not None:
                    if not isinstance(finish, int) or finish < 1:
                        errors.append(f"{where_h}: \"finish\" should be a whole number like 1, 2, 3 (or null).")
                    else:
                        finishes.append(finish)
                if h.get("scratched") and finish is not None:
                    warnings.append(f"{where_h}: is scratched but also has a finish position.")
                if h.get("scratched") and h.get("live_odds"):
                    warnings.append(f"{where_h}: is scratched but also has live/final odds.")
                programs.append(str(h.get("program")))

            dupes = {p for p in programs if programs.count(p) > 1}
            if dupes:
                warnings.append(f"{where_r}: program number(s) {', '.join(sorted(dupes))} used more than once "
                                "(fine for coupled entries like 1 and 1A, otherwise a typo).")
            if finishes and 1 not in finishes:
                warnings.append(f"{where_r}: has finish positions but no winner (finish 1).")
            dupe_fin = {f for f in finishes if finishes.count(f) > 1}
            if dupe_fin:
                warnings.append(f"{where_r}: finish position(s) {sorted(dupe_fin)} appear twice (OK only for a dead heat).")

    return errors, warnings


if __name__ == "__main__":
    errors, warnings = check_data()
    for e in errors:
        print("ERROR:  ", e)
    for w in warnings:
        print("WARNING:", w)
    if not errors and not warnings:
        print("races.json looks good!")
    elif not errors:
        print(f"\nNo errors. {len(warnings)} warning(s) to look at.")
    else:
        print(f"\n{len(errors)} error(s) to fix before the pages will work properly.")
