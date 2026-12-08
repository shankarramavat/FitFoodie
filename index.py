import os
import sys
import traceback

# Ensure trio/ is on sys.path so app.py can import food and ml_model
TRIO_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "trio")
if TRIO_DIR not in sys.path:
    sys.path.insert(0, TRIO_DIR)

try:
    from app import app
except Exception:
    from flask import Flask

    err_trace = traceback.format_exc()
    app = Flask(__name__)

    @app.route("/", defaults={"path": ""})
    @app.route("/<path:path>")
    def startup_error(path):
        return f"<h1>FitFoodie Startup Error</h1><pre>{err_trace}</pre>", 500

handler = app
