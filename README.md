# T-Mobile Bill → Splitwise Automation

Automatically splits a T-Mobile family plan bill and posts expenses to Splitwise — one expense per person/family group, with an itemized breakdown image attached.

**Drop the PDF in a folder. Next morning, Splitwise is updated.**

---

## How It Works

1. You (or the v2 downloader) drop the monthly T-Mobile bill PDF into `~/tmobile-bills/inbox/`
2. A macOS launchd job runs `main.py` daily at 9am
3. The script parses per-line charges from the PDF, groups them by person, generates a breakdown image, and posts each expense to Splitwise
4. The PDF is moved to `~/tmobile-bills/done/` and won't be processed again

Each expense shows exactly what each line was charged for across 4 categories: plan, equipment, services, and one-time charges.

---

## Requirements

- macOS (uses launchd + osascript notifications)
- Python 3.12+
- A T-Mobile family plan bill PDF
- A [Splitwise API key](https://secure.splitwise.com/apps)

---

## Setup

### 1. Clone the repo

```bash
git clone https://github.com/chaitanya-mittapalli/tmobile-splitwise-bill-automation.git
cd tmobile-splitwise-bill-automation
```

### 2. Install dependencies

```bash
pip3 install -r requirements.txt
```

### 3. Create the bills directory structure

```bash
mkdir -p ~/tmobile-bills/inbox ~/tmobile-bills/done ~/tmobile-bills/receipts
```

### 4. Set up credentials

```bash
cp .env.example .env
```

Edit `.env` and fill in your Splitwise API key:

```
SPLITWISE_API_KEY=your_splitwise_api_key_here
```

Get your API key at [secure.splitwise.com/apps](https://secure.splitwise.com/apps) → register a new app → copy the API key.

### 5. Configure your bill split

```bash
cp config.example.json config.json
```

Edit `config.json` with your phone numbers and Splitwise user/group IDs:

```json
{
  "splitwise_group_id": "12345",
  "splitwise_paid_by_user_id": "67890",
  "expenses": [
    {
      "splitwise_name": "John Family",
      "splitwise_user_id": "11111",
      "lines": [
        { "number": "+1XXXXXXXXXX", "label": "John" },
        { "number": "+1XXXXXXXXXX", "label": "John Wife" }
      ]
    },
    {
      "splitwise_name": "Jane",
      "splitwise_user_id": "22222",
      "lines": [
        { "number": "+1XXXXXXXXXX", "label": "Jane" }
      ]
    }
  ]
}
```

**How to find Splitwise IDs:**
- Group ID: open your group in Splitwise web → the number in the URL (`/groups/12345`)
- User ID: `curl -H "Authorization: Bearer YOUR_API_KEY" https://secure.splitwise.com/api/v3.0/get_friends` → find each person's `id`
- Your own user ID: `curl -H "Authorization: Bearer YOUR_API_KEY" https://secure.splitwise.com/api/v3.0/get_current_user`

### 6. Test it manually

Drop your T-Mobile bill PDF into `~/tmobile-bills/inbox/` named as `YYYY-MM-tmobile.pdf` (e.g. `2026-06-tmobile.pdf`), then run:

```bash
python3 main.py --dry-run   # preview what would be posted
python3 main.py             # actually post to Splitwise
```

### 7. Schedule it with launchd (runs daily at 9am)

Create `~/Library/LaunchAgents/com.yourname.tmobile-automation.plist`:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>com.yourname.tmobile-automation</string>

  <key>ProgramArguments</key>
  <array>
    <string>/usr/bin/python3</string>
    <string>/path/to/tmobile-split-bill-automation/main.py</string>
  </array>

  <key>StartCalendarInterval</key>
  <dict>
    <key>Hour</key>
    <integer>9</integer>
    <key>Minute</key>
    <integer>0</integer>
  </dict>

  <key>StandardOutPath</key>
  <string>/Users/yourname/tmobile-bills/automation.log</string>
  <key>StandardErrorPath</key>
  <string>/Users/yourname/tmobile-bills/automation.log</string>

  <key>RunAtLoad</key>
  <false/>
</dict>
</plist>
```

Load it:

```bash
launchctl load ~/Library/LaunchAgents/com.yourname.tmobile-automation.plist
```

If the Mac was asleep at 9am, launchd fires the job on next wake.

---

## File Structure

```
~/tmobile-bills/
├── inbox/        ← drop new PDF here
├── done/         ← processed PDFs moved here
├── receipts/     ← generated breakdown PNGs
├── state.json    ← tracks processed files
└── automation.log
```

---

## Folder Conventions

PDFs must be named `YYYY-MM-tmobile.pdf` (e.g. `2026-06-tmobile.pdf`). The script uses the filename to detect duplicates across runs.

---

## License

MIT
