"""
Steam Review Bomb Reporter
==========================
Fetches all negative reviews for a Steam app and reports them.

SETUP:
  pip install requests

HOW TO GET YOUR SESSION COOKIES:
  1. Log in to store.steampowered.com in Chrome/Firefox
  2. Open DevTools (F12) -> Application -> Cookies -> https://store.steampowered.com
  3. Copy the values for:
       - sessionid
       - steamLoginSecure
  4. Paste them below in the CONFIG section (or pass them as CLI flags)

HOW TO VERIFY THE REPORT ENDPOINT (do this first!):
  1. Go to your game page and manually report ONE review
  2. In DevTools -> Network tab, filter by "report"
  3. Look at the POST request to userreviews/report/{id}
  4. Check the form data — confirm "tagid" value and any other fields
  5. If different from defaults here, update REPORT_TAG_ID / EXTRA_FORM_DATA below

REPORT TAG IDs (choose the most appropriate):
  1  = Rude, Vulgar, or Offensive
  3  = Spam or Fake Review
  5  = Off Topic  <-- best choice for review bombs
  9  = Not in English

DATE FILTERING:
  Use --after / --before to target only bomb-era reviews.
  Example: --after 2025-01-15  (only report reviews from Jan 15 2025 onward)
  This protects legitimate negative reviews from before the bomb.

USAGE:
  # Dry run — shows what would be reported, makes no changes
  python report_reviews.py --dry-run

  # Dry run for bomb-era reviews only (recommended first step)
  python report_reviews.py --dry-run --after 2025-01-15

  # Live run
  python report_reviews.py --after 2025-01-15

  # Live run with rate limiting (safer, default is 1.5 req/sec)
  python report_reviews.py --after 2025-01-15 --rate 1.0

  # Test with just 10 reviews first
  python report_reviews.py --dry-run --limit 10

  # Resume an interrupted run
  python report_reviews.py --resume --after 2025-01-15
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone

import requests

# ─────────────────────────────────────────────────────────────────────────────
# CONFIG — fill these in before running
# ─────────────────────────────────────────────────────────────────────────────

APP_ID             = "3224420"          # Milky Way Idle

# Paste your Steam cookies here, OR set env vars, OR use CLI flags
SESSION_ID         = os.environ.get("STEAM_SESSION_ID", "")
STEAM_LOGIN_SECURE = os.environ.get("STEAM_LOGIN_SECURE", "")

REPORT_TAG_ID      = "5"               # 5 = Off Topic (review bomb)
EXTRA_FORM_DATA    = {}                # add any extra POST fields found in DevTools here
REQUESTS_PER_SEC   = 1.5              # stay well within Steam rate limits
PROGRESS_FILE      = "progress.json"  # cursor saved here so you can --resume

# ─────────────────────────────────────────────────────────────────────────────

REVIEWS_URL = "https://store.steampowered.com/appreviews/{app_id}"
REPORT_URL  = "https://store.steampowered.com/userreviews/report/{review_id}"

HEADERS_BASE = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Referer":    "https://store.steampowered.com",
    "Origin":     "https://store.steampowered.com",
}


def fetch_reviews_page(session: "requests.Session", cursor: str) -> dict:
    params = {
        "json":          1,
        "filter":        "recent",
        "review_type":   "negative",
        "purchase_type": "all",
        "language":      "all",
        "num_per_page":  100,
        "cursor":        cursor,
    }
    r = session.get(REVIEWS_URL.format(app_id=APP_ID), params=params, timeout=20)
    r.raise_for_status()
    return r.json()


def report_review(session: "requests.Session", review_id: str, dry_run: bool) -> bool:
    if dry_run:
        return True

    url  = REPORT_URL.format(review_id=review_id)
    data = {"sessionid": SESSION_ID, "tagid": REPORT_TAG_ID, **EXTRA_FORM_DATA}

    try:
        r = session.post(url, data=data, timeout=15)
        if r.status_code == 200:
            try:
                body = r.json()
                # Steam returns {"success": 1} on success
                return body.get("success") == 1
            except Exception:
                # If the response isn't JSON, check for redirect/success indicators
                return r.status_code == 200
        print(f"    HTTP {r.status_code}: {r.text[:200]}")
        return False
    except Exception as e:
        print(f"    ERROR: {e}")
        return False


def parse_date(date_str: str) -> int:
    """Parse YYYY-MM-DD date string and return UTC unix timestamp."""
    dt = datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    return int(dt.timestamp())


def load_progress() -> dict:
    if os.path.exists(PROGRESS_FILE):
        with open(PROGRESS_FILE) as f:
            return json.load(f)
    return {"cursor": "*", "reported": 0, "failed": 0, "skipped_date": 0, "seen_ids": []}


def save_progress(cursor: str, progress: dict, seen_ids: set):
    progress["cursor"]   = cursor
    progress["seen_ids"] = list(seen_ids)
    with open(PROGRESS_FILE, "w") as f:
        json.dump(progress, f, indent=2)


def build_session() -> "requests.Session":
    s = requests.Session()
    s.headers.update(HEADERS_BASE)
    s.cookies.set("sessionid",         SESSION_ID,         domain=".steampowered.com")
    s.cookies.set("steamLoginSecure",  STEAM_LOGIN_SECURE, domain=".steampowered.com")
    return s


def main():
    parser = argparse.ArgumentParser(description="Report Steam review bomb reviews")
    parser.add_argument("--dry-run",      action="store_true",
                        help="Fetch reviews but don't actually submit reports")
    parser.add_argument("--resume",       action="store_true",
                        help="Resume from saved progress.json")
    parser.add_argument("--limit",        type=int, default=0,
                        help="Stop after this many reports (0 = unlimited)")
    parser.add_argument("--after",        default="",
                        help="Only report reviews on or after this date (YYYY-MM-DD)")
    parser.add_argument("--before",       default="",
                        help="Only report reviews on or before this date (YYYY-MM-DD)")
    parser.add_argument("--rate",         type=float, default=REQUESTS_PER_SEC,
                        help="Max requests per second (default 1.5)")
    parser.add_argument("--session-id",   default="",
                        help="Steam sessionid cookie value")
    parser.add_argument("--login-secure", default="",
                        help="Steam steamLoginSecure cookie value")
    args = parser.parse_args()

    global SESSION_ID, STEAM_LOGIN_SECURE
    if args.session_id:    SESSION_ID         = args.session_id
    if args.login_secure:  STEAM_LOGIN_SECURE = args.login_secure

    if not args.dry_run and (not SESSION_ID or not STEAM_LOGIN_SECURE):
        print(
            "\nERROR: SESSION_ID and STEAM_LOGIN_SECURE are required for live reporting.\n"
            "Options:\n"
            "  1. Fill them in the CONFIG section at the top of this script\n"
            "  2. Set env vars: STEAM_SESSION_ID and STEAM_LOGIN_SECURE\n"
            "  3. Pass --session-id and --login-secure flags\n"
            "  4. Use --dry-run to test without credentials\n"
            "\nSee the top of this file for how to find your cookies."
        )
        sys.exit(1)

    after_ts  = parse_date(args.after)  if args.after  else 0
    before_ts = parse_date(args.before) if args.before else 9999999999
    delay     = 1.0 / args.rate

    mode = "DRY RUN" if args.dry_run else "LIVE"
    print(f"\n=== Steam Review Bomb Reporter [{mode}] ===")
    print(f"App: {APP_ID}  |  Tag: {REPORT_TAG_ID} (off-topic)  |  Rate: {args.rate}/sec")
    if args.after:  print(f"Date filter: after  {args.after}")
    if args.before: print(f"Date filter: before {args.before}")
    if args.limit:  print(f"Limit: {args.limit}")
    print()

    progress = load_progress() if args.resume else \
               {"cursor": "*", "reported": 0, "failed": 0, "skipped_date": 0, "seen_ids": []}
    seen_ids = set(progress.get("seen_ids", []))
    cursor   = progress["cursor"]

    session  = build_session()

    try:
        while True:
            try:
                data = fetch_reviews_page(session, cursor)
            except requests.HTTPError as e:
                print(f"HTTP error fetching reviews: {e}")
                break

            reviews = data.get("reviews", [])
            if not reviews:
                print("No more reviews — done!")
                break

            print(f"[cursor={cursor[:24]}]  fetched {len(reviews)} reviews")

            for review in reviews:
                rid       = str(review["recommendationid"])
                author    = review.get("author", {}).get("steamid", "unknown")
                created   = review.get("timestamp_created", 0)
                votes_up  = review.get("votes_up", 0)
                text_prev = review.get("review", "")[:60].replace("\n", " ")

                if rid in seen_ids:
                    continue

                # Date filter
                if created < after_ts or created > before_ts:
                    date_str = datetime.fromtimestamp(created, tz=timezone.utc).strftime("%Y-%m-%d")
                    print(f"  skip  {rid}  date={date_str}  (outside range)")
                    progress["skipped_date"] += 1
                    seen_ids.add(rid)
                    continue

                date_str = datetime.fromtimestamp(created, tz=timezone.utc).strftime("%Y-%m-%d")
                ok = report_review(session, rid, args.dry_run)
                seen_ids.add(rid)

                label  = "[dry]" if args.dry_run else "[reported]"
                status = "OK  " if ok else "FAIL"
                print(f"  {status} {rid}  {date_str}  author={author}  upvotes={votes_up}  {label}")
                print(f"       \"{text_prev}\"")

                if ok:
                    progress["reported"] += 1
                else:
                    progress["failed"] += 1

                if args.limit and progress["reported"] >= args.limit:
                    print(f"\nReached --limit {args.limit}.")
                    break

                time.sleep(delay)

            next_cursor = data.get("cursor")
            if not next_cursor or next_cursor == cursor:
                print("Reached end of reviews.")
                break
            cursor = next_cursor
            save_progress(cursor, progress, seen_ids)

            if args.limit and progress["reported"] >= args.limit:
                break

    except KeyboardInterrupt:
        print("\nInterrupted.")
    finally:
        save_progress(cursor, progress, seen_ids)

    print(f"\n{'='*40}")
    print(f"Reported:      {progress['reported']}")
    print(f"Failed:        {progress['failed']}")
    print(f"Skipped (date filter): {progress['skipped_date']}")
    if not args.dry_run:
        print(f"\nProgress saved to {PROGRESS_FILE}")
        print("Run with --resume to continue where you left off.")


if __name__ == "__main__":
    main()
