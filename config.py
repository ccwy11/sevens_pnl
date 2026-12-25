"""sevens-pnl settings. Secrets come from .env in this folder (never committed)."""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE = Path(__file__).resolve().parent
load_dotenv(BASE / ".env")

# Neon OWNER login: the only login allowed to create or change tables.
DATABASE_URL = os.getenv("DATABASE_URL", "")
DASHBOARD_PASSWORD = os.getenv("DASHBOARD_PASSWORD", "")
