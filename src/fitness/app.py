"""Flask app factory: one deployable, split into feature modules (ADR-1)."""
import os
import secrets
from pathlib import Path

from flask import Flask, jsonify, send_from_directory

from fitness import api_diary, api_goals, api_recipes, api_summary, auth
from fitness.common import ApiError
from fitness.db import close_db, init_db

ROOT = Path(__file__).resolve().parents[2]


def _secret_key(instance: Path) -> str:
    if os.environ.get("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    key_file = instance / "secret_key"
    if not key_file.exists():
        key_file.write_text(secrets.token_hex(32))
    return key_file.read_text().strip()


def create_app(config: dict | None = None) -> Flask:
    app = Flask(__name__, static_folder=str(ROOT / "static"), static_url_path="/static")
    instance = ROOT / "instance"
    instance.mkdir(exist_ok=True)
    app.config.update(
        DATABASE=str(instance / "fitness.db"),
        DATA_DIR=str(ROOT / "data"),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        PERMANENT_SESSION_LIFETIME=60 * 60 * 24 * 14,
    )
    if config:
        app.config.update(config)
    app.config.setdefault("SECRET_KEY", None)
    if not app.config["SECRET_KEY"]:
        app.config["SECRET_KEY"] = _secret_key(instance)

    init_db(app)
    app.teardown_appcontext(close_db)
    app.extensions["email"] = auth.EmailService()
    for module in (auth, api_goals, api_diary, api_recipes, api_summary):
        app.register_blueprint(module.bp)

    @app.errorhandler(ApiError)
    def api_error(err):
        return err.response()

    @app.errorhandler(404)
    def not_found(_err):
        return jsonify({"error": "Not found"}), 404

    @app.errorhandler(405)
    def bad_method(_err):
        return jsonify({"error": "Method not allowed"}), 405

    @app.get("/")
    def index():
        return send_from_directory(app.static_folder, "index.html")

    return app


if __name__ == "__main__":
    create_app().run(debug=True, port=int(os.environ.get("PORT", 5000)))
