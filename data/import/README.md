# Importing a month of race data

Copy the races into two spreadsheets, then one command turns them into the
day files the site reads (`data/races/2026-11-01.json` and so on).

| File | One row per… |
|---|---|
| `races.csv` | race (date, track, race number, conditions) |
| `runners.csv` | horse in a race (odds, connections, finishing position) |

A horse is matched to its race by **date + track + race_number**, so those
three columns must be the same in both files.

The first rows in each file are examples dated `example`. They're skipped,
so you can keep them for reference or delete them.

## Before you type anything (Excel / Google Sheets)

Excel "helpfully" turns odds like `5-2` into dates (5 Feb) and dates like
`2026-11-01` into its own format. To stop it:

1. Open the file, select **every column** (click the corner above row 1).
2. **Excel:** right-click → Format Cells → **Text** → OK.
   **Google Sheets:** Format → Number → **Plain text**.
3. Then type or paste your data.

When saving from Excel choose **CSV UTF-8 (Comma delimited)**, so names with
accents (e.g. José Ortiz) survive. If something does get changed, the import
command points to the exact row and column to fix.

## races.csv

| Column | Example | Notes |
|---|---|---|
| `date` | `2026-11-01` | Always year-month-day |
| `track` | `churchill-downs` | `belmont`, `santa-anita` or `churchill-downs` (another track: any id like `aqueduct`) |
| `race_number` | `1` | |
| `race_name` | `Maiden Special Weight` | |
| `post_time` | `12:45 PM ET` | |
| `distance` | `6 furlongs` | |
| `surface` | `Dirt` | |
| `class` | `Maiden` | |
| `purse` | `$120,000` | |

Every column is required.

## runners.csv

| Column | Required? | Example | Notes |
|---|---|---|---|
| `date`, `track`, `race_number` | Yes | `2026-11-01`, `churchill-downs`, `1` | Must match a row in races.csv |
| `program` | Yes | `1` or `1A` | |
| `horse` | Yes | `Copper Lantern` | |
| `morning_line` | No (keep the column) | `5-2` | `5/2` and `5 to 2` work too. Even money is `1-1`. Leave empty if your source has none |
| `final_odds` | No | `3.40` | From the results chart; `3.40` means 3.40-1 |
| `finish` | No | `1` | 1 for the winner, 2 for second… |
| `scratched` | No | `yes` | Leave `finish` and `final_odds` empty for scratched horses |
| `age`, `sex`, `colour`, `sire`, `dam`, `trainer`, `jockey`, `form`, `note` | No | | Leave empty if you don't have it |

## Where to get it

- **Entries** (programs, horses, jockeys, trainers, morning lines): the day's
  entries on equibase.com or the track's website.
- **Results** (finish, final odds): each race's results chart on equibase.com.

Copy the details yourself. Don't ask an AI to fill in real horses or odds.

Not every track races every day, and a track may not race at all in a given
month, so check each track's racing calendar first.

## Turning the spreadsheets into day files

From the project folder:

```
.venv\Scripts\python.exe backend\import_races.py --check
```

checks everything without writing anything. When it says the spreadsheets
look good, run it for real:

```
.venv\Scripts\python.exe backend\import_races.py
```

It writes one file per day into `data/races/` (replacing those days if they
already exist; other days are left alone) and runs the usual race data check.
You can import part of the month, keep adding rows, and run it again.

## Combining sources (At The Races + race cards)

`races.csv` and `runners.csv` are now **built** from the files in `data/sources/`,
so make lasting changes there:

| Source | What it holds |
|---|---|
| `sources/at_the_races/races.csv`, `runners.csv` | Every race and horse from At The Races (base layer) |
| `sources/race_cards.xlsx` | Your race card workbook (sheet "Race Cards"), Equibase charts. Optional sheet "Pedigrees" (one row per horse: Foaled, Bred, Sex, Color, Sire, Dam, Damsire, Breeder) fills in every race that horse ran in. |

**Rule:** a race that is in the race cards is built from the race cards alone; the only thing
kept from At The Races is each horse's odds (final odds and favourite tag). Races not in the
race cards yet stay exactly as At The Races has them. So until a race card row has a field
(say, jockeys for 4th place down, or ages), covered races show it blank.

To add more, save the newer workbook over `sources/race_cards.xlsx`, then:

```
.venv\Scripts\python.exe -m pip install openpyxl     (once)
.venv\Scripts\python.exe backend\merge_sources.py
.venv\Scripts\python.exe backend\import_races.py --source-label "Historical race data. Sources: Equibase race cards; odds and uncovered races from At The Races"
```

Optional race columns the importer now carries into the day files: `track_condition`,
`winning_time`, `win_payoff`, `place_payoff`, `show_payoff`, `age_restriction`,
`sex_restriction`, `winning_owner`, `winning_breeder`, `scratches` (scratched horses with
no program number).
