"""Data Access: the only module that talks to SQLite or the CSV reference files (NFR-7, NFR-9)."""
import csv
import sqlite3
from pathlib import Path

from flask import current_app, g

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id                INTEGER PRIMARY KEY,
    email             TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash     TEXT NOT NULL,
    failed_logins     INTEGER NOT NULL DEFAULT 0,
    locked_until      TEXT,
    reset_token_hash  TEXT,
    reset_expires     TEXT,
    units             TEXT NOT NULL DEFAULT 'us',
    theme             TEXT NOT NULL DEFAULT 'light',
    created_at        TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS profiles (
    user_id    INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    height_cm  REAL NOT NULL,
    weight_kg  REAL NOT NULL,
    age        INTEGER NOT NULL,
    sex        TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS goals (
    id                 INTEGER PRIMARY KEY,
    user_id            INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    target_weight_kg   REAL NOT NULL,
    target_date        TEXT NOT NULL,
    workouts_per_week  INTEGER NOT NULL,
    maintenance_kcal   INTEGER NOT NULL,
    daily_goal_kcal    INTEGER NOT NULL,
    cap_applied        INTEGER NOT NULL,
    earliest_safe_date TEXT,
    floor_applied      INTEGER NOT NULL,
    active             INTEGER NOT NULL DEFAULT 1,
    created_day        TEXT NOT NULL,
    created_at         TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS foods (
    id        INTEGER PRIMARY KEY,
    name      TEXT NOT NULL,
    serving   TEXT NOT NULL,
    kcal      REAL NOT NULL,
    protein   REAL NOT NULL,
    carbs     REAL NOT NULL,
    fat       REAL NOT NULL,
    owner_id  INTEGER REFERENCES users(id) ON DELETE CASCADE   -- NULL = from foods.csv
);
CREATE INDEX IF NOT EXISTS idx_foods_name ON foods (name COLLATE NOCASE);
CREATE TABLE IF NOT EXISTS exercises (
    id    INTEGER PRIMARY KEY,
    name  TEXT NOT NULL,
    met   REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS entries (
    id            INTEGER PRIMARY KEY,
    user_id       INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    day           TEXT NOT NULL,
    kind          TEXT NOT NULL CHECK (kind IN ('food', 'quick', 'recipe', 'exercise')),
    label         TEXT NOT NULL,
    amount        REAL NOT NULL,
    unit          TEXT NOT NULL,
    unit_kcal     REAL NOT NULL,
    unit_protein  REAL NOT NULL DEFAULT 0,
    unit_carbs    REAL NOT NULL DEFAULT 0,
    unit_fat      REAL NOT NULL DEFAULT 0,
    created_at    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_entries_user_day ON entries (user_id, day);
CREATE TABLE IF NOT EXISTS recipes (
    id                INTEGER PRIMARY KEY,
    user_id           INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name              TEXT NOT NULL,
    portions          INTEGER NOT NULL,
    kcal_per_portion  REAL NOT NULL,
    protein           REAL NOT NULL,
    carbs             REAL NOT NULL,
    fat               REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS recipe_items (
    recipe_id  INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
    food_id    INTEGER NOT NULL REFERENCES foods(id),
    servings   REAL NOT NULL
);
"""


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(app):
    """Create tables, then load the reference CSVs if the tables are empty (NFR-9)."""
    db = sqlite3.connect(app.config["DATABASE"])
    db.executescript(SCHEMA)
    data_dir = Path(app.config["DATA_DIR"])
    if db.execute("SELECT COUNT(*) FROM foods WHERE owner_id IS NULL").fetchone()[0] == 0:
        with open(data_dir / "foods.csv", newline="") as f:
            rows = [(r["name"], r["serving"], float(r["kcal"]), float(r["protein"]),
                     float(r["carbs"]), float(r["fat"])) for r in csv.DictReader(f)]
        db.executemany("INSERT INTO foods (name, serving, kcal, protein, carbs, fat) VALUES (?,?,?,?,?,?)", rows)
    if db.execute("SELECT COUNT(*) FROM exercises").fetchone()[0] == 0:
        with open(data_dir / "exercises.csv", newline="") as f:
            rows = [(r["name"], float(r["met"])) for r in csv.DictReader(f)]
        db.executemany("INSERT INTO exercises (name, met) VALUES (?,?)", rows)
    db.commit()
    db.close()
