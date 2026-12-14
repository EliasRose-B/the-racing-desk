"""
merge_sources.py - Combine every race data source into the two import spreadsheets.

Sources (in data/sources/):
    at_the_races/races.csv, at_the_races/runners.csv
        The base: every race and horse copied from At The Races
        (same columns as data/import/races.csv and runners.csv).
    race_cards.xlsx
        Your race card workbook (sheet "Race Cards", one row per race, Equibase-style
        charts). Where it has a value it wins over the base. Races only in the
        workbook are added. Replace this file with a newer version whenever you
        add more races, then run this script again.
    race_cards.xlsx, sheet "Pedigrees" (optional)
        One row per horse: foaled, bred, sex, colour, sire, dam, damsire, breeder.
        Filled into every race that horse ran in, from either source.

Rule: a race that appears in the race cards is built from the race cards alone,
except each horse's odds (final odds and favourite tag), which come from At The
Races. Races not in the race cards yet stay as At The Races has them.

Run from the project folder:

    .venv\\Scripts\\python.exe backend\\merge_sources.py
    .venv\\Scripts\\python.exe backend\\import_races.py --source-label "..."

It rewrites data/import/races.csv and runners.csv (keeping the example rows), so
make lasting changes in the sources, not in those two files.
Needs openpyxl:  .venv\\Scripts\\python.exe -m pip install openpyxl
"""

import csv
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCES = ROOT / "data" / "sources"
IMPORT_DIR = ROOT / "data" / "import"
BASE_RACES = SOURCES / "at_the_races" / "races.csv"
BASE_RUNNERS = SOURCES / "at_the_races" / "runners.csv"
RACE_CARDS = SOURCES / "race_cards.xlsx"

RACE_COLUMNS = ["date", "track", "race_number", "race_name", "post_time", "distance", "surface",
                "class", "purse", "track_condition", "winning_time", "win_payoff", "place_payoff",
                "show_payoff", "age_restriction", "sex_restriction", "winning_owner",
                "winning_breeder", "scratches"]
RUNNER_COLUMNS = ["date", "track", "race_number", "program", "horse", "age", "sex", "colour",
                  "sire", "dam", "damsire", "breeder", "bred", "foaled", "trainer", "jockey", "form",
                  "morning_line", "final_odds", "finish", "scratched", "note"]

# Pedigree sheet codes -> words shown on the site
SEX_NAMES = {"F": "Filly", "C": "Colt", "G": "Gelding", "M": "Mare", "H": "Horse", "R": "Ridgling"}
COLOUR_NAMES = {"b": "Bay", "dkb/br": "Dark Bay or Brown", "ch": "Chestnut", "gr/ro": "Grey or Roan",
                "blk": "Black", "ro": "Roan", "gr": "Grey", "br": "Brown"}
BRED_NAMES = {"KY": "Kentucky", "USA": "USA", "IRE": "Ireland", "GB": "Great Britain", "FR": "France",
              "CA": "California", "FL": "Florida", "NY": "New York", "ON": "Ontario", "JPN": "Japan"}

TRACK_IDS = {"churchill downs": "churchill-downs", "belmont park": "belmont", "belmont": "belmont",
             "santa anita": "santa-anita", "santa anita park": "santa-anita"}
TIME_ZONES = {"churchill-downs": "ET", "belmont": "ET", "santa-anita": "PT"}

NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
           "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
           "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventy": 70, "forty": 40}
FRACTIONS = {"half": 2, "halves": 2, "quarter": 4, "quarters": 4, "eighth": 8, "eighths": 8,
             "sixteenth": 16, "sixteenths": 16}

# Scratch reasons that mean the horse was never in the field
NOT_IN_FIELD = {"Also-Eligible"}


def norm(name):
    """Horse names compared without country suffix, case or punctuation."""
    name = re.sub(r"\s*\([A-Z]{2,3}\)\s*$", "", name or "")
    return re.sub(r"[^a-z0-9]", "", name.lower())


