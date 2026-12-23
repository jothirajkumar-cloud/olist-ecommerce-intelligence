"""Rebuilt local API for the Olist portfolio. No API keys or dataset required for the preview."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "processed" / "olist.sqlite"
HISTORY = DB.with_name("local-history.sqlite")
SHOWCASE = ROOT / "frontend" / "showcase"
