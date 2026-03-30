# reviewUnbomb
Review unbomb yourself with this tool.

## Here's how to use it:

### Step 1 — Install the only dependency
pip install requests

### Step 2 — Get your Steam session cookies
Log in to store.steampowered.com in Chrome/Firefox
Open DevTools (F12) → Application → Cookies → https://store.steampowered.com
Copy the values for sessionid and steamLoginSecure
Paste them into the CONFIG section at the top of report_reviews.py

### Step 3 — Find the date the review bomb started
Check your Steam review graph to identify when the spike began (e.g. 2025-03-01). This protects legitimate pre-bomb negative reviews.

### Step 4 — Dry run first
python report_reviews.py --dry-run --after 2025-03-01
This shows you exactly which reviews would be reported without touching anything.

### Step 5 — Verify the report endpoint (important)
Before running live, manually report one review in your browser with DevTools Network tab open. Confirm the POST goes to /userreviews/report/{id} with tagid=5. If the fields differ, update EXTRA_FORM_DATA in the config.

### Step 6 — Run live
python report_reviews.py --after 2025-03-01
If interrupted, just add --resume to continue where you left off.

## Key safety features:
--dry-run mode previews everything first
--after/--before date filters protect pre-bomb reviews

--Auto-saves cursor after every page so you can resume
-- Skips already-processed review IDs
-- 1.5 req/sec rate limit (adjustable with --rate)
