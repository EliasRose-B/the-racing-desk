# The Racing Desk

**An all-in-one horse racing research desk, with Ami, an AI assistant who reads the racecard with you.**

The Racing Desk brings racecards, horse profiles, pedigrees, odds and results for US
thoroughbred racing into one place, and lets you talk them through with Ami, an assistant
powered by Anthropic's Claude. It was built as a solo capstone project.

> **Try it:** the app runs locally: see [Running it locally](#running-it-locally). It's also
> ready to deploy on Render (see [Deploying](#deploying)).

---

## What you can do

| On the desk | What it does |
|---|---|
| **Today's Races** | Every race on the chosen day and track: post time, distance, surface, class, purse, conditions, winner and payoffs. |
| **Horse Profiles** | Each runner's connections, finish and odds, plus pedigree where known: sire, dam, dam's sire, colour, where bred, foaling date and breeder. |
| **Odds & Favourites** | The market for each race: morning line, final odds, favourites, and how the result compared with the odds. |
| **My Notebook** | Private notes for your account, saved in your browser. |
| **Ami** | Ask questions in plain English. She reads the racecard you're looking at, explains racing terms, and won't invent information. She can also read her answers aloud. |

- **Race-day calendar:** 39 race days from **Oct 9 to Nov 29, 2026** at **Churchill Downs,
  Belmont Park and Santa Anita**: 649 races and 5,267 runners.
- **Switch track or day from any panel:** every panel stays in sync.
- **Plans:** Free, Pro and Premium set how many questions you can ask Ami a day, how long
  they can be, and how much of the calendar you see. Pricing is a demo: no payment is taken.
- **Settings:** your plan, and a switch for Ami's voice.

## How it's built

```text
Browser (HTML, CSS, vanilla JavaScript)
   │  fetch /api/...
   ▼
Flask backend (backend/app.py)
   ├── users.py         accounts, sign-in, login lockout  ──►  SQLite (data/racing_desk.db)
   ├── limits.py        Ami question limits               ──►  SQLite
   ├── plans.py         Free / Pro / Premium
   ├── racing_data.py   loads and checks the race files   ◄──  data/races/YYYY-MM-DD.json
   └── ami.py           Ami's persona + racecard          ──►  Claude API (Anthropic)
```

- **Backend:** Python 3.13, Flask, gunicorn in production.
- **Frontend:** plain HTML, CSS and JavaScript, with no framework or build step.
- **AI:** the Anthropic Python SDK. Ami is sent the racecard being viewed with every
  question, so her answers are grounded in the real data.
- **Database:** SQLite for accounts, plans and usage.
- **Hosting:** Render, set up by [render.yaml](render.yaml).

### Security

- Passwords are hashed. Sign-in is locked for 5 minutes after 5 failed attempts.
- Sign-up is throttled per address and can require an invite code.
- Ami is limited per minute, per day by plan, and site-wide per day, so nobody can run
  up the API bill. Question length is checked on the server too.
- Security headers include a strict Content Security Policy, and no inline scripts are
  allowed. Requests over 256 KB are refused.
- Error details stay in the server log and are never shown to visitors.
- Production mode adds HTTPS-only cookies and HSTS, and refuses to start without a
  secret key.

## Where the data comes from

The race data is **historical**: real races, copied by hand rather than scraped.

| Source | Used for |
|---|---|
| Equibase race charts, in a race card workbook | Races, results, finishing order, jockeys, payoffs, scratches |
| At The Races | Final odds and favourites (November), and Belmont Park's Nov 7 card |
| Pedigree Query and Equibase horse profiles | Pedigrees for 241 horses |

Two scripts turn the sources into the day files the site reads:

```text
data/sources/  ──merge_sources.py──►  data/import/*.csv  ──import_races.py──►  data/races/*.json
```

`import_races.py` checks every row before writing anything. It points to the exact file,
row and column of any mistake, and catches the usual Excel mix-ups, such as odds turned
into dates. See [data/import/README.md](data/import/README.md) for the full guide.

**Known gaps:** October races have no odds, and about 6% of runners have a pedigree.

## Running it locally

You need Python 3.13 and an Anthropic API key. In PowerShell, from the project folder:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env
```

Fill in `ANTHROPIC_API_KEY` and `SECRET_KEY` in `.env`; the file explains each setting.
Then start the app:

```powershell
cd backend; ..\.venv\Scripts\python.exe app.py
```

Open http://localhost:5000 and create an account.

To rebuild the race data after changing the sources (needs `pip install openpyxl` once):

```powershell
.venv\Scripts\python.exe backend\merge_sources.py
.venv\Scripts\python.exe backend\import_races.py
```

## Deploying

On [render.com](https://render.com): **New → Blueprint**, pick this repository, and fill in
`ANTHROPIC_API_KEY` and `SIGNUP_CODE` when asked. Render reads [render.yaml](render.yaml)
and generates the secret key itself.

On Render's free plan the server sleeps when idle, so the first visit takes about a minute.
Accounts are also wiped on every redeploy, because the database lives on temporary disk.

## Project layout

```text
backend/        Flask app, Ami, accounts, plans, limits, race data, import scripts
frontend/       index.html (the desk), login.html, pricing.html, script.js, style.css
data/races/     one JSON file per race day: what the site reads
data/sources/   the original spreadsheets the race days are built from
data/import/    the intermediate spreadsheets and the import guide
plan.md         the original capstone plan
```

## Responsible gambling

The Racing Desk is a research tool. Ami explains and analyses, but never presents a
prediction as certain. If you bet, bet only what you can afford to lose.
