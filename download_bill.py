import logging
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pyotp
from dotenv import load_dotenv

BILLS_DIR = Path.home() / "tmobile-bills"
INBOX_DIR = BILLS_DIR / "inbox"
DONE_DIR = BILLS_DIR / "done"
ENV_FILE = Path(__file__).parent / ".env"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s  %(message)s",
    handlers=[
        logging.FileHandler(BILLS_DIR / "automation.log"),
        logging.StreamHandler(sys.stdout),
    ],
)
log = logging.getLogger(__name__)


def notify(title: str, message: str) -> None:
    script = f'display notification "{message}" with title "{title}" sound name "default"'
    subprocess.run(["osascript", "-e", script], capture_output=True)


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


def download_bill(year: int, month: int, headless: bool = True) -> Path:
    """Log into T-Mobile, download current bill PDF, save to inbox."""
    from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout

    email = os.environ["TMOBILE_EMAIL"]
    password = os.environ["TMOBILE_PASSWORD"]
    totp_secret = os.environ["TMOBILE_TOTP_SECRET"]
    dest = INBOX_DIR / pdf_filename(year, month)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        context = browser.new_context(accept_downloads=True)
        page = context.new_page()

        # Login: email
        log.info("Navigating to T-Mobile login...")
        page.goto("https://account.t-mobile.com/signin/v2/")
        page.wait_for_load_state("networkidle")
        page.fill('input[type="email"], input[name="email"], input[placeholder*="phone"], input[placeholder*="Email"]', email)
        page.click('button:has-text("Next"), input[type="submit"]')
        page.wait_for_load_state("networkidle")

        # Login: password
        log.info("Entering password...")
        page.fill('input[type="password"]', password)
        page.click('button:has-text("Sign in"), button:has-text("Log in"), input[type="submit"]')
        page.wait_for_load_state("networkidle")

        # MFA: TOTP
        log.info("Checking for MFA prompt...")
        try:
            page.wait_for_selector(
                'input[placeholder*="code"], input[name*="otp"], input[name*="code"], input[autocomplete="one-time-code"]',
                timeout=8000
            )
            code = generate_totp(totp_secret)
            log.info(f"Entering TOTP code: {code}")
            page.fill(
                'input[placeholder*="code"], input[name*="otp"], input[name*="code"], input[autocomplete="one-time-code"]',
                code
            )
            page.click('button:has-text("Verify"), button:has-text("Submit"), button:has-text("Continue")')
            page.wait_for_load_state("networkidle")
        except PWTimeout:
            log.info("No MFA prompt detected — continuing")

        # Navigate to billing
        log.info("Navigating to billing page...")
        page.goto("https://account.t-mobile.com/billing")
        page.wait_for_load_state("networkidle")

        # Download PDF
        log.info("Looking for bill PDF download link...")
        with page.expect_download(timeout=30000) as download_info:
            page.click(
                'a[href*=".pdf"], a:has-text("View PDF"), a:has-text("Download"), button:has-text("PDF")',
                timeout=15000
            )
        download = download_info.value
        download.save_as(dest)
        log.info(f"Downloaded bill to {dest}")

        browser.close()

    return dest


def run(headless: bool = True) -> None:
    load_dotenv(ENV_FILE)
    now = datetime.now()
    year, month = now.year, now.month

    if already_downloaded(year, month):
        log.info(f"Bill for {year}-{month:02d} already in inbox or done — skipping.")
        return

    log.info(f"Starting T-Mobile bill download for {year}-{month:02d}...")
    try:
        path = download_bill(year, month, headless=headless)
        notify("T-Mobile ✓ Bill downloaded", "Saved to inbox — expenses post at 9am")
    except Exception as e:
        log.exception("Download failed")
        notify("T-Mobile ✗ Download failed", str(e))
        raise


if __name__ == "__main__":
    headed = "--headed" in sys.argv
    run(headless=not headed)
