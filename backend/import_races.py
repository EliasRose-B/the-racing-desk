"""
import_races.py - Turn the race spreadsheets into race day files.

Fill in data/import/races.csv (one row per race) and data/import/runners.csv
(one row per horse), then run from the project folder:

    .venv\\Scripts\\python.exe backend\\import_races.py

It checks every row first. If anything is wrong it lists the problems (file,
row and column) and writes nothing. If everything is fine it writes one file
per day into data/races/ (2026-11-01.json and so on), replacing those days'
files, then runs the usual race data check.

Options:
    --check                  check the spreadsheets but don't write any files
    --source-label "TEXT"    the source line shown on every panel
                             (default: "Historical race data. Source: Equibase")

See data/import/README.md for how to fill in the spreadsheets.
"""

import argparse
import csv
import json
import locale
import re
import sys
from collections import OrderedDict
from pathlib import Path

import racing_data

ROOT = Path(__file__).resolve().parent.parent
IMPORT_DIR = ROOT / "data" / "import"
RACES_CSV = IMPORT_DIR / "races.csv"
RUNNERS_CSV = IMPORT_DIR / "runners.csv"

DEFAULT_LABEL = "Historical race data. Source: Equibase"

TRACK_NAMES = {
    "belmont": "Belmont Park",
    "santa-anita": "Santa Anita",
    "churchill-downs": "Churchill Downs",
}

RACE_COLUMNS = ["date", "track", "race_number", "race_name", "post_time",
                "distance", "surface", "class", "purse"]
# Optional race columns, copied into the day files when filled in
RACE_OPTIONAL = ["track_condition", "winning_time", "win_payoff", "place_payoff", "show_payoff",
                 "age_restriction", "sex_restriction", "winning_owner", "winning_breeder", "scratches"]
RUNNER_REQUIRED = ["date", "track", "race_number", "program", "horse", "morning_line"]  # morning_line column must exist, but may be blank
RUNNER_OPTIONAL = ["age", "sex", "colour", "sire", "dam", "damsire", "breeder", "bred", "foaled",
                   "trainer", "jockey",
                   "form", "final_odds", "finish", "scratched", "note"]

DATE_ISO = re.compile(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})$")      # 2026-11-01 or 2026/11/01
LOOKS_LIKE_EXCEL_DATE = re.compile(r"[A-Za-z]{3}|月|日|^\d{1,4}[-/]\d{1,2}[-/]\d{2,4}$")

EXCEL_TEXT_TIP = ("Excel probably changed it. Select that column, set its format to Text, "
                  "and type the value again.")


class Problems:
    """Collects mistakes so they can all be shown at once."""

    def __init__(self):
        self.items = []

    def add(self, file, row, column, message):
        where = f"{file} row {row}" + (f", {column}" if column else "")
        self.items.append(f"{where}: {message}")


def read_csv(path, needed_columns, problems):
    """
    Rows as dicts (with the spreadsheet row number). Handles Excel's encodings,
    and checks the header row has every needed column.
    """
    if not path.exists():
        problems.add(path.name, 0, None, f"can't find {path}")
        return []

    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        # Excel's plain "CSV" format uses the computer's own encoding
        fallback = locale.getpreferredencoding(False)
        text = raw.decode(fallback, errors="replace")
        print(f"Note: {path.name} isn't saved as UTF-8, so it was read as {fallback}. "
              "If names with accents look wrong, save it as \"CSV UTF-8\" instead.")

    reader = csv.DictReader(text.splitlines())
    if reader.fieldnames is None:
        problems.add(path.name, 1, None, "the file is empty (it needs the header row)")
        return []

    # Tolerate extra spaces and capitals in the header row
    reader.fieldnames = [(name or "").strip().lower() for name in reader.fieldnames]

    missing = [c for c in needed_columns if c not in reader.fieldnames]
    if missing:
        problems.add(path.name, 1, None, "missing column(s): " + ", ".join(missing) +
                     ". Copy the header row from the template.")
        return []

    rows = []
    for number, row in enumerate(reader, start=2):        # row 1 is the header
        clean = {k: (v or "").strip() for k, v in row.items() if k}
        if not any(clean.values()):
            continue                                       # blank line
        clean["_row"] = number
        rows.append(clean)
    return rows


