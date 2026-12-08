# OnPace

OnPace is a diet and fitness web app that helps users reach a target weight by a chosen date without losing weight unsafely. CS445 Software Engineering team project, Southeast Missouri State University.

## Team Members

- Mohammad Sarwat
- Ethan Thomas

## Abstract

Users enter their height, weight, age and sex, then set a target weight and date. The app calculates their maintenance calories and a daily calorie goal, capped at a loss of 2 lb per week and never below 1,200 kcal a day. Users then log food and exercise and see how many calories they have left for the day. Development follows our Agile (Scrum) process; see [PROCESS.md](PROCESS.md).

## Features

| Feature | What the user can do | Requirements |
| --- | --- | --- |
| Accounts | Sign up, log in and out; account locks for 15 minutes after 10 wrong passwords; forgot-password reset link | FR-1, FR-2, FR-3, NFR-3, NFR-4 |
| Profile | Height, weight, age and sex in U.S. or metric units | FR-4, FR-5 |
| Goal | Maintenance calories and a daily goal from a target weight and date; 2 lb/week cap with the earliest safe date; 1,200 kcal floor | FR-6 to FR-10, NFR-10 |
| Food log | Search the food table, log servings, quick-log macros, create custom foods (up to 10,000 kcal per serving) | FR-11 to FR-13 |
| Edit / delete | Change or remove any entry from today or the previous 7 days | FR-14 |
| Recipes | Build a recipe from 2+ foods, then log portions in one step | FR-15, FR-16 |
| Exercise | Log minutes of an activity; burn = MET × kg × hours (shown, not added back) | FR-17 |
| Today + history | Goal, eaten, burned, remaining ("Over by N" when negative); any day in the past 30 | FR-18, FR-19 |
| Display | Dark mode and units toggles; layout works down to 360 px | NFR-6 |

## Getting Started

Requires Python 3.10 or newer.

```bash
git clone https://github.com/hVmelt/fitness-app-cs445.git
cd fitness-app-cs445
pip install -r requirements.txt
python3 run.py
```

Open http://127.0.0.1:5000. The SQLite database is created in `instance/fitness.db` on first run, and the food and exercise tables are loaded from `data/foods.csv` and `data/exercises.csv`.

**Password reset emails:** no mail server is set up yet, so the reset link is printed in the terminal running `run.py`. Copy it into the browser.

## Running the Tests

```bash
python3 -m pytest -v                                                      # all 70 tests
python3 -m pytest --cov=fitness --cov-branch --cov-report=term-missing    # coverage
python3 -m pytest -s tests/test_food_search_nfr1.py                       # NFR-1 search timing
```

Unit tests cover the calculator and goal service; `tests/test_api.py` runs every API endpoint against a real SQLite database. Test names carry the test case IDs (TC-01 to TC-11) from our Testing Milestone Lab.

## Architecture

Client/server with a layered Flask API (a modular monolith), as in our architecture milestone.

```
static/                  browser UI (HTML, CSS, JavaScript)
src/fitness/
  app.py                 app factory, wires the modules together
  auth.py                Auth Service: accounts, sessions, lockout, password reset
  api_goals.py           Goal Service: profile + goal endpoints
  api_diary.py           Diary Service: food/exercise search, custom foods, entries
  api_recipes.py         Recipe Service: recipes, logging portions
  api_summary.py         Summary Service: one day's totals
  calorie_calculator.py  Calorie Calculator: all calorie math (no web or database code)
  goal_service.py        goal input validation for UC-5
  db.py                  Data Access: SQLite schema, CSV import
  common.py              shared validation and date helpers
data/                    foods.csv, exercises.csv (edit, then delete instance/fitness.db to reload)
tests/                   pytest suite
```

## API

All endpoints except sign-up, log-in and password reset need a session cookie: 401 when logged out, 403 for another user's data.

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/users` | Sign up |
| POST / DELETE | `/api/sessions` | Log in / log out |
| GET | `/api/me` | Current user, units and theme |
| PUT | `/api/settings` | Change units (`us`, `metric`) or theme (`light`, `dark`) |
| POST | `/api/password-reset`, `/api/password-reset/confirm` | Request and use a reset link |
| GET / PUT | `/api/profile` | Read / save profile |
| POST | `/api/goals` | Set a goal |
| GET | `/api/goals/current` | Active goal |
| GET / POST | `/api/foods` | Search foods (`?q=`) / create a custom food |
| GET | `/api/exercises` | List or search exercises |
| GET / POST | `/api/entries` | List a day's entries / log food, quick macros or exercise |
| PUT / DELETE | `/api/entries/<id>` | Edit / delete an entry |
| GET / POST | `/api/recipes` | List / create recipes |
| PUT / DELETE | `/api/recipes/<id>` | Edit / delete a recipe |
| POST | `/api/recipes/<id>/log` | Log portions of a recipe |
| GET | `/api/summary?date=` | Goal, eaten, burned, remaining for a day |

## Notes

- Food and exercise values in the CSVs are approximate (USDA-style values and the Compendium of Physical Activities). They are estimates, not medical advice.
- "Today" uses the server's date.
- Built with AI assistance (Claude); the team reviews and tests every change.

## Tech Stack

Python, Flask, SQLite, bcrypt, vanilla JavaScript, pytest.
