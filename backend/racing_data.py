"""
racing_data.py - Where The Racing Desk gets its racecards and odds.

Everything the frontend (and Ami) knows about races, horses and odds comes
through get_racecard(). It reads one file per race day from data/races/
(named like 2026-05-02.json), and falls back to the demo data in
data/races.json when that folder is empty (see data/README.md).

To use a live data provider later, fill in fetch_from_provider() and add
the provider's key to .env. Nothing else needs to change.

Check the race files for mistakes at any time with:
    python backend/racing_data.py
"""

import json
import os
import re
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = ROOT / "data" / "races.json"      # demo / fallback data, no date
DAYS_DIR = ROOT / "data" / "races"            # one file per race day: 2026-05-02.json

DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# Keep provider results for a few minutes so we don't hit API limits
CACHE_SECONDS = 300
_cache = {}


# ---------------------------------------------------------------
# 1. LIVE PROVIDER (optional, for later)
# ---------------------------------------------------------------

def fetch_from_provider(track, date=None):
    """
    Ask a live racing-data provider for the card at `track` on `date`
    (a "YYYY-MM-DD" string, or None for the latest day).

    Must return a dict in the SAME shape as one track in data/races.json.
    Returns None when no provider is set up, so the race day files are used.
    """
    api_key = os.getenv("RACING_API_KEY")

    if not api_key:
        return None

    # TODO: call the provider here and convert its response.
    raise NotImplementedError("Racing data provider not connected yet.")


# ---------------------------------------------------------------
# 2. RACE DAY FILES
# ---------------------------------------------------------------

def list_days():
    """Dates we have a file for, oldest first, like ["2026-05-01", "2026-05-02"]."""
    if not DAYS_DIR.is_dir():
        return []
    return sorted(f.stem for f in DAYS_DIR.glob("*.json") if DATE_PATTERN.match(f.stem))


def resolve_day(date):
    """
    Which day to use. A known date is used as is; anything else (missing,
    unknown or badly formed) falls back to the latest day we have.
    Returns None when there are no day files, meaning "use races.json".
    """
    days = list_days()
    if not days:
        return None
    return date if date in days else days[-1]


def day_file(date):
    # Only dates from list_days() get here, so the path can't escape DAYS_DIR
    return DAYS_DIR / f"{date}.json" if date else DATA_FILE


def load_data(date=None):
    with open(day_file(resolve_day(date)), encoding="utf-8") as file:
        return json.load(file)


def list_tracks(date=None):
    """Track ids and names for that day, for the racecourse dropdown."""
    tracks = load_data(date)["tracks"]
    return [{"id": track_id, "name": info["name"]} for track_id, info in tracks.items()]


# ---------------------------------------------------------------
# 3. WHAT app.py CALLS
# ---------------------------------------------------------------