def parse_date(value, file, row, problems):
    match = DATE_ISO.match(value)
    if match:
        year, month, day = (int(x) for x in match.groups())
        if 1 <= month <= 12 and 1 <= day <= 31:
            return f"{year:04d}-{month:02d}-{day:02d}"
    problems.add(file, row, "date", f"\"{value}\" isn't a date like 2026-11-01. "
                 + (EXCEL_TEXT_TIP if value else ""))
    return None


def parse_int(value, file, row, column, problems, required=True):
    if value == "" and not required:
        return None
    if re.fullmatch(r"\d+", value):
        return int(value)
    problems.add(file, row, column, f"\"{value}\" should be a whole number.")
    return None


def parse_odds(value, file, row, column, problems, required=True):
    """5-2, 5/2, "5 to 2" or a chart number like 3.40. Returns "5-2" style text."""
    if value == "":
        if required:
            problems.add(file, row, column, "is empty.")
        return None
    text = re.sub(r"\s+to\s+", "-", value, flags=re.IGNORECASE)
    if racing_data.ODDS_PATTERN.match(text):
        return text.replace(" ", "")
    hint = EXCEL_TEXT_TIP if LOOKS_LIKE_EXCEL_DATE.search(value) else \
        "Write odds like 5-2, or a chart number like 3.40. Even money is 1-1."
    problems.add(file, row, column, f"\"{value}\" isn't odds. {hint}")
    return None


def is_example(row):
    return row.get("date", "").lower() == "example"


def build_days(races_rows, runner_rows, problems):
    """Check every row and group them into {date: {track: [races]}}."""
    races = OrderedDict()            # (date, track, number) -> race dict

    for row in races_rows:
        r = row["_row"]
        date = parse_date(row.get("date", ""), "races.csv", r, problems)
        track = row.get("track", "").lower()
        number = parse_int(row.get("race_number", ""), "races.csv", r, "race_number", problems)

        if not track:
            problems.add("races.csv", r, "track", "is empty.")
        elif not re.fullmatch(r"[a-z0-9-]+", track):
            problems.add("races.csv", r, "track",
                         f"\"{track}\" should be an id like churchill-downs (letters, numbers and -).")
        for column in RACE_COLUMNS[3:]:
            if not row.get(column):
                problems.add("races.csv", r, column, "is empty.")

        if None in (date, number) or not track:
            continue
        key = (date, track, number)
        if key in races:
            problems.add("races.csv", r, "race_number",
                         f"race {number} at {track} on {date} is listed twice.")
            continue
        races[key] = {
            "number": number,
            "name": row.get("race_name", ""),
            "post_time": row.get("post_time", ""),
            "distance": row.get("distance", ""),
            "surface": row.get("surface", ""),
            "class": row.get("class", ""),
            "purse": row.get("purse", ""),
            "runners": [],
            "_row": r,
        }
        for column in RACE_OPTIONAL:
            if row.get(column):
                races[key][column] = row[column]

    for row in runner_rows:
        r = row["_row"]
        date = parse_date(row.get("date", ""), "runners.csv", r, problems)
        track = row.get("track", "").lower()
        number = parse_int(row.get("race_number", ""), "runners.csv", r, "race_number", problems)
        horse = row.get("horse", "")

        if not horse:
            problems.add("runners.csv", r, "horse", "is empty.")
        if not row.get("program"):
            problems.add("runners.csv", r, "program", "is empty.")

        scratched = row.get("scratched", "").lower() in ("yes", "y", "x", "true", "1", "scr")
        morning = parse_odds(row.get("morning_line", ""), "runners.csv", r, "morning_line", problems, required=False)
        final = parse_odds(row.get("final_odds", ""), "runners.csv", r, "final_odds", problems, required=False)
        finish = parse_int(row.get("finish", ""), "runners.csv", r, "finish", problems, required=False)

        form = row.get("form", "")
        if form and LOOKS_LIKE_EXCEL_DATE.search(form):
            problems.add("runners.csv", r, "form", f"\"{form}\" looks like a date, not form. " + EXCEL_TEXT_TIP)

        if None in (date, number) or not track:
            continue
        race = races.get((date, track, number))
        if race is None:
            problems.add("runners.csv", r, "race_number",
                         f"there's no race {number} at {track} on {date} in races.csv.")
            continue

        # Programs like 1 and 1A both exist, so keep the program as typed
        program = row.get("program", "")
        horse_data = {"program": int(program) if program.isdigit() else program, "name": horse}
        for column in ["age"]:
            if row.get(column):
                value = parse_int(row[column], "runners.csv", r, column, problems)
                if value is not None:
                    horse_data[column] = value
        for column in ["sex", "colour", "sire", "dam", "damsire", "breeder", "bred", "foaled",
                       "trainer", "jockey", "form"]:
            if row.get(column):
                horse_data[column] = row[column]
        if morning:
            horse_data["morning_line"] = morning
        if final:
            horse_data["live_odds"] = final
        if finish is not None:
            horse_data["finish"] = finish
        if scratched:
            horse_data["scratched"] = True
        if row.get("note"):
            horse_data["note"] = row["note"]
        race["runners"].append(horse_data)

    days = OrderedDict()
    for (date, track, number), race in sorted(races.items()):
        if not race["runners"]:
            problems.add("races.csv", race["_row"], None,
                         f"race {number} at {track} on {date} has no horses in runners.csv.")
        del race["_row"]
        days.setdefault(date, OrderedDict()).setdefault(track, []).append(race)
    return days


