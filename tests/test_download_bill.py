# tests/test_download_bill.py
from pathlib import Path
from unittest.mock import patch


def test_already_downloaded_in_inbox(tmp_path):
    inbox = tmp_path / "inbox"
    done = tmp_path / "done"
    inbox.mkdir()
    done.mkdir()
    (inbox / "2026-06-tmobile.pdf").touch()

    from download_bill import already_downloaded
    with patch("download_bill.INBOX_DIR", inbox), patch("download_bill.DONE_DIR", done):
        assert already_downloaded(2026, 6) is True


def test_already_downloaded_in_done(tmp_path):
    inbox = tmp_path / "inbox"
    done = tmp_path / "done"
    inbox.mkdir()
    done.mkdir()
    (done / "2026-06-tmobile.pdf").touch()

    from download_bill import already_downloaded
    with patch("download_bill.INBOX_DIR", inbox), patch("download_bill.DONE_DIR", done):
        assert already_downloaded(2026, 6) is True


def test_not_yet_downloaded(tmp_path):
    inbox = tmp_path / "inbox"
    done = tmp_path / "done"
    inbox.mkdir()
    done.mkdir()

    from download_bill import already_downloaded
    with patch("download_bill.INBOX_DIR", inbox), patch("download_bill.DONE_DIR", done):
        assert already_downloaded(2026, 6) is False


def test_generate_totp_returns_six_digits():
    from download_bill import generate_totp
    code = generate_totp("JBSWY3DPEHPK3PXP")
    assert len(code) == 6
    assert code.isdigit()


def test_pdf_filename_format():
    from download_bill import pdf_filename
    assert pdf_filename(2026, 6) == "2026-06-tmobile.pdf"
    assert pdf_filename(2026, 12) == "2026-12-tmobile.pdf"
    assert pdf_filename(2026, 1) == "2026-01-tmobile.pdf"
