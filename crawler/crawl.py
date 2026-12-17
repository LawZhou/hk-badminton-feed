"""Main crawler CLI for HK Badminton Games Feed.

Fetches enabled public sources politely (checking robots.txt, low request rate,
in-run response cache, strict timeouts, no anti-bot bypass) and writes games.json.
"""

from __future__ import annotations

import argparse
import gzip
import json
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

from crawler.parsers import (
    HK_TZ,
    deduplicate_listings,
    filter_and_sort_listings,
    parse_badmintonhk_sitemap_xml,
    parse_chiyik_html,
    parse_discuss_forum_html,
    parse_godaball_html,
    parse_meetup_events_html,
)
from crawler.sources import ALL_SOURCES, SourceConfig

DEFAULT_USER_AGENT = "HKBadmintonFeed/1.0 (+https://github.com/LawZhou/hk-badminton-feed)"

_ANTIBOT_MARKERS = (
    "<title>Just a moment...</title>",
    "challenges.cloudflare.com",
    "Attention Required! | Cloudflare",
    "_cf_chl_opt",
)


class AntiBotBlockedError(RuntimeError):
    """Raised when a remote source responds with an anti-bot challenge or block."""


class PoliteFetcher:
    """HTTP client with robots.txt checks, rate limiting, timeouts, and in-run cache."""

    def __init__(
        self,
        user_agent: str = DEFAULT_USER_AGENT,
        timeout: float = 20.0,
        delay_seconds: float = 1.2,
    ) -> None:
        self.user_agent = user_agent
        self.timeout = timeout
        self.delay_seconds = delay_seconds
        self._cache: Dict[str, Tuple[int, str]] = {}
        self._robots: Dict[str, RobotFileParser] = {}
        self._last_request_ts: float = 0.0

    def _sleep_if_needed(self) -> None:
        if self._last_request_ts > 0 and self.delay_seconds > 0:
            elapsed = time.monotonic() - self._last_request_ts
            remaining = self.delay_seconds - elapsed
            if remaining > 0:
                time.sleep(remaining)

    def _raw_get(self, url: str) -> Tuple[int, str]:
        if url in self._cache:
            return self._cache[url]

        self._sleep_if_needed()
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": self.user_agent,
                "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9,*/*;q=0.8",
                "Accept-Language": "zh-HK,zh;q=0.9,en;q=0.8",
                "Accept-Encoding": "gzip",
            },
        )
        self._last_request_ts = time.monotonic()
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                status = getattr(resp, "status", 200)
                raw_bytes = resp.read()
                if resp.headers.get("Content-Encoding", "").lower() == "gzip":
                    raw_bytes = gzip.decompress(raw_bytes)
                text = raw_bytes.decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            status = exc.code
            raw_bytes = exc.read()
            if exc.headers and exc.headers.get("Content-Encoding", "").lower() == "gzip":
                try:
                    raw_bytes = gzip.decompress(raw_bytes)
                except OSError:
                    pass
            text = raw_bytes.decode("utf-8", errors="replace")

        self._cache[url] = (status, text)
        return status, text

    @staticmethod
    def _looks_like_antibot(status: int, body: str) -> bool:
        if status in (403, 429, 503):
            for marker in _ANTIBOT_MARKERS:
                if marker in body:
                    return True
        return False

    def check_robots(self, url: str) -> Tuple[bool, Optional[str]]:
        """Check robots.txt for the URL's origin. Returns (allowed, reason_if_blocked)."""
        parsed = urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        if origin not in self._robots:
            robots_url = f"{origin}/robots.txt"
            status, body = self._raw_get(robots_url)
            if self._looks_like_antibot(status, body):
                return False, f"robots.txt blocked by anti-bot challenge (HTTP {status})"
            rp = RobotFileParser()
            if status == 200:
                rp.parse(body.splitlines())
            elif status in (401, 403):
                return False, f"robots.txt returned HTTP {status}"
            else:
                rp.allow_all = True
            self._robots[origin] = rp

        allowed = self._robots[origin].can_fetch(self.user_agent, url)
        if not allowed:
            return False, "Disallowed by robots.txt"
        return True, None

    def fetch_html(self, url: str) -> str:
        """Check robots.txt and fetch HTML, raising AntiBotBlockedError if blocked."""
        allowed, reason = self.check_robots(url)
        if not allowed:
            raise AntiBotBlockedError(reason or "Disallowed by robots.txt")

        status, body = self._raw_get(url)
        if self._looks_like_antibot(status, body):
            raise AntiBotBlockedError(f"Blocked by anti-bot protection (HTTP {status})")
        if status != 200:
            raise RuntimeError(f"Unexpected HTTP {status} for {url}")
        return body


