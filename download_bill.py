import glob
import logging
import os
import subprocess
import sys
import time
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


def _wait_for_download(download_dir: Path, timeout: int = 60) -> Path:
    """Wait for a PDF to finish downloading into download_dir, return its path."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        # .crdownload = in-progress Chrome download
        in_progress = list(download_dir.glob("*.crdownload"))
        pdfs = [p for p in download_dir.glob("*.pdf") if "tmobile" not in p.name.lower()]
        if pdfs and not in_progress:
            # Return the most recently modified PDF
            return max(pdfs, key=lambda p: p.stat().st_mtime)
        time.sleep(1)
    raise TimeoutError(f"PDF did not appear in {download_dir} within {timeout}s")


def download_bill(year: int, month: int, headless: bool = True) -> Path:
    """Log into T-Mobile using undetected Chrome, download bill PDF to inbox."""
    import undetected_chromedriver as uc
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support import expected_conditions as EC
    from selenium.webdriver.support.ui import WebDriverWait

    email = os.environ["TMOBILE_EMAIL"]
    password = os.environ["TMOBILE_PASSWORD"]
    totp_secret = os.environ["TMOBILE_TOTP_SECRET"]
    dest = INBOX_DIR / pdf_filename(year, month)

    options = uc.ChromeOptions()
    # Direct Chrome to save PDFs into inbox instead of opening them
    options.add_experimental_option("prefs", {
        "download.default_directory": str(INBOX_DIR),
        "download.prompt_for_download": False,
        "plugins.always_open_pdf_externally": True,
        "download.directory_upgrade": True,
        "safebrowsing.enabled": True,
    })

    # Detect system Chrome version to avoid ChromeDriver mismatch
    import subprocess as _sp
    _ver = _sp.run(
        ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "--version"],
        capture_output=True, text=True
    ).stdout.strip()
    _major = int(_ver.split()[2].split(".")[0]) if _ver else None
    driver = uc.Chrome(options=options, headless=headless, use_subprocess=True, version_main=_major)
    wait = WebDriverWait(driver, 30)

    try:
        # Navigate to billing — if session cookies exist we skip login
        log.info("Navigating to billing page...")
        driver.get("https://account.t-mobile.com/billing")
        time.sleep(3)

        if "/billing" not in driver.current_url:
            log.info(f"Redirected to {driver.current_url} — logging in...")

            if "signin" not in driver.current_url and "login" not in driver.current_url:
                driver.get("https://account.t-mobile.com/signin/v2/")
                time.sleep(2)

            # Email
            log.info("Entering email...")
            email_field = wait.until(EC.visibility_of_element_located((By.ID, "emailOrPhoneNumberTextBox")))
            email_field.clear()
            email_field.send_keys(email)
            driver.find_element(By.ID, "lp1-next-btn").click()

            # Optional biometric screen
            try:
                pw_link = WebDriverWait(driver, 5).until(
                    EC.element_to_be_clickable((By.PARTIAL_LINK_TEXT, "Log in with password"))
                )
                log.info("Biometric screen — switching to password...")
                pw_link.click()
            except Exception:
                pass

            # Password
            log.info("Entering password...")
            pw_field = wait.until(EC.visibility_of_element_located((By.ID, "passwordTextBox")))
            pw_field.clear()
            pw_field.send_keys(password)
            driver.find_element(By.XPATH, "//button[contains(text(), 'Log in')]").click()

            # TOTP
            try:
                totp_field = WebDriverWait(driver, 10).until(
                    EC.visibility_of_element_located((By.CSS_SELECTOR,
                        "input[placeholder*='code'], input[name*='otp'], "
                        "input[name*='code'], input[autocomplete='one-time-code']"
                    ))
                )
                code = generate_totp(totp_secret)
                log.info(f"Entering TOTP code: {code}")
                totp_field.clear()
                totp_field.send_keys(code)
                driver.find_element(By.XPATH,
                    "//button[contains(text(),'Verify') or contains(text(),'Submit') or contains(text(),'Continue')]"
                ).click()
                time.sleep(3)
            except Exception:
                log.info("No TOTP prompt — continuing")

            log.info("Navigating to billing after login...")
            driver.get("https://account.t-mobile.com/billing")
            time.sleep(3)

        log.info(f"Billing page URL: {driver.current_url}")

        # Find and click the PDF download button/link
        log.info("Looking for bill PDF download link...")
        pdf_btn = wait.until(EC.element_to_be_clickable((By.XPATH,
            "//a[contains(@href,'.pdf')] | //a[contains(text(),'View PDF')] | "
            "//a[contains(text(),'Download')] | //button[contains(text(),'PDF')]"
        )))
        pdf_btn.click()
        log.info("Clicked download — waiting for file...")

        # Wait for Chrome to finish downloading the PDF
        downloaded = _wait_for_download(INBOX_DIR, timeout=60)
        downloaded.rename(dest)
        log.info(f"Downloaded bill to {dest}")

    finally:
        driver.quit()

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
