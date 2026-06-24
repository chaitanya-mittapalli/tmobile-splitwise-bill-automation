import os
from datetime import datetime
from pathlib import Path

import pyotp
from dotenv import load_dotenv

BILLS_DIR = Path.home() / "tmobile-bills"
INBOX_DIR = BILLS_DIR / "inbox"
DONE_DIR = BILLS_DIR / "done"
ENV_FILE = Path(__file__).parent / ".env"


def already_downloaded(year: int, month: int) -> bool:
    """Return True if this month's bill PDF exists in inbox or done."""
    pattern = f"{year}-{month:02d}-tmobile.pdf"
    return (INBOX_DIR / pattern).exists() or (DONE_DIR / pattern).exists()


def generate_totp(secret: str) -> str:
    """Generate current 6-digit TOTP code from secret key."""
    return pyotp.TOTP(secret).now()


def pdf_filename(year: int, month: int) -> str:
    """Return the standard PDF filename for a given month."""
    return f"{year}-{month:02d}-tmobile.pdf"