def crawl_sources(
    sources: List[SourceConfig],
    fetcher: PoliteFetcher,
    now_hk: Optional[datetime] = None,
    enable_discuss: bool = False,
) -> Dict[str, object]:
    """Crawl configured sources and return the full games.json payload."""
    now_hk = (now_hk or datetime.now(HK_TZ)).astimezone(HK_TZ)
    all_raw_listings: List[Dict[str, object]] = []
    source_reports: List[Dict[str, object]] = []

    for src in sources:
        is_enabled = src.enabled or (enable_discuss and src.source_group == "discuss")
        if not is_enabled:
            print(f"[SKIP] {src.id} ({src.label}): {src.disabled_reason}")
            source_reports.append(
                {
                    "id": src.id,
                    "source_group": src.source_group,
                    "label": src.label,
                    "full_name": src.full_name,
                    "url": src.url,
                    "status": "disabled",
                    "count": 0,
                    "note": src.disabled_reason,
                }
            )
            continue

        try:
            html = fetcher.fetch_html(src.url)
            if src.source_group == "meetup":
                items = parse_meetup_events_html(html, src, fetched_at=now_hk)
            elif src.source_group == "discuss":
                items = parse_discuss_forum_html(html, src, fetched_at=now_hk)
            elif src.source_group == "chiyik":
                items = parse_chiyik_html(html, src, fetched_at=now_hk)
            elif src.source_group == "godaball":
                items = parse_godaball_html(html, src, fetched_at=now_hk)
            elif src.source_group == "badmintonhk":
                items = parse_badmintonhk_sitemap_xml(html, src, fetched_at=now_hk)
            else:
                raise ValueError(f"Unknown source_group: {src.source_group}")

            all_raw_listings.extend(items)
            if src.source_group == "chiyik":
                d_cnt = sum(1 for x in items if x["source"] == "chiyik_discuss")
                c_cnt = sum(1 for x in items if x["source"] == "chiyik_community")
                print(
                    f"[OK]   {src.id} ({src.label}): {len(items)} active listings "
                    f"(discuss={d_cnt}, community={c_cnt})"
                )
                source_reports.append(
                    {
                        "id": "chiyik_discuss",
                        "source_group": "discuss",
                        "label": "Discuss (今日有局)",
                        "full_name": "Discuss.com.hk threads mirrored via badminton.chiyik.com",
                        "url": "https://badminton.chiyik.com/",
                        "status": "ok",
                        "count": d_cnt,
                        "note": None,
                    }
                )
                source_reports.append(
                    {
                        "id": "chiyik_community",
                        "source_group": "chiyik",
                        "label": "今日有局 · 投稿",
                        "full_name": "Community submissions on badminton.chiyik.com",
                        "url": "https://badminton.chiyik.com/",
                        "status": "ok",
                        "count": c_cnt,
                        "note": None,
                    }
                )
            else:
                print(f"[OK]   {src.id} ({src.label}): {len(items)} active listings")
                source_reports.append(
                    {
                        "id": src.id,
                        "source_group": src.source_group,
                        "label": src.label,
                        "full_name": src.full_name,
                        "url": src.url,
                        "status": "ok",
                        "count": len(items),
                        "note": None,
                    }
                )
        except AntiBotBlockedError as exc:
            print(f"[BLOCK] {src.id} ({src.label}): {exc}", file=sys.stderr)
            source_reports.append(
                {
                    "id": src.id,
                    "source_group": src.source_group,
                    "label": src.label,
                    "full_name": src.full_name,
                    "url": src.url,
                    "status": "blocked",
                    "count": 0,
                    "note": str(exc),
                }
            )
        except Exception as exc:  # noqa: BLE001
            print(f"[ERR]  {src.id} ({src.label}): {exc}", file=sys.stderr)
            source_reports.append(
                {
                    "id": src.id,
                    "source_group": src.source_group,
                    "label": src.label,
                    "full_name": src.full_name,
                    "url": src.url,
                    "status": "error",
                    "count": 0,
                    "note": str(exc),
                }
            )

    deduped = deduplicate_listings(all_raw_listings)
    final_listings = filter_and_sort_listings(deduped, now_hk=now_hk)

    counts_by_source: Dict[str, int] = {}
    for item in final_listings:
        sid = str(item["source"])
        counts_by_source[sid] = counts_by_source.get(sid, 0) + 1
    for rep in source_reports:
        if rep["status"] == "ok":
            rep["count"] = counts_by_source.get(str(rep["id"]), 0)

    print(
        f"[DONE] Total unique upcoming/undated listings: {len(final_listings)} "
        f"(raw: {len(all_raw_listings)})"
    )

    return {
        "generated_at": now_hk.isoformat(timespec="seconds"),
        "timezone": "Asia/Hong_Kong",
        "total_count": len(final_listings),
        "sources": source_reports,
        "listings": final_listings,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Crawl HK badminton public listings.")
    parser.add_argument(
        "--output",
        default="site/games.json",
        help="Output path for generated games.json (default: site/games.json)",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=1.2,
        help="Seconds to sleep between HTTP requests (default: 1.2)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=20.0,
        help="HTTP timeout in seconds (default: 20.0)",
    )
    parser.add_argument(
        "--enable-discuss",
        action="store_true",
        help="Attempt to crawl Discuss.com.hk directly (disabled by default due to Cloudflare).",
    )
    parser.add_argument(
        "--require-discuss",
        action="store_true",
        help="Fail the run if Discuss listings (direct or via 今日有局) equal zero.",
    )
    parser.add_argument(
        "--min-listings",
        type=int,
        default=1,
        help="Minimum total listings required for a successful run (default: 1).",
    )
    args = parser.parse_args(argv)

    fetcher = PoliteFetcher(timeout=args.timeout, delay_seconds=args.delay)
    payload = crawl_sources(
        ALL_SOURCES,
        fetcher=fetcher,
        enable_discuss=args.enable_discuss,
    )

    total_count = int(payload["total_count"])
    if args.require_discuss:
        discuss_total = sum(
            int(s["count"])
            for s in payload["sources"]
            if s["source_group"] == "discuss"
        )
        if discuss_total == 0:
            print(
                "[FAIL] Discuss returned 0 listings (--require-discuss set). "
                "Keeping previous site unchanged.",
                file=sys.stderr,
            )
            return 1

    if total_count < args.min_listings:
        print(
            f"[FAIL] Only {total_count} listings collected (min required: {args.min_listings}). "
            "Keeping previous site unchanged.",
            file=sys.stderr,
        )
        return 1

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_suffix(out_path.suffix + ".tmp")
    tmp_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    tmp_path.replace(out_path)
    print(f"[WRITE] Wrote {total_count} listings to {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
