"""Vercel serverless entrypoint for the MineAssure FastAPI app."""
import os
import sys

# Make the application package importable when Vercel roots the project at apps/api.
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app.main import app  # noqa: E402

# Vercel's Python runtime discovers an ASGI/WSGI callable named ``app``.
__all__ = ["app"]
