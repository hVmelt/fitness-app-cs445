# Fitness App

A diet and fitness web app that helps users reach a target weight by a chosen date without losing weight unsafely. CS445 Software Engineering team project, Southeast Missouri State University.

## Team Members

- Mohammad Sarwat
- Ethan Thomas

## Abstract

Users enter their height, weight, age and sex, then set a target weight and date. The app calculates their maintenance calories and a daily calorie goal, capped at a loss of 2 lb per week and never below 1,200 kcal a day. Users then log food and exercise and see how many calories they have left for the day. The first release focuses on goal setting and tracking; more features are added sprint by sprint under our Agile (Scrum) process. See [PROCESS.md](PROCESS.md).

## Current Status

Built so far: the calculation and validation core, with automated tests.

| Module | What it does | Requirements |
| --- | --- | --- |
| `src/fitness/calorie_calculator.py` | BMR (Mifflin–St Jeor), maintenance calories, daily goal, 2 lb/week cap, 1,200 kcal floor | FR-6, FR-8, FR-9, FR-10, NFR-11 |
| `src/fitness/goal_service.py` | Validates goal input (target weight 50–700 lb, date 1–104 weeks ahead, 0–7 workouts/week), then calculates and stores the goal | FR-7, UC-5 |
| `src/fitness/food_repository.py` | Food search on a SQLite table (2+ letters, up to 20 results) | FR-11, NFR-1 |

Not built yet: the web UI, accounts and login, food/exercise logging screens, recipes, and the dashboard.

## Project Structure

```
src/fitness/        application code
tests/              pytest test suite
pytest.ini          test configuration
docs/               course documents (SRS, design milestone, test lab)
PROCESS.md          development process
```

## Getting Started

Requires Python 3.10 or newer.

```bash
git clone https://github.com/hVmelt/fitness-app-cs445.git
cd fitness-app-cs445
pip install pytest pytest-cov
```

## Running the Tests

```bash
# all tests, verbose
python3 -m pytest -v

# coverage, including branches
python3 -m pytest --cov=fitness --cov-branch --cov-report=term-missing

# NFR-1 search timing (prints the measured times)
python3 -m pytest -s tests/test_food_search_nfr1.py
```

Test names include the test case IDs (TC-01 to TC-11) from our Testing Milestone Lab, so each test traces back to a requirement in the SRS.

## Tech Stack

- Python, pytest
- SQLite
- Planned: Flask REST API with a browser front end (see the architecture milestone)
