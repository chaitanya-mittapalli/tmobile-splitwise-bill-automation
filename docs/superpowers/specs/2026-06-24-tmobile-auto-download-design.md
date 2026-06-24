# T-Mobile Bill Auto-Download (v2)

## Context

v1 automates PDF parsing and Splitwise expense posting but requires manually downloading the bill PDF from T-Mobile each month. v2 eliminates that step by automatically logging into T-Mobile on the 2nd of every month, downloading the bill PDF, and placing it in the inbox folder where v1 picks it up.

T-Mobile uses MFA (TOTP authenticator). Full automation is achieved by storing the TOTP secret key and generating codes programmatically via `pyotp` — no human intervention required.

---

## Design

### Schedule

| Job | When | What |
|---|---|---|
| `download_bill.py` | 2nd of every month, 8:00 AM | Login + download PDF to inbox |
| `main.py` (v1, existing) | Daily 9:00 AM | Parse PDF + post to Splitwise |

The 1-hour gap between 8am and 9am gives the download time to complete before v1 runs.

### Credentials

Three new entries added to `~/tmobile-automation/.env`:

```
TMOBILE_EMAIL=your@email.com
TMOBILE_PASSWORD=yourpassword
TMOBILE_TOTP_SECRET=XXXXXXXXXXXXXXXXXXXX
```

The TOTP secret is the text key shown when setting up the authenticator app on T-Mobile. `pyotp.TOTP(secret).now()` generates the current 6-digit code at runtime.

### Chrome Automation (`download_bill.py`)

Uses **Playwright** (headless Chromium) — runs unattended via launchd with no open browser required.

Flow:
1. Check duplicate guard — if inbox or done/ already has a file for current month, exit silently
2. Launch headless Chromium
3. Navigate to `account.t-mobile.com`
4. Fill email → click Next
5. Fill password → click Sign In
6. Detect MFA screen → generate TOTP code → fill it in
7. Navigate to billing page
8. Find the most recent bill PDF link (current month)
9. Download to `~/tmobile-bills/inbox/YYYY-MM-tmobile.pdf`
10. Send macOS notification: "T-Mobile bill downloaded — expenses posting at 9am"
11. Log all steps to `~/tmobile-bills/automation.log`

### Duplicate Guard

Before downloading, check both `inbox/` and `done/` for any file matching the current month (`YYYY-MM`). If found, log "bill already downloaded" and exit. Prevents double-downloads if launchd fires multiple times.

### Error Handling

- Login failure (wrong password) → notify + log error, exit
- MFA code rejected → notify + log error, exit
- Bill not found on billing page → notify + log error, exit
- All errors send a macOS notification so the user knows manual intervention is needed

---

## New Files

```
~/tmobile-automation/
├── download_bill.py          ← new: Playwright login + download
└── requirements.txt          ← add: playwright, pyotp

~/Library/LaunchAgents/
└── com.chaitu.tmobile-download.plist   ← new: fires on 2nd at 8am
```

---

## Verification

1. Run `download_bill.py` manually in non-headless mode (visible browser) to watch the login flow
2. Confirm PDF lands in `~/tmobile-bills/inbox/`
3. Confirm duplicate guard skips re-run
4. Confirm macOS notification fires
5. Let launchd fire on the next 2nd of the month — check `automation.log` the next morning
