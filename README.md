# HK Badminton Feed

A simple, $0, mobile-first Progressive Web App (PWA) for browsing raw public Hong Kong badminton game listings on iPhone.

## Architecture

- **Frontend:** Vanilla HTML, CSS, and JavaScript in `site/` (zero frameworks, zero analytics, zero login).
- **No service worker / offline cache (v1):** Always fetches fresh `games.json` (`cache: "no-store"`) so you never see stale games.
- **Crawler:** Zero-dependency Python standard-library crawler in `crawler/` that checks `robots.txt`, rate-limits requests, caches within a run, and generates `site/games.json`.
- **Hosting & Automation:** GitHub Actions runs tests + crawler every 3 hours (`0 */3 * * *`) and on manual `workflow_dispatch`, then deploys `site/` (with freshly generated `games.json`) to GitHub Pages. `site/games.json` is gitignored and generated only at deploy time so scraped organizer numbers are never committed to Git history. If the crawler fails or collects zero listings, the workflow fails and the previous working site remains live.

## Sources

### Active in v1 (Public Meetup Groups)
All five public Hong Kong badminton Meetup groups are crawled politely via their public `/events/` pages (allowed by `meetup.com/robots.txt`):

1. **Hong Kong Badminton Meetup Group (HKBMG)** — `https://www.meetup.com/hongkong-badminton/events/`
2. **HK Happy Badminton Group** — `https://www.meetup.com/hk-happy-badminton-group/events/`
3. **Badminton In HongKong (P.O.B.C.)** — `https://www.meetup.com/p-o-b-c-in-hongkong-badminton/events/`
4. **Badminton Hong Kong - FUNMINTON CLUB** — `https://www.meetup.com/hk-funminton-club/events/`
5. **Canadians X Badminton Hong Kong** — `https://www.meetup.com/canadians-x-badminton-hong-kong/events/`

### Discuss.com.hk (`fid=823` & `fid=281`) — Currently Blocked by Cloudflare
- `https://www.discuss.com.hk/forumdisplay.php?fid=823` (羽毛球活動交流) and `fid=281` currently return **HTTP 403 Cloudflare Managed Challenge** (even on `/robots.txt`).
- Per project policy, this crawler **never** bypasses anti-bot challenges, CAPTCHAs, or logins.
- The Discuss HTML parser (`parse_discuss_forum_html`), Chinese date/year-rollover logic, deduplication by canonical thread ID (`tid`), fixture tests, and Discuss card actions (`Copy signup reply`, `Copy PM`, `Open thread`, optional `WhatsApp`) are already implemented and tested (`tests/test_parsers.py`).
- A one-tap **Discuss ↗** link is included in the header so you can open `fid=823` directly in Safari.

## Add to iPhone Home Screen

1. Open the live GitHub Pages URL in **Safari** on your iPhone.
2. Tap the **Share** icon (`□↑`).
3. Tap **Add to Home Screen**.
4. Tap **Add** — it launches in standalone app mode with the shuttlecock icon.

## Local Development

Requires Python 3.9+ (no `pip install` needed):

```bash
# 1. Run parser unit tests (uses local HTML fixtures, no network)
python3 -m unittest discover -s tests -v

# 2. Run the live crawler to refresh site/games.json
python3 -m crawler.crawl --output site/games.json

# 3. Serve the static PWA locally
python3 -m http.server 8000 --directory site
# Open http://localhost:8000
```

To regenerate the PNG icons from `scripts/generate_icons.py`:

```bash
python3 scripts/generate_icons.py
```

## Known Limitations

- **Discuss.com.hk blocked:** Automated fetching is blocked by Cloudflare Managed Challenge (`HTTP 403`). If Discuss lifts Cloudflare protection in the future, run the crawler with `--enable-discuss` (and optionally `--require-discuss`).
- **Private Meetup group descriptions:** HKBMG, HK Happy Badminton Group, and FUNMINTON CLUB are private Meetup groups; their public event pages expose titles, dates/times, RSVP counts, and event links, while descriptions/venues remain hidden behind login (shown as `null` rather than guessed).
- **Recurring series cap:** Weekly recurring Meetup series (e.g. P.O.B.C. club practice scheduled 6 months ahead) are capped at 21 days ahead so the feed stays focused on near-term games.
- **No normalization/translation:** Original titles are preserved verbatim so you can judge level, venue, and format directly.
- **WhatsApp numbers:** Only extracted when an 8-digit Hong Kong number clearly appears near contact keywords (`WhatsApp`, `聯絡`, `報名`, `電話`, etc.). The WhatsApp button pre-fills the message and still requires you to tap Send in WhatsApp.
