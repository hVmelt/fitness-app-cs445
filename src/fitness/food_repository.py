"""Food search for FR-11 / NFR-1: foods.csv rows imported into an indexed SQLite table."""
import sqlite3


class FoodRepository:
    def __init__(self, rows):
        self.db = sqlite3.connect(":memory:")
        self.db.execute("CREATE TABLE foods (name TEXT, kcal REAL)")
        self.db.execute("CREATE INDEX idx_foods_name ON foods (name COLLATE NOCASE)")
        self.db.executemany("INSERT INTO foods VALUES (?, ?)", rows)

    def search(self, text: str, limit: int = 20):
        if len(text) < 2:
            return []
        cur = self.db.execute(
            "SELECT name, kcal FROM foods WHERE name LIKE ? ORDER BY name LIMIT ?",
            (f"%{text}%", limit))
        return cur.fetchall()