def main():
    parser = argparse.ArgumentParser(description="Turn the race spreadsheets into race day files.")
    parser.add_argument("--check", action="store_true", help="check only, don't write files")
    parser.add_argument("--source-label", default=DEFAULT_LABEL, help="source line shown on the panels")
    args = parser.parse_args()

    problems = Problems()
    race_rows = read_csv(RACES_CSV, RACE_COLUMNS, problems)
    runner_rows = read_csv(RUNNERS_CSV, RUNNER_REQUIRED, problems)
    if problems.items:
        print("\n".join("PROBLEM: " + p for p in problems.items))
        return 1

    skipped = sum(is_example(r) for r in race_rows + runner_rows)
    race_rows = [r for r in race_rows if not is_example(r)]
    runner_rows = [r for r in runner_rows if not is_example(r)]
    if skipped:
        print(f"Skipped {skipped} example row(s).")
    if not race_rows:
        print("No races to import yet: fill in data/import/races.csv and runners.csv first.")
        return 0

    days = build_days(race_rows, runner_rows, problems)
    if problems.items:
        print("\n".join("PROBLEM: " + p for p in problems.items))
        print(f"\n{len(problems.items)} problem(s). Nothing was written: fix them and run this again.")
        return 1

    total_races = sum(len(r) for tracks in days.values() for r in tracks.values())
    total_horses = sum(len(race["runners"]) for tracks in days.values()
                       for r in tracks.values() for race in r)
    print(f"Spreadsheets look good: {len(days)} day(s), {total_races} races, {total_horses} horses.")

    if args.check:
        print("(--check: no files written)")
        return 0

    racing_data.DAYS_DIR.mkdir(parents=True, exist_ok=True)
    for date, tracks in days.items():
        data = {
            "source": "historical",
            "source_label": args.source_label,
            "tracks": {
                track: {"name": TRACK_NAMES.get(track, track.replace("-", " ").title()), "races": races}
                for track, races in tracks.items()
            },
        }
        path = racing_data.DAYS_DIR / f"{date}.json"
        replacing = "replaced" if path.exists() else "new"
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"  races/{date}.json  ({', '.join(data['tracks'][t]['name'] for t in tracks)})  [{replacing}]")

    errors, warnings = racing_data.check_all()
    for message in errors:
        print("ERROR:  ", message)
    for message in warnings:
        print("WARNING:", message)
    if not errors and not warnings:
        print("Race data check: all good. Restart the app (or just refresh) to see the new days.")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
