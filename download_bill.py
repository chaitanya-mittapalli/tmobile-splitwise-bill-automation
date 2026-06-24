import os
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

BILLS_DIR = Path.home() / "tmobile-bills"
INBOX_DIR = BILLS_DIR / "inbox"
DONE_DIR = BILLS_DIR / "done"
ENV_FILE = Path(__file__).parent / ".env"