def get_racecard(track, date=None):
    """
    Return the card for a track on a day, plus where the data came from.
    Tries a live provider first, then falls back to the race day files.
    """
    now = time.time()
    date = resolve_day(date)

    cached = _cache.get((track, date))
    if cached and now - cached["time"] < CACHE_SECONDS:
        return cached["card"]

    try:
        live = fetch_from_provider(track, date)
    except Exception as error:
        print("RACING DATA ERROR:", repr(error))
        live = None

    if live:
        card = {"source": "live", "source_label": "Live data", "track": track, "date": date, **live}
        _cache[(track, date)] = {"time": now, "card": card}
        return card

    data = load_data(date)
    info = data["tracks"].get(track)

    if info is None:
        return None

    return {
        "source": data.get("source", "demo"),
        "source_label": data.get("source_label", "Demonstration data"),
        "track": track,
        "date": date,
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
        f"Race date: {card.get('date') or 'not given (demo data)'}",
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
        extras = [f"{label} {race[key]}" for label, key in [
            ("condition", "track_condition"), ("for", "age_restriction"), ("", "sex_restriction"),
            ("winning time", "winning_time"), ("$2 win pays", "win_payoff"), ("place", "place_payoff"),
            ("show", "show_payoff"), ("winning owner", "winning_owner"), ("breeder", "winning_breeder"),
            ("also scratched", "scratches")] if race.get(key)]
        if extras:
            lines.append("  " + " | ".join(e.strip() for e in extras))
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
                pedigree = f"by {h.get('sire', '?')} out of {h.get('dam', '?')}"
                if h.get("damsire"):
                    pedigree += f" (by {h['damsire']})"
                parts.append(pedigree)
            for label, key in [("colour", "colour"), ("bred in", "bred"), ("foaled", "foaled"),
                               ("breeder", "breeder")]:
                if h.get(key):
                    parts.append(f"{label} {h[key]}")
            if h.get("note"):
                parts.append(f"note: {h['note']}")
            lines.append("  - " + "; ".join(str(p) for p in parts))

    return "\n".join(lines)


# ---------------------------------------------------------------
# 5. CHECKING THE RACE FILES FOR MISTAKES
# ---------------------------------------------------------------

ODDS_PATTERN = re.compile(r"^\d+(\.\d+)?(\s*[-/]\s*\d+(\.\d+)?)?$")   # 5-2, 5/2 or 3.40 (= 3.40-1)

RACE_REQUIRED = ["number", "name", "post_time", "distance", "surface", "class", "purse", "runners"]
RUNNER_REQUIRED = ["program", "name"]
# morning_line is optional: some sources (e.g. At The Races) only give final odds
RUNNER_KNOWN = RUNNER_REQUIRED + ["morning_line", "age", "sex", "colour", "sire", "dam", "damsire",
                                  "breeder", "bred", "foaled", "trainer", "jockey",
                                  "form", "live_odds", "finish", "scratched", "note"]


def check_all():
    """
    Check every race day file in data/races/ (or races.json when there are none).
    Returns (errors, warnings), each message starting with the file's name.
    """
    days = list_days()
    files = [day_file(d) for d in days] if days else [DATA_FILE]

    errors, warnings = [], []
    for path in files:
        label = path.name if path == DATA_FILE else f"races/{path.name}"
        file_errors, file_warnings = check_data(path=path)
        errors += [f"{label}: {m}" for m in file_errors]
        warnings += [f"{label}: {m}" for m in file_warnings]

    # Files the calendar will skip because of their name
    if DAYS_DIR.is_dir():
        for f in DAYS_DIR.glob("*.json"):
            if not DATE_PATTERN.match(f.stem):
                warnings.append(f"races/{f.name}: ignored. Name race day files by date, like 2026-05-02.json.")

    return errors, warnings


def check_data(data=None, path=DATA_FILE):
    """
    Look for mistakes in one race file.
    Returns (errors, warnings). Errors will break a page; warnings might just look wrong.
    """
    errors, warnings = [], []

    if data is None:
        try:
            with open(path, encoding="utf-8") as file:
                data = json.load(file)
        except FileNotFoundError:
            return [f"Can't find {path}"], []
        except json.JSONDecodeError as error:
            return [f"isn't valid JSON (line {error.lineno}, column {error.colno}): {error.msg}. "
                    "Often a missing comma or an extra comma before } or ]."], []

    if data.get("source") not in ("demo", "historical", "live"):
        warnings.append('Top-level "source" should be "demo" or "historical".')
    if not data.get("source_label"):
        warnings.append('Add a top-level "source_label", e.g. "Historical race day: Churchill Downs, 2 May 2026. Source: Equibase."')

    tracks = data.get("tracks")
    if not isinstance(tracks, dict) or not tracks:
        return errors + ['needs a "tracks" section with at least one track.'], warnings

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
    days = list_days()
    print("Race days found: " + ", ".join(days) if days else "No files in data/races/ yet, so checking races.json")
    errors, warnings = check_all()
    for e in errors:
        print("ERROR:  ", e)
    for w in warnings:
        print("WARNING:", w)
    if not errors and not warnings:
        print("Race data looks good!")
    elif not errors:
        print(f"\nNo errors. {len(warnings)} warning(s) to look at.")
    else:
        print(f"\n{len(errors)} error(s) to fix before the pages will work properly.")
