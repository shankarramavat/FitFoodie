import os
import sys

TRIO_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "trio")
if TRIO_DIR not in sys.path:
    sys.path.insert(0, TRIO_DIR)

from app import app  # noqa: E402

handler = app