def text(value):
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def money(value):
    return f"${float(value):,.2f}" if value not in (None, "") else ""


def us_distance(words):
    """'One And One Sixteenth Miles On The Dirt' -> '1 1/16 miles'."""
    words = re.split(r"\s+-\s+", words)[0]                       # drop "- Originally Scheduled ..."
    words = re.sub(r"\s+On The \w+$", "", words, flags=re.I).lower()
    match = re.match(r"(\w+)(?: and (\w+) (\w+))? (miles?|furlongs?)(?: and (\w+) yards)?$", words)
    if not match or match.group(1) not in NUMBERS:
        return words
    whole, num, frac, unit, yards = match.groups()
    out = str(NUMBERS[whole])
    if num:
        out += f" {NUMBERS.get(num, num)}/{FRACTIONS.get(frac, frac)}"
    unit = unit.rstrip("s") + ("s" if out != "1" else "")
    out = f"{out} {unit}"
    if yards:
        out += f" {NUMBERS.get(yards, yards)} yards"
    return out


def read_base():
    def load(path):
        with open(path, encoding="utf-8-sig", newline="") as f:
            return [row for row in csv.DictReader(f) if row.get("date", "").lower() != "example"]
    races = {(r["date"], r["track"], int(r["race_number"])): r for r in load(BASE_RACES)}
    runners = defaultdict(list)
    for r in load(BASE_RUNNERS):
        runners[(r["date"], r["track"], int(r["race_number"]))].append(r)
    return races, runners


def read_race_cards():
    from openpyxl import load_workbook
    sheet = load_workbook(RACE_CARDS, data_only=True)["Race Cards"]
    header = [text(c.value) for c in sheet[1]]
    rows = []
    for cells in sheet.iter_rows(min_row=2, values_only=True):
        row = dict(zip(header, cells))
        if row.get("Date"):
            rows.append(row)
    return rows


def tidy_name(value):
    """'NOBLE FREUD (USA)' -> 'Noble Freud'; 'GALILEO (IRE)' -> 'Galileo (IRE)'. Mixed case is kept."""
    name = text(value)
    name = re.sub(r"\s*\(USA\)\s*$", "", name)          # US horses: the suffix is implied
    match = re.match(r"^(.*?)(\s*\([A-Z]{2,3}\))?$", name)
    base, suffix = match.group(1), match.group(2) or ""
    if base.isupper():
        words = []
        for w in base.split():
            w = w[:1] + w[1:].lower()
            if w[1:2] == "'":                                  # O'Reilly, D'Arcy (but not Unbridled's)
                w = w[:2] + w[2:3].upper() + w[3:]
            words.append(w)
        base = " ".join(words)
    return base + suffix


def read_pedigrees():
    """{normalised horse name: pedigree fields} from the optional "Pedigrees" sheet."""
    from openpyxl import load_workbook
    book = load_workbook(RACE_CARDS, data_only=True)
    if "Pedigrees" not in book.sheetnames:
        return {}
    sheet = book["Pedigrees"]
    header = [text(c.value) for c in sheet[1]]
    pedigrees = {}
    for cells in sheet.iter_rows(min_row=2, values_only=True):
        row = dict(zip(header, cells))
        if not text(row.get("Horse")) or not text(row.get("Sire")):
            continue                                      # "Not found" rows have no pedigree
        foaled = row.get("Foaled")
        info = {
            "foal_year": foaled.year if hasattr(foaled, "year") else int(foaled) if text(foaled).isdigit() else None,
            "foaled": foaled.date().isoformat() if hasattr(foaled, "date") else text(foaled),
            "bred": BRED_NAMES.get(text(row.get("Bred")).upper(), text(row.get("Bred"))),
            "sex": SEX_NAMES.get(text(row.get("Sex")).upper(), text(row.get("Sex"))),
            "colour": COLOUR_NAMES.get(re.sub(r"\s", "", text(row.get("Color")).lower()), text(row.get("Color"))),
            "sire": tidy_name(row.get("Sire")),
            "dam": tidy_name(row.get("Dam")),
            "damsire": tidy_name(row.get("Damsire")),
            "breeder": text(row.get("Breeder")),
        }
        pedigrees[norm(row["Horse"])] = info
    return pedigrees


