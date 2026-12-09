import os
import sys
import traceback

# Ensure trio/ is on sys.path so app.py can import db, food, ml_model, recommender
TRIO_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "trio")
if TRIO_DIR not in sys.path:
    sys.path.insert(0, TRIO_DIR)

try:
    from app import app as _flask_app

    # Normalize /index.py -> / in case any proxy/rewrite forwards the entrypoint path
    class _PathFixMiddleware:
        def __init__(self, wsgi_app):
            self.wsgi_app = wsgi_app

        def __call__(self, environ, start_response):
            if environ.get("PATH_INFO") in ("/index.py", "/api/index", "/api/index.py"):
                environ["PATH_INFO"] = "/"
            return self.wsgi_app(environ, start_response)

    _flask_app.wsgi_app = _PathFixMiddleware(_flask_app.wsgi_app)
    app = _flask_app
except Exception:
    from flask import Flask

    err_trace = traceback.format_exc()
    app = Flask(__name__)

    @app.route("/", defaults={"path": ""})
    @app.route("/<path:path>")
    def startup_error(path):
        return f"<h1>FitFoodie Startup Error</h1><pre>{err_trace}</pre>", 500

handler = app
