# Adding real race days

The Racing Desk reads its races, horses, odds and results from **one file per race day**
in the `data/races/` folder, named by date:

```
data/races/
    2026-05-01.json
    2026-05-02.json
    2026-05-03.json
```

- The name must be the date as `YYYY-MM-DD.json`. The calendar on the site offers exactly
  these days, and opens on the latest one.
- Each day file has the same layout as `races.json` (described below), with every track
  that raced that day. A track can be missing from some days: the racecourse dropdown only
  lists that day's tracks.
- While `data/races/` is empty, the site shows the fictional demo data in `races.json`
  and hides the calendar.

Copy each day from official sources (below).

> **Adding a lot of days?** It's much easier to fill in the two spreadsheets in
> `data/import/` and let `backend/import_races.py` write these files for you.
> See [import/README.md](import/README.md).

## Where to get the information

- **Entries** (runners, program numbers, jockeys, trainers, morning lines):
  the race day's entries on **equibase.com**, or the track's own website / program.
- **Results** (finishing order, final odds): the **results chart** for each race on equibase.com.

Copy the details yourself from those pages. Don't ask an AI to fill in real horses or odds:
it may get them wrong.

## The top of the file

```json
{
  "source": "historical",
  "source_label": "Historical race day: Churchill Downs, 2 May 2026. Source: Equibase",
  "tracks": { ... }
}
```

- `source`: `"historical"` for a real past day, `"demo"` for made-up horses.
- `source_label`: shown on every panel, so say where the data came from. (The panels
  show the date from the file name already.)

## One track

```json
"churchill-downs": {
  "name": "Churchill Downs",
  "races": [ ...one entry per race... ]
}
```

Only include the tracks you have data for. The dropdown shows whatever is here.

## One race

```json
{
  "number": 1,
  "name": "Maiden Special Weight",
  "post_time": "12:45 PM ET",
  "distance": "6 furlongs",
  "surface": "Dirt",
  "class": "Maiden",
  "purse": "$120,000",
  "runners": [ ...one entry per horse... ]
}
```

## One horse

```json
{
  "program": 1,
  "name": "Horse Name",
  "age": 3,
  "sex": "Colt",
  "colour": "Bay",
  "sire": "Sire Name",
  "dam": "Dam Name",
  "trainer": "Trainer Name",
  "jockey": "Jockey Name",
  "form": "2-1-4",
  "morning_line": "5-2",
  "live_odds": "9-5",
  "finish": 1,
  "note": "Optional note shown on the horse's card."
}
```

| Field | Required? | Notes |
|---|---|---|
| `program`, `name` | Yes | |
| `morning_line` | No | Written like `5-2`. Even money is `1-1`. Leave out if your source has none. |
| `live_odds` | No | For a past race, the **final odds** from the results chart. You can copy chart odds exactly as shown, like `3.40` (it means 3.40-1), or write `5-2` style. |
| `finish` | No | `1` for the winner, `2` for second… Use `null` if unknown. |
| `scratched` | No | `true` if the horse was withdrawn. Leave out `finish`. |
| Everything else | No | Leave out anything you don't have; the pages skip it. |

## Check for mistakes

In the terminal, from the project folder:

```
python backend/racing_data.py
```

It checks every day file in `data/races/` and tells you about missing commas, misspelled
fields, odds in the wrong format, files named wrongly and so on. Each message starts with
the file it's about. The same check also runs every time you start the app.