def add_pedigrees(runners, pedigrees):
    """Fill pedigree fields into every race a horse ran in. Values already there are kept."""
    matched = set()
    for field in runners.values():
        for runner in field:
            info = pedigrees.get(norm(runner.get("horse")))
            if not info:
                continue
            matched.add(norm(runner["horse"]))
            if info["foal_year"] and not runner.get("age"):
                # Thoroughbreds all turn a year older on January 1
                runner["age"] = str(int(runner["date"][:4]) - info["foal_year"])
            for key in ("sex", "colour", "sire", "dam", "damsire", "breeder", "bred", "foaled"):
                if info[key] and not runner.get(key):
                    runner[key] = info[key]
    return matched


def parse_list(value):
    """'7 - Secret Light , 1 - Jetsetter' -> [('7', 'Secret Light'), ('1', 'Jetsetter')]."""
    out = []
    for part in text(value).split(" , "):
        match = re.match(r"\s*(\w+)\s*-\s*(.+?)\s*$", part)
        if match:
            out.append((match.group(1), match.group(2)))
    return out


def parse_scratches(value):
    """'Glassing (Stewards) , Play Along (Also-Eligible)' -> [('Glassing', 'Stewards'), ...]."""
    out = []
    for part in text(value).split(" , "):
        match = re.match(r"\s*(.+?)\s*\(([^()]*)\)\s*$", part)
        if match:
            out.append((match.group(1), match.group(2)))
        elif part.strip():
            out.append((part.strip(), ""))
    return out


ODDS_NOTES = {"Favourite", "2nd favourite", "Joint favourite", "Joint 2nd favourite",
              "Co-favourite", "Co-2nd favourite"}


