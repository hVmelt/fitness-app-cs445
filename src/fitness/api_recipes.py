"""Recipe Service API: create, list, edit, delete and log recipes (FR-15, FR-16)."""
from flask import Blueprint, g, jsonify, request

from fitness.api_diary import add_entry, check_amount, entry_day, entry_json, visible_food
from fitness.auth import login_required, owned_row
from fitness.common import ApiError, number
from fitness.db import get_db

bp = Blueprint("recipes", __name__, url_prefix="/api")


def recipe_json(row):
    items = get_db().execute("""SELECT f.id, f.name, f.serving, ri.servings FROM recipe_items ri
                                JOIN foods f ON f.id = ri.food_id WHERE ri.recipe_id = ?""", (row["id"],)).fetchall()
    return {"id": row["id"], "name": row["name"], "portions": row["portions"],
            "per_portion": {"kcal": round(row["kcal_per_portion"]), "protein": round(row["protein"], 1),
                            "carbs": round(row["carbs"], 1), "fat": round(row["fat"], 1)},
            "items": [{"food_id": i["id"], "name": i["name"], "serving": i["serving"], "servings": i["servings"]}
                      for i in items]}


def read_recipe_body():
    """Validate a recipe and work out its per-portion nutrition (FR-15)."""
    body = request.get_json(silent=True) or {}
    errors = []
    name = (body.get("name") or "").strip()
    if not 1 <= len(name) <= 80:
        errors.append({"field": "name", "message": "Enter a recipe name (up to 80 characters)"})
    portions = number(body, "portions", 1, 50, "1–50 portions", errors, integer=True)
    items = body.get("items") or []
    if len(items) < 2:
        errors.append({"field": "items", "message": "Add at least 2 ingredients"})
    totals = {"kcal": 0.0, "protein": 0.0, "carbs": 0.0, "fat": 0.0}
    clean = []
    for i, item in enumerate(items):
        servings = check_amount("food", item, "servings", errors)
        food = visible_food(item.get("food_id"))
        if servings is not None:
            clean.append((food["id"], servings))
            for k in totals:
                totals[k] += food[k] * servings
    if errors:
        raise ApiError(422, "Please fix the highlighted fields", errors)
    return name, portions, clean, {k: v / portions for k, v in totals.items()}


def save_items(recipe_id, items):
    db = get_db()
    db.execute("DELETE FROM recipe_items WHERE recipe_id = ?", (recipe_id,))
    db.executemany("INSERT INTO recipe_items (recipe_id, food_id, servings) VALUES (?,?,?)",
                   [(recipe_id, f, s) for f, s in items])


@bp.get("/recipes")
@login_required
def list_recipes():
    rows = get_db().execute("SELECT * FROM recipes WHERE user_id = ? ORDER BY name", (g.user_id,)).fetchall()
    return jsonify([recipe_json(r) for r in rows])


@bp.post("/recipes")
@login_required
def create_recipe():
    name, portions, items, per = read_recipe_body()
    db = get_db()
    cur = db.execute("""INSERT INTO recipes (user_id, name, portions, kcal_per_portion, protein, carbs, fat)
                        VALUES (?,?,?,?,?,?,?)""", (g.user_id, name, portions, per["kcal"], per["protein"],
                                                    per["carbs"], per["fat"]))
    save_items(cur.lastrowid, items)
    db.commit()
    return jsonify(recipe_json(db.execute("SELECT * FROM recipes WHERE id = ?", (cur.lastrowid,)).fetchone())), 201


@bp.put("/recipes/<int:recipe_id>")
@login_required
def update_recipe(recipe_id):
    owned_row("recipes", recipe_id)
    name, portions, items, per = read_recipe_body()
    db = get_db()
    db.execute("""UPDATE recipes SET name=?, portions=?, kcal_per_portion=?, protein=?, carbs=?, fat=?
                  WHERE id=?""", (name, portions, per["kcal"], per["protein"], per["carbs"], per["fat"], recipe_id))
    save_items(recipe_id, items)
    db.commit()   # entries already logged keep their own copied values (FR-16)
    return jsonify(recipe_json(db.execute("SELECT * FROM recipes WHERE id = ?", (recipe_id,)).fetchone()))


@bp.delete("/recipes/<int:recipe_id>")
@login_required
def delete_recipe(recipe_id):
    owned_row("recipes", recipe_id)
    db = get_db()
    db.execute("DELETE FROM recipes WHERE id = ?", (recipe_id,))
    db.commit()
    return "", 204


@bp.post("/recipes/<int:recipe_id>/log")
@login_required
def log_recipe(recipe_id):
    r = owned_row("recipes", recipe_id)
    body = request.get_json(silent=True) or {}
    errors = []
    portions = check_amount("recipe", body, "portions", errors)
    if errors:
        raise ApiError(422, "Please fix the highlighted fields", errors)
    row = add_entry(entry_day(body), "recipe", r["name"], portions, "portion",
                    r["kcal_per_portion"], r["protein"], r["carbs"], r["fat"])
    return jsonify(entry_json(row)), 201
