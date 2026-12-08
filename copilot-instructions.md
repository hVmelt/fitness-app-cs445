# Diet and Fitness Web App spec (read before every change)

Users set a weight goal, log food, and see calories remaining.

## Stack

- Python with Flask, a JSON API under /api/. SQLite database file.

- Packages: auth/, goals/, diary/, recipes/, summary/, calc/, data/.

- foods.csv and exercises.csv import into indexed tables at start.

- Tests: pytest, using Flask's test client for API tests and pytest-cov
  for coverage (calc/ must stay at or above 90% line coverage, NFR-11).

## Architecture rules (do not change)

- Client/server plus layered: services -> CalorieCalculator ->

  Data Access -> SQLite. Each layer calls only the one below.

- CalorieCalculator takes and returns plain numbers. No database or

  HTTP imports (NFR-11). MAX_LOSS_LB_PER_WEEK = 2.0 and

  MIN_DAILY_KCAL = 1200 are defined once there.

- Services never write SQL; they call IRepository.

- Every write commits before the API returns success (NFR-7).

- Another user's data gets 403 (NFR-4). Until sign-in exists, the

  session returns one fixed test user, in development only.

## NFRs

- NFR-1: food search shows results within 1 s with 10,000 foods.

- NFR-2: the Dashboard updates within 1 s.

- NFR-4: another user's data returns 403 with no data.

## Slice 1: Set a weight goal (UC-5, FR-6 to FR-10)

- GET and PUT /api/profile; POST /api/goals; GET /api/goals/current.

- UI: GoalScreen. If there is no profile yet, it asks for height,

  weight, age, and sex first.

Acceptance criteria:

- AC-G1: Given a profile and a target 10 lb lower in 10 weeks, when

  the user submits, then the goal saves and the screen shows the

  daily calorie goal and 1.0 lb per week.

- AC-G2: Given a target that needs more than 2.0 lb per week, when

  the user submits, then the rate is capped at 2.0 and the earliest

  safe date shows (FR-9).

- AC-G3: Given a calculated goal below 1,200 kcal, when the user

  submits, then 1,200 is used and a notice says so (FR-10).

- AC-G4: Given a target date under 1 or over 104 weeks away, or

  workouts outside 0 to 7, then the API returns 422 naming each

  field and its allowed range, and nothing saves (FR-7).

- AC-G5: Given a target weight higher than the current weight, when the
  user submits, then the goal saves with daily goal = maintenance +
  (lb to gain × 3,500 ÷ days), the 2.0 lb/week cap does not apply, the
  1,200 kcal floor still applies, and the screen shows the weekly gain
  (FR-8).

## Slice 2: Log food and see what's left (FR-11 to FR-14, FR-18)

- GET /api/foods?q=, POST/PUT/DELETE /api/entries,

  GET /api/summary?date=.

- UI: food search, a diary for today, and the Dashboard.

Acceptance criteria:

- AC-D1: Given the user types "chi", when results load, then

  matching foods from foods.csv show within 1 s (NFR-1).

- AC-D2: Given the user logs 2 servings of a 250 kcal food today,

  then the Dashboard shows 500 eaten and the goal minus 500 left.

- AC-D3: Given the user edits that entry to 1 serving, then the

  Dashboard shows 250 eaten within 1 s (NFR-2).

- AC-D4: Given another user's entry ID, when the user requests it,

  then the API returns 403 and no data (NFR-4).

- AC-D5: Given only one letter typed in food search, then the API
  returns 200 with an empty list without running a query, and the UI
  shows no results until 2 or more letters are typed (FR-11).

## Conventions

- Name each test with its AC-ID. Mark Arrange, Act, Assert.

- If this spec doesn't answer a question, ask me. Don't guess.