def merge_card(card, races, runners):
    """
    A race in the race cards is rebuilt from the race cards alone. The only thing
    kept from At The Races is each horse's odds (final odds and its favourite tag).
    """
    date = card["Date"].date().isoformat() if hasattr(card["Date"], "date") else text(card["Date"])[:10]
    track = TRACK_IDS.get(text(card["Track"]).lower(), text(card["Track"]).lower().replace(" ", "-"))
    number = int(card["Race"])
    key = (date, track, number)
    base_runners = runners.get(key, [])

    # ---- race details ----
    grade = text(card.get("Grade"))
    name = text(card.get("Race Name"))
    listed = " - Listed" in name
    name = re.sub(r"\s*-\s*Listed$", "", name)
    name = re.sub(r"\bS\.$", "Stakes", name)
    race_type = text(card.get("Race Type"))
    race = {"date": date, "track": track, "race_number": str(number)}
    race["race_name"] = (name + (f" (Grade {grade})" if grade else " (Listed)" if listed else "")) if name else race_type
    race["class"] = f"Grade {grade} Stakes" if grade else ("Listed Stakes" if listed else race_type)
    if card.get("Purse ($)"):
        race["purse"] = f"${int(card['Purse ($)']):,}"
    if card.get("Distance"):
        race["distance"] = us_distance(text(card["Distance"]))
    race["surface"] = text(card.get("Surface"))
    post = text(card.get("Post Time (local)"))            # newer workbooks: "1:02 PM" / "11:07 AM"
    if not post and card.get("Post Time (local, PM)"):     # older workbooks: "1:02", always PM
        post = f"{text(card['Post Time (local, PM)'])} PM"
    if post:
        if not re.search(r"\b[AP]M$", post, re.I):
            post += " PM"
        race["post_time"] = f"{post.upper()} {TIME_ZONES.get(track, 'ET')}"
    for column, field in [("track_condition", "Track Condition"), ("winning_time", "Winning Time"),
                          ("age_restriction", "Age Restriction"), ("sex_restriction", "Sex Restriction"),
                          ("winning_owner", "Winning Owner"), ("winning_breeder", "Winning Breeder")]:
        if text(card.get(field)):
            race[column] = text(card[field])
    for column, field in [("win_payoff", "Win $2"), ("place_payoff", "Place $2"), ("show_payoff", "Show $2")]:
        if card.get(field) not in (None, ""):
            race[column] = money(card[field])

    # ---- horses, in order of finish ----
    order = [(text(card.get("Winner Pgm")), text(card.get("Winner")), text(card.get("Winner Jockey"))),
             (text(card.get("2nd Pgm")), text(card.get("2nd")), text(card.get("2nd Jockey"))),
             (text(card.get("3rd Pgm")), text(card.get("3rd")), text(card.get("3rd Jockey")))]
    order = [o for o in order if o[1]] + [(p, h, "") for p, h in parse_list(card.get("Also Ran (pgm - horse, in order of finish)"))]

    trainer = text(card.get("Winning Trainer"))
    dead_heat = "dead heat" in trainer.lower()
    trainers = [t.strip() for t in re.sub(r"\(dead heat\)", "", trainer, flags=re.I).split(" / ")] if trainer else []

    base_by_name = {norm(r["horse"]): r for r in base_runners}
    base_by_program = {r["program"]: r for r in base_runners if not r.get("scratched")}
    field = []
    for position, (program, horse, jockey) in enumerate(order, start=1):
        finish = 1 if dead_heat and position == 2 else position
        runner = {"date": date, "track": track, "race_number": str(number), "program": program,
                  "horse": horse, "jockey": jockey, "finish": str(finish)}
        if position <= len(trainers) and (position == 1 or dead_heat):
            runner["trainer"] = trainers[position - 1]
        base = base_by_name.get(norm(horse)) or base_by_program.get(program)
        if base:                                            # odds only
            runner["final_odds"] = base.get("final_odds", "")
            odds_notes = [n for n in base.get("note", "").split("; ") if n in ODDS_NOTES]
            runner["note"] = "; ".join(odds_notes)
        field.append(runner)
    runners[key] = field

    # Scratched horses: no program number in the race cards, so they're listed on the race
    scratched = [f"{h} ({r})" if r else h for h, r in parse_scratches(card.get("Scratched"))
                 if r not in NOT_IN_FIELD]
    if scratched:
        race["scratches"] = ", ".join(scratched)
    races[key] = race


def write_csv(path, columns, rows):
    examples = []
    if path.exists():
        with open(path, encoding="utf-8-sig", newline="") as f:
            examples = [r for r in csv.DictReader(f) if r.get("date", "").lower() == "example"]
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(examples + rows)


def main():
    races, runners = read_base()
    cards = read_race_cards() if RACE_CARDS.exists() else []
    for card in cards:
        merge_card(card, races, runners)
    pedigrees = read_pedigrees() if RACE_CARDS.exists() else {}
    matched = add_pedigrees(runners, pedigrees)

    keys = sorted(races)
    write_csv(IMPORT_DIR / "races.csv", RACE_COLUMNS, [races[k] for k in keys])
    horse_rows = []
    for k in keys:
        def sort_key(r):
            f = r.get("finish", "")
            return (0 if f.isdigit() else 1, int(f) if f.isdigit() else 0,
                    int(r["program"]) if r.get("program", "").isdigit() else 999)
        horse_rows += sorted(runners[k], key=sort_key)
    write_csv(IMPORT_DIR / "runners.csv", RUNNER_COLUMNS, horse_rows)
    print(f"Merged {len(cards)} race card row(s) into {len(keys)} races and {len(horse_rows)} horses.")
    if pedigrees:
        print(f"Pedigrees: {len(matched)} of {len(pedigrees)} horses in the Pedigrees sheet matched a runner.")
    print("Now run backend\\import_races.py to write the race day files.")


if __name__ == "__main__":
    main()
