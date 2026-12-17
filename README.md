# HK Badminton Feed

A simple, $0, mobile-first Progressive Web App (PWA) for browsing raw public Hong Kong badminton game listings on iPhone.

## Architecture

- **Frontend:** Vanilla HTML, CSS, and JavaScript in `site/` (zero frameworks, zero analytics, zero login).
- **No service worker / offline cache (v1):** Always fetches fresh `games.json` (`cache: "no-store"`) so you never see stale games.
- **Crawler:** Zero-dependency Python standard-library crawler in `crawler/` that checks `robots.txt`, rate-limits requests, caches within a run, and generates `site/games.json`.
- **Hosting & Automation:** GitHub Actions runs tests + crawler every 3 hours (`0 */3 * * *`) and on manual `workflow_dispatch`, then deploys `site/` (with freshly generated `games.json`) to GitHub Pages. `site/games.json` is gitignored and generated only at deploy time so scraped organizer numbers are never committed to Git history. If the crawler fails or collects zero listings, the workflow fails and the previous working site remains live.

## Sources

### Active Sources
1. **今日有局 (`https://badminton.chiyik.com/`)** — Allowed by `robots.txt` (`Allow: /`). Provides current **Discuss.com.hk (`fid=823`)** badminton threads (linking directly to `https://www.discuss.com.hk/viewthread.php?tid=...` with Discuss signup reply & PM templates) plus community submissions.
2. **去打波 GoDaBall (`https://godaball.com/`)** — Allowed by `robots.txt` (single homepage fetch per 3-hour run). Aggregates public HK badminton sessions across all 18 districts, capped at 21 days ahead.
3. **羽毛球街場約戰 BadmintonHK (`https://www.badmintonhk.com/sitemap.xml`)** — Allowed by `robots.txt` (`Allow: /` + declared `Sitemap`). Single polite `sitemap.xml` fetch per 3-hour run yielding upcoming HK sessions linking directly to each SSR session page.
4. **Public Meetup Hong Kong Badminton Groups (9 active groups)** — Allowed by `meetup.com/robots.txt` via public `/events/` pages:
   - Hong Kong Badminton Meetup Group (HKBMG) — `https://www.meetup.com/hongkong-badminton/events/`
   - HK Happy Badminton Group — `https://www.meetup.com/hk-happy-badminton-group/events/`
   - Badminton In HongKong (P.O.B.C.) — `https://www.meetup.com/p-o-b-c-in-hongkong-badminton/events/`
   - Badminton Hong Kong - FUNMINTON CLUB — `https://www.meetup.com/hk-funminton-club/events/`
   - Canadians X Badminton Hong Kong — `https://www.meetup.com/canadians-x-badminton-hong-kong/events/`
   - Kowloon (TST) Badminton Meetup — `https://www.meetup.com/kowloon-tst-badminton-meetup/events/`
   - Early Badminton 清晨羽毛球 — `https://www.meetup.com/early-badminton/events/`
   - Hong Kong Enjoy Badminton Meetup Group — `https://www.meetup.com/hong-kong-enjoy-badminton-meetup-group/events/`
   - Hong Kong Fun Fun Meetup Group (badminton events only) — `https://www.meetup.com/hong-kong-fun-fun-meetup-group/events/`

### Evaluated & Skipped Sources
- **Discuss.com.hk direct (`fid=823` & `fid=281`)**: Direct requests return **HTTP 403 Cloudflare Managed Challenge** (including `/robots.txt`). Per policy we never bypass anti-bot protection. The direct Discuss parser (`parse_discuss_forum_html`) remains ready and fixture-tested; meanwhile current Discuss threads are surfaced via 今日有局 (`badminton.chiyik.com`), and a one-tap **Discuss ↗** link is in the header.
- **Haudosi (`https://haudosi.com/`)**: Service suspended (`由於discuss禁止程式自動獲取活動更新，本服務暫時停止服務`) and only displays frozen historical rows.
- **SeekCourt (`seekcourt.com`) / EasyBall (`easyball.hk`) / FWB.hk (`fwb.hk`)**: Flutter/Nuxt client-side SPAs or mobile-app-only listings with no public SSR game feed.
- **Reclub HK (`reclub.co`)**: HK hub is overwhelmingly pickleball; inspected HK badminton clubs currently had no public open-play sessions (only 2 private coaching ads).
- **Club Smash HK (`clubsmash.hk`) / Eventbrite HK / BadmintonCentral**: No current public open-game session feed (Wix marketing page, unrelated events, or inactive/archive threads).
- **Inactive HK Meetup groups checked**: `big-baddie-badminton-band`, `happy-doubles-badminton`, and `island-south-badminton-南區羽毛球` currently have `0` active upcoming events.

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

## Known Limitations

- **Private Meetup group descriptions:** HKBMG, HK Happy Badminton Group, and FUNMINTON CLUB keep descriptions/venues behind login; titles, dates/times, RSVP counts, and event links are shown publicly, and unknown fields stay `null`.
- **GoDaBall contact links:** GoDaBall routes WhatsApp/FB contacts through `/contact/<id>`; we do not crawl `/contact/` or Facebook and instead link directly to each GoDaBall event page (`https://godaball.com/event/<id>`).
- **Date window cap:** Recurring Meetup series and distant GoDaBall sessions are capped at 21 days ahead so the feed stays focused on near-term games.
- **WhatsApp numbers:** Only extracted when an 8-digit Hong Kong number clearly appears near contact keywords (`WhatsApp`, `聯絡`, `報名`, `電話`, etc.). The WhatsApp button pre-fills the message and still requires you to tap Send in WhatsApp.
