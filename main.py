#!/usr/bin/env python3
"""
T-Mobile Bill → Splitwise Automation
Drops new PDF in ~/tmobile-bills/inbox/, this script does the rest.
"""

import json
import logging
import os
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

from generate_image import generate_receipt
from parse_pdf import parse_bill
from splitwise_client import post_expense

# ── Paths ─────────────────────────────────────────────────────────────────────
SCRIPT_DIR = Path(__file__).parent
BILLS_DIR = Path.home() / "tmobile-bills"
INBOX_DIR = BILLS_DIR / "inbox"
DONE_DIR = BILLS_DIR / "done"
RECEIPTS_DIR = BILLS_DIR / "receipts"
STATE_FILE = BILLS_DIR / "state.json"
LOG_FILE = BILLS_DIR / "automation.log"
CONFIG_FILE = SCRIPT_DIR / "config.json"
ENV_FILE = SCRIPT_DIR / ".env"

# ── Logging ───────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s  %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler(sys.stdout),
    ],
)
log = logging.getLogger(__name__)


def notify(title: str, message: str) -> None:
    """Send a macOS notification via osascript (no extra dependencies)."""
    import subprocess
    script = f'display notification "{message}" with title "{title}" sound name "default"'
    subprocess.run(["osascript", "-e", script], capture_output=True)


def load_config() -> dict:
    with open(CONFIG_FILE) as f:
        return json.load(f)


def load_state() -> dict:
    if STATE_FILE.exists():
        with open(STATE_FILE) as f:
            return json.load(f)
    return {}


def save_state(state: dict) -> None:
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, indent=2)


def find_inbox_pdf() -> Path | None:
    pdfs = sorted(INBOX_DIR.glob("*.pdf"))
    return pdfs[0] if pdfs else None


_MONTH_NAMES = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}

def month_label(pdf_path: Path) -> str:
    stem = pdf_path.stem.lower()
    # Try "MonthYYYY" format e.g. "SummaryBillMay2026"
    m = re.search(r'(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)(\d{4})', stem)
    if m:
        dt = datetime(_MONTH_NAMES[m.group(1)], int(m.group(2)), 1) if False else \
             datetime(int(m.group(2)), _MONTH_NAMES[m.group(1)], 1)
        return dt.strftime("%B %Y")
    # Try "YYYY-MM" format
    m = re.search(r'(\d{4})[_-](\d{2})', stem)
    if m:
        return datetime(int(m.group(1)), int(m.group(2)), 1).strftime("%B %Y")
    return datetime.now().strftime("%B %Y")


def normalize_phone(number: str) -> str:
    """Strip all non-digit characters from a phone number."""
    return "".join(c for c in number if c.isdigit())


def run(dry_run: bool = False) -> None:
    load_dotenv(ENV_FILE)

    config = load_config()
    state = load_state()

    # Check config is filled in
    if "FILL_IN" in json.dumps(config):
        log.error("config.json still has placeholder values — please fill it in first.")
        sys.exit(1)

    pdf = find_inbox_pdf()
    if not pdf:
        log.info("No PDF found in inbox — nothing to do.")
        return

    # Already processed this PDF?
    if state.get("pdf") == pdf.name and state.get("done"):
        log.info(f"{pdf.name} was already processed. Delete state.json to reprocess.")
        return

    log.info(f"Processing: {pdf.name}")
    label = month_label(pdf)

    # Step 1 — Parse PDF
    log.info("Parsing bill PDF...")
    per_line, totals = parse_bill(pdf)
    if not per_line:
        log.error("No charges extracted from PDF. Run: python parse_pdf.py <file.pdf> --debug")
        sys.exit(1)
    log.info(f"Extracted charges for {len(per_line)} lines: {list(per_line.keys())}")

    # Apply equal plan split: total plan ÷ number of lines
    equal_plan = totals["plan"] / len(per_line) if per_line else 0
    log.info(f"Equal plan share per line: ${equal_plan:.2f} (${totals['plan']:.2f} ÷ {len(per_line)})")
    charges = {
        phone: {
            "plan": equal_plan,
            "equipment": c["equipment"],
            "services": c["services"],
            "one_time": c["one_time"],
        }
        for phone, c in per_line.items()
    }

    # Normalize config phone numbers to digits only
    for expense in config["expenses"]:
        for line in expense["lines"]:
            line["number"] = normalize_phone(line["number"])

    # Step 2 — Generate images + post expenses
    group_id = config["splitwise_group_id"]
    paid_by = config["splitwise_paid_by_user_id"]
    posted_summary = []

    for expense in config["expenses"]:
        name = expense["splitwise_name"]
        owed_by = expense["splitwise_user_id"]
        lines = expense["lines"]

        # Calculate total
        total = 0.0
        for line in lines:
            phone = line["number"]
            if phone not in charges:
                log.warning(f"Phone {phone} ({line['label']}) not found in bill — skipping.")
                continue
            total += sum(charges[phone].values())

        if total == 0:
            log.warning(f"No charges found for {name} — skipping.")
            continue

        # Generate breakdown image
        receipt_filename = f"{pdf.stem}-{name.replace(' ', '_')}.png"
        receipt_path = RECEIPTS_DIR / receipt_filename
        log.info(f"Generating receipt image for {name}...")
        generate_receipt(
            expense_name=name,
            month_label=label,
            lines=lines,
            charges_by_phone=charges,
            out_path=receipt_path,
        )

        # Post to Splitwise
        description = f"{name} - {label} T-Mobile Bill"
        log.info(f"Posting to Splitwise: {description} = ${total:.2f}")
        result = post_expense(
            group_id=group_id,
            paid_by_user_id=paid_by,
            owed_by_user_id=owed_by,
            amount=total,
            description=description,
            receipt_path=receipt_path,
            dry_run=dry_run,
        )
        expense_id = result.get("expense", {}).get("id", "?")
        log.info(f"  → Splitwise expense ID: {expense_id}")
        posted_summary.append(f"{name}: ${total:.2f}")

    # Step 3 — Move PDF to done, update state, notify
    if not dry_run:
        shutil.move(str(pdf), str(DONE_DIR / pdf.name))
        log.info(f"Moved {pdf.name} to done/")
        save_state({"pdf": pdf.name, "done": True, "processed_at": datetime.now().isoformat()})
        if posted_summary:
            notify(
                "T-Mobile ✓ Splitwise updated",
                " | ".join(posted_summary),
            )

    log.info("Done.")


if __name__ == "__main__":
    dry_run = "--dry-run" in sys.argv
    if dry_run:
        log.info("=== DRY RUN MODE — no expenses will be posted ===")
    try:
        run(dry_run=dry_run)
    except Exception as e:
        log.exception("Unexpected error")
        if not dry_run:
            notify("T-Mobile ✗ Automation failed", str(e))
