"""Start the app locally: python3 run.py  ->  http://127.0.0.1:5000"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

from fitness.app import create_app  # noqa: E402

if __name__ == "__main__":
    create_app().run(debug=os.environ.get("FLASK_DEBUG") == "1", port=int(os.environ.get("PORT", 5000)))
