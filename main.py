"""Backward-compatible startup: python -m uvicorn main:app --reload."""
from querymind.api import api as app
