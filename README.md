# CoopTrack

Find co-op and internship postings and track every application on one board.

My SFWRTECH 4SA3 term project.

![The board](docs/screenshots/board.png)

## Features

- **Find jobs**: search job postings, sort them, and save one to your board. Postings come from whichever
  provider `JOB_PROVIDER` names: [Adzuna](https://developer.adzuna.com) (live), a local sample board, or a
  campus board. Several can be searched at once, and the same job on two boards is listed once.
- **Saved searches**: save a search, then check it later and see only the postings you haven't seen before.
  Works with any provider, from the website and the command line.
- **Notes log**: add dated notes to an application (interview feedback, recruiter emails) and read them back
  as a history.
- **Board**: drag applications from Saved to Offer. They only move forward (skipping is fine), anything open
  can go to Rejected, and Offer and Rejected are final.
- **Undo**: every move can be undone, from the toast or the application page.
- **Command line**: `python manage.py cooptrack` does the same things as the website, on the same data.
- **History**: every stage change is saved with the time and whether it came from the website, the CLI or
  a CSV import.
- Table with search and filters, stats, CSV import/export, a demo with sample data, dark mode.

| Find jobs | Application page |
|---|---|
| ![Find jobs](docs/screenshots/jobs.png) | ![Application page](docs/screenshots/detail.png) |

## Run it

Needs Python 3.12+.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # fill in the database URL; for live postings set JOB_PROVIDER=adzuna and the Adzuna keys
python manage.py migrate
bin/tailwind -i assets/app.css -o static/dist/app.css
python manage.py runserver
```

Open http://localhost:8000 and sign up, or click **Try the demo**.

Command line:

```bash
python manage.py cooptrack --user you@example.com list
python manage.py cooptrack --user you@example.com move 12 interview
python manage.py cooptrack --user you@example.com undo 12
python manage.py cooptrack --user you@example.com history 12
python manage.py cooptrack --user you@example.com search "developer co-op" --where Ontario --rank student
python manage.py cooptrack --user you@example.com save s-5
python manage.py cooptrack --user you@example.com note 12 "Recruiter wants a call Friday" --kind recruiter
python manage.py cooptrack --user you@example.com notes 12
python manage.py cooptrack --user you@example.com watch "developer co-op" --where Hamilton
python manage.py cooptrack --user you@example.com check 1      # only postings not shown by an earlier check
python manage.py cooptrack --user you@example.com --provider campus search "developer"   # one run, another provider
```

Choosing the job provider (set in `.env`, read at startup):

```
JOB_PROVIDER=sample          # local stand-in data, no network (default)
JOB_PROVIDER=adzuna          # live postings, needs ADZUNA_APP_ID and ADZUNA_APP_KEY
JOB_PROVIDER=sample,campus   # search several at once; duplicates are removed
```

Tests: `pytest` (and `pytest -m e2e` for the browser tests).

## Architecture

```
tracker/
  domain/        stage rules (State), search ranking (Strategy), undo (Memento)
  services.py    ApplicationService, used by both the website and the CLI
  views.py       website
  management/commands/cooptrack.py   CLI
  providers/     job providers (adzuna, sample, campus), the registry that picks one, and the
                 aggregate that searches several at once
  models.py      database tables
accounts/        sign-in, demo, settings, account deletion
templates/, static/
```

- **Cloud database**: PostgreSQL on Supabase, through the Django ORM.
- **Third-party service**: Adzuna job search REST API, behind a provider interface so it can be swapped
  for another provider by changing `JOB_PROVIDER`.
- **Two interfaces, one implementation**: the website and the CLI both call `ApplicationService`, so the
  rules aren't duplicated.

### Design patterns

- **State** (`tracker/domain/stages.py`): each stage is an object that decides where an application can move
  next and what happens when it's saved.
- **Strategy** (`tracker/domain/ranking.py`): four interchangeable ways to rank search results.
- **Memento** (`tracker/domain/undo.py`): a snapshot is saved before each move so it can be undone. Not covered
  in class; see [Refactoring Guru](https://refactoring.guru/design-patterns/memento).

### Non-functional requirements

- **Traceability**: every stage change writes a history row (stages, time, interface, undo or not) in the same
  transaction as the change. Notes record the interface too.
- **Maintainability**: rules live in the domain package, changes go through one service, and the interfaces
  only handle input and output. Access to a user's data is checked in one place (`tracker/scoping.py`).
