"""Parsers for Meetup, 今日有局 (chiyik), 去打波 (GoDaBall), and Discuss.com.hk."""

from __future__ import annotations

import hashlib
import html as html_lib
import json
import re
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urljoin, urlparse, urlunparse
from zoneinfo import ZoneInfo

from crawler.sources import SourceConfig

HK_TZ = ZoneInfo("Asia/Hong_Kong")

_NEXT_DATA_RE = re.compile(
    r'<script[^>]+id=["\']__NEXT_DATA__["\'][^>]*>(.*?)</script>',
    re.IGNORECASE | re.DOTALL,
)

# Next.js App Router RSC payload chunks: self.__next_f.push([1,"..."])
_NEXT_F_PUSH_RE = re.compile(
    r'self\.__next_f\.push\(\[1,"((?:\\.|[^"\\])*)"\]\)',
    re.DOTALL,
)

# Strict FULL status indicators in raw listing titles
_FULL_TITLE_RE = re.compile(
    r"(?:已滿|暫滿|滿額|滿人|爆滿|(?<![A-Za-z])FULL(?![A-Za-z]))",
    re.IGNORECASE,
)

# Contact keywords that must appear near a phone number for WhatsApp extraction
_CONTACT_KEYWORD_RE = re.compile(
    r"(?:\bwhatsapp\b|\bwtsapp\b|\bwts\b|wa\.me|\bsignal\b|\btel\b|\bphone\b|\bmobile\b|\bcontact\b|聯絡|報名|電話|查詢|會長)",
    re.IGNORECASE,
)

# Direct wa.me URL pattern
_WAME_LINK_RE = re.compile(
    r"(?:https?://)?wa\.me/(?:852)?([456789]\d{7})(?!\d)",
    re.IGNORECASE,
)

# Hong Kong 8-digit mobile/contact number (optional +852 / 852 prefix, optional single space/hyphen)
_HK_PHONE_RE = re.compile(
    r"(?<!\d)(?:\+?852[\s\-]?)?([456789]\d{3})[\s\-]?(\d{4})(?!\d)"
)

_EN_MONTHS = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}

_WEEKDAY_MAP = {
    "一": 0,
    "mon": 0,
    "monday": 0,
    "二": 1,
    "tue": 1,
    "tues": 1,
    "tuesday": 1,
    "三": 2,
    "wed": 2,
    "wednesday": 2,
    "四": 3,
    "thu": 3,
    "thur": 3,
    "thurs": 3,
    "thursday": 3,
    "五": 4,
    "fri": 4,
    "friday": 4,
    "六": 5,
    "sat": 5,
    "saturday": 5,
    "日": 6,
    "天": 6,
    "sun": 6,
    "sunday": 6,
}

_SHORT_WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
_SHORT_MONTHS = [
    "",
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
]

_SOURCE_GROUP_PRIORITY = {
    "discuss": 0,
    "meetup": 1,
    "chiyik": 2,
    "godaball": 3,
}


def canonicalize_url(url: str) -> str:
    """Return a normalized canonical URL for deduplication and stable IDs."""
    parsed = urlparse(url.strip())
    scheme = (parsed.scheme or "https").lower()
    netloc = parsed.netloc.lower()
    path = parsed.path

    # Canonicalize Discuss thread URLs by tid only
    if "discuss.com.hk" in netloc and "viewthread.php" in path:
        qs = parse_qs(parsed.query)
        tid = qs.get("tid", [None])[0]
        if tid and tid.isdigit():
            return f"https://www.discuss.com.hk/viewthread.php?tid={tid}"

    # Canonicalize Meetup event URLs (strip tracking params, normalize trailing slash)
    if "meetup.com" in netloc:
        if not path.endswith("/"):
            path = path + "/"
        return urlunparse(("https", "www.meetup.com", path, "", "", ""))

    # Canonicalize GoDaBall and Chiyik URLs (strip tracking params)
    if netloc in ("godaball.com", "www.godaball.com"):
        return urlunparse(("https", "godaball.com", path.rstrip("/"), "", "", ""))
    if netloc == "badminton.chiyik.com":
        return urlunparse(("https", "badminton.chiyik.com", path.rstrip("/"), "", "", ""))

    return urlunparse((scheme, netloc, path, "", parsed.query, ""))


def stable_id(canonical_url: str) -> str:
    """Derive a deterministic stable listing ID from its canonical URL."""
    parsed = urlparse(canonical_url)
    if "discuss.com.hk" in parsed.netloc and "viewthread.php" in parsed.path:
        tid = parse_qs(parsed.query).get("tid", [None])[0]
        if tid and tid.isdigit():
            return f"discuss:{tid}"

    if "meetup.com" in parsed.netloc:
        m = re.search(r"/events/([^/]+)/?", parsed.path)
        if m:
            return f"meetup:{m.group(1)}"

    if parsed.netloc == "godaball.com":
        m = re.search(r"/event/([^/]+)/?", parsed.path)
        if m:
            return f"godaball:{m.group(1)}"

    if parsed.netloc == "badminton.chiyik.com":
        m = re.search(r"/submission/([^/]+)/?", parsed.path)
        if m:
            return f"chiyik:{m.group(1)}"

    digest = hashlib.sha1(canonical_url.encode("utf-8")).hexdigest()[:12]
    return f"item:{digest}"


def clean_plain_text(raw: Optional[str]) -> str:
    """Convert raw HTML/markdown-ish text into clean single-line plain text."""
    if not raw:
        return ""
    text = html_lib.unescape(raw)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\\([\-_*~`#])", r"\1", text)
    text = re.sub(r"[-_=*]{4,}", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def make_excerpt(raw: Optional[str], max_len: int = 180) -> Optional[str]:
    """Return a concise raw excerpt if non-empty, else None."""
    text = clean_plain_text(raw)
    if not text:
        return None
    if len(text) <= max_len:
        return text
    return text[: max_len - 1].rstrip() + "…"


def extract_whatsapp_number(text: Optional[str]) -> Optional[str]:
    """Extract an 8-digit HK phone number ONLY when clearly near contact keywords."""
    if not text:
        return None

    plain = html_lib.unescape(text)

    # 1. Explicit wa.me link
    m_wame = _WAME_LINK_RE.search(plain)
    if m_wame:
        return m_wame.group(1)

    # 2. HK 8-digit number near contact keywords
    for m in _HK_PHONE_RE.finditer(plain):
        digits = m.group(1) + m.group(2)
        start, end = m.span()
        before = plain[max(0, start - 55) : start]
        after = plain[end : min(len(plain), end + 25)]
        if _CONTACT_KEYWORD_RE.search(before) or _CONTACT_KEYWORD_RE.search(after):
            return digits

    return None


def detect_is_full(
    title: str,
    going_count: Optional[int] = None,
    max_spots: Optional[int] = None,
    rsvps_closed: bool = False,
    spots_open: Optional[int] = None,
) -> bool:
    """Detect whether a listing is clearly FULL / 已滿 / 暫滿."""
    if title and _FULL_TITLE_RE.search(title):
        return True
    if rsvps_closed:
        return True
    if spots_open is not None and spots_open <= 0:
        return True
    if (
        max_spots is not None
        and max_spots >= 2
        and going_count is not None
        and going_count >= max_spots
    ):
        return True
    return False


def _resolve_year_rollover(month: int, day: int, ref_date: date) -> Optional[date]:
    """Resolve a month/day without year using rollover relative to ref_date."""
    for year_offset in (0, 1, -1):
        year = ref_date.year + year_offset
        try:
            candidate = date(year, month, day)
        except ValueError:
            continue
        delta = (candidate - ref_date).days
        if -30 <= delta <= 300:
            return candidate
    return None


def _safe_date(year: int, month: int, day: int) -> Optional[date]:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _extract_weekday_hint(after_text: str) -> Optional[int]:
    """Extract weekday index (0=Mon..6=Sun) if immediately following a date."""
    m = re.match(
        r"\s*[\(\[（【]?\s*(?:星期|週|周)?\s*"
        r"(一|二|三|四|五|六|日|天|mon(?:day)?|tue(?:s|sday)?|wed(?:nesday)?|"
        r"thu(?:r|rs|rsday)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?)\b",
        after_text,
        re.IGNORECASE,
    )
    if not m:
        return None
    return _WEEKDAY_MAP.get(m.group(1).lower())


def parse_chinese_or_raw_date(text: Optional[str], ref_date: date) -> Optional[date]:
    """Best-effort date parser for HK Chinese/English titles with year rollover.

    Never guesses ambiguous dates (returns None when uncertain).
    """
    if not text:
        return None

    # 1. Explicit YYYY年M月D日 or YYYY-MM-DD or YYYY/MM/DD
    m = re.search(r"(20\d{2})\s*[年/\-\.]\s*(\d{1,2})\s*[月/\-\.]\s*(\d{1,2})\s*[日號]?", text)
    if m:
        d = _safe_date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        if d:
            return d

    # 2. Chinese M月D日 / M月D號
    m = re.search(r"(?<!\d)(\d{1,2})\s*月\s*(\d{1,2})\s*[日號]?", text)
    if m:
        month, day = int(m.group(1)), int(m.group(2))
        if 1 <= month <= 12 and 1 <= day <= 31:
            return _resolve_year_rollover(month, day, ref_date)

    # 3. English "18 Dec 2026", "17Dec", "26/Dec", "Dec 19"
    month_names = "|".join(sorted(_EN_MONTHS.keys(), key=len, reverse=True))
    m = re.search(
        rf"(?<!\d)(\d{{1,2}})\s*[/\-\s]?\s*({month_names})\b(?:\s*,?\s*(20\d{{2}}))?",
        text,
        re.IGNORECASE,
    )
    if m:
        day = int(m.group(1))
        month = _EN_MONTHS[m.group(2).lower()]
        year = int(m.group(3)) if m.group(3) else None
        if year:
            return _safe_date(year, month, day)
        return _resolve_year_rollover(month, day, ref_date)

    m = re.search(
        rf"\b({month_names})\.?\s*(\d{{1,2}})(?!\d)(?:\s*,?\s*(20\d{{2}}))?",
        text,
        re.IGNORECASE,
    )
    if m:
        month = _EN_MONTHS[m.group(1).lower()]
        day = int(m.group(2))
        year = int(m.group(3)) if m.group(3) else None
        if year:
            return _safe_date(year, month, day)
        return _resolve_year_rollover(month, day, ref_date)

    # 4. Slash dates like 20/12(Sun) or 12/20(日) — only if unambiguous or weekday-verified
    for m in re.finditer(r"(?<!\d)(\d{1,2})/(\d{1,2})(?!\d)", text):
        a, b = int(m.group(1)), int(m.group(2))
        if a == 0 or b == 0 or a > 31 or b > 31:
            continue
        if a > 12 and 1 <= b <= 12:
            return _resolve_year_rollover(b, a, ref_date)
        if b > 12 and 1 <= a <= 12:
            return _resolve_year_rollover(a, b, ref_date)
        if a == b and 1 <= a <= 12:
            return _resolve_year_rollover(a, b, ref_date)
        weekday_hint = _extract_weekday_hint(text[m.end() : m.end() + 20])
        if weekday_hint is not None:
            cand_dm = _resolve_year_rollover(b, a, ref_date)
            cand_md = _resolve_year_rollover(a, b, ref_date)
            dm_ok = cand_dm is not None and cand_dm.weekday() == weekday_hint
            md_ok = cand_md is not None and cand_md.weekday() == weekday_hint
            if dm_ok and not md_ok:
                return cand_dm
            if md_ok and not dm_ok:
                return cand_md
        return None

    return None


def _parse_iso_to_hk(iso_str: Optional[str]) -> Optional[datetime]:
    """Parse an ISO-8601 timestamp string and convert to Asia/Hong_Kong."""
    if not iso_str:
        return None
    s = iso_str.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=HK_TZ)
    return dt.astimezone(HK_TZ)


def _combine_hk_date_time(date_str: Optional[str], time_str: Optional[str]) -> Optional[datetime]:
    """Combine YYYY-MM-DD and HH:MM[:SS] into a timezone-aware HK datetime."""
    if not date_str:
        return None
    try:
        d = date.fromisoformat(date_str.strip())
    except ValueError:
        return None
    if not time_str:
        return None
    m = re.match(r"^(\d{1,2}):(\d{2})(?::(\d{2}))?$", time_str.strip())
    if not m:
        return None
    hh, mm, ss = int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)
    if hh == 24 and mm == 0 and ss == 0:
        return datetime(d.year, d.month, d.day, 0, 0, 0, tzinfo=HK_TZ) + timedelta(days=1)
    if not (0 <= hh <= 23 and 0 <= mm <= 59 and 0 <= ss <= 59):
        return None
    return datetime(d.year, d.month, d.day, hh, mm, ss, tzinfo=HK_TZ)


def _format_event_time_text(start_hk: datetime, end_hk: Optional[datetime]) -> str:
    """Format a compact Hong Kong date/time string like 'Thu 17 Dec · 21:00–23:00'."""
    wd = _SHORT_WEEKDAYS[start_hk.weekday()]
    mon = _SHORT_MONTHS[start_hk.month]
    date_part = f"{wd} {start_hk.day} {mon}"
    start_t = start_hk.strftime("%H:%M")
    if end_hk and (end_hk.date() == start_hk.date() or end_hk == start_hk.replace(hour=0, minute=0, second=0) + timedelta(days=1)):
        end_t = "24:00" if end_hk.date() > start_hk.date() and end_hk.hour == 0 and end_hk.minute == 0 else end_hk.strftime("%H:%M")
        return f"{date_part} · {start_t}–{end_t}"
    return f"{date_part} · {start_t}"


def _decode_next_f_stream(html: str) -> str:
    """Concatenate and JSON-unescape all Next.js App Router self.__next_f.push string chunks."""
    chunks: List[str] = []
    for m in _NEXT_F_PUSH_RE.finditer(html):
        raw_escaped = m.group(1)
        try:
            chunks.append(json.loads('"' + raw_escaped + '"'))
        except json.JSONDecodeError:
            continue
    return "".join(chunks)


def parse_meetup_events_html(
    html: str,
    source: SourceConfig,
    fetched_at: datetime,
    max_recurring_days: int = 21,
) -> List[Dict[str, Any]]:
    """Parse upcoming events from a Meetup group's public /events/ SSR HTML page."""
    m = _NEXT_DATA_RE.search(html)
    if not m:
        raise ValueError(f"Meetup __NEXT_DATA__ script not found for {source.id}")

    payload = json.loads(m.group(1))
    apollo = (
        payload.get("props", {})
        .get("pageProps", {})
        .get("__APOLLO_STATE__", {})
    )
    if not isinstance(apollo, dict):
        raise ValueError(f"Meetup __APOLLO_STATE__ missing for {source.id}")

    fetched_hk = fetched_at.astimezone(HK_TZ)
    fetched_iso = fetched_hk.isoformat(timespec="seconds")
    recurring_cutoff = fetched_hk + timedelta(days=max_recurring_days)

    listings: List[Dict[str, Any]] = []
    for key, obj in apollo.items():
        if not key.startswith("Event:") or not isinstance(obj, dict):
            continue
        if obj.get("status") != "ACTIVE":
            continue

        raw_title = (obj.get("title") or "").strip()
        raw_url = (obj.get("eventUrl") or "").strip()
        if not raw_title or not raw_url:
            continue

        start_hk = _parse_iso_to_hk(obj.get("dateTime"))
        end_hk = _parse_iso_to_hk(obj.get("endTime"))
        published_hk = _parse_iso_to_hk(obj.get("createdTime"))

        is_recurring = bool(obj.get("series"))
        if is_recurring and start_hk and start_hk > recurring_cutoff:
            continue

        if end_hk and end_hk < fetched_hk:
            continue
        if start_hk and not end_hk and start_hk < fetched_hk - timedelta(hours=3):
            continue

        canonical = canonicalize_url(raw_url)
        description = obj.get("description") or ""
        going_obj = obj.get("going") or {}
        going_count = going_obj.get("totalCount") if isinstance(going_obj, dict) else None
        raw_max_tickets = obj.get("maxTickets")
        max_spots = raw_max_tickets if isinstance(raw_max_tickets, int) and raw_max_tickets >= 2 else None
        rsvp_settings = obj.get("rsvpSettings") or {}
        rsvps_closed = bool(rsvp_settings.get("rsvpsClosed")) if isinstance(rsvp_settings, dict) else False

        venue_name: Optional[str] = None
        venue_ref = obj.get("venue")
        if isinstance(venue_ref, dict) and "__ref" in venue_ref:
            venue_obj = apollo.get(venue_ref["__ref"])
            if isinstance(venue_obj, dict):
                vname = (venue_obj.get("name") or "").strip()
                if vname:
                    venue_name = vname

        combined_text = f"{raw_title}\n{description}"
        whatsapp = extract_whatsapp_number(combined_text)

        event_date_str = start_hk.date().isoformat() if start_hk else None
        event_datetime_str = start_hk.isoformat(timespec="seconds") if start_hk else None
        event_time_text = _format_event_time_text(start_hk, end_hk) if start_hk else None

        listings.append(
            {
                "id": stable_id(canonical),
                "source": source.id,
                "source_group": source.source_group,
                "source_label": source.label,
                "title": raw_title,
                "url": canonical,
                "published_at": published_hk.isoformat(timespec="seconds") if published_hk else None,
                "fetched_at": fetched_iso,
                "event_date": event_date_str,
                "event_datetime": event_datetime_str,
                "event_time_text": event_time_text,
                "whatsapp_number": whatsapp,
                "is_full": detect_is_full(
                    raw_title,
                    going_count=going_count,
                    max_spots=max_spots,
                    rsvps_closed=rsvps_closed,
                ),
                "going_count": going_count,
                "max_spots": max_spots,
                "spots_open": None,
                "venue": venue_name,
                "district": None,
                "excerpt": make_excerpt(description, max_len=180),
            }
        )

    return listings


def parse_chiyik_html(
    html: str,
    source: SourceConfig,
    fetched_at: datetime,
) -> List[Dict[str, Any]]:
    """Parse public listings from 今日有局 (https://badminton.chiyik.com/) RSC HTML."""
    rsc = _decode_next_f_stream(html)
    idx = rsc.find('"sourceUrl"')
    if idx == -1:
        raise ValueError("chiyik events payload not found in HTML")

    arr_start = rsc.rfind("[{", 0, idx)
    if arr_start == -1:
        raise ValueError("chiyik events JSON array start not found")

    decoder = json.JSONDecoder()
    events, _ = decoder.raw_decode(rsc, arr_start)
    if not isinstance(events, list):
        raise ValueError("chiyik events payload is not a list")

    fetched_hk = fetched_at.astimezone(HK_TZ)
    fetched_iso = fetched_hk.isoformat(timespec="seconds")
    listings: List[Dict[str, Any]] = []

    for obj in events:
        if not isinstance(obj, dict):
            continue

        raw_title = (obj.get("sourceTitle") or "").strip()
        raw_url = (obj.get("sourceUrl") or "").strip()
        if not raw_title or not raw_url:
            continue

        if raw_url.startswith("/"):
            raw_url = urljoin("https://badminton.chiyik.com", raw_url)
        canonical = canonicalize_url(raw_url)

        origin_src = (obj.get("source") or "").strip().lower()
        is_discuss = origin_src == "discuss" or "discuss.com.hk" in canonical

        event_date_str = (obj.get("eventDate") or "").strip() or None
        start_hk = _combine_hk_date_time(event_date_str, obj.get("startTime"))
        end_hk = _combine_hk_date_time(event_date_str, obj.get("endTime"))

        if end_hk and end_hk < fetched_hk:
            continue
        if start_hk and not end_hk and start_hk < fetched_hk - timedelta(hours=3):
            continue

        spots_open_raw = obj.get("spotsOpen")
        spots_open = spots_open_raw if isinstance(spots_open_raw, int) else None
        spots_total_raw = obj.get("spotsTotal")
        spots_total = spots_total_raw if isinstance(spots_total_raw, int) and spots_total_raw >= 2 else None

        raw_text = obj.get("rawText") or ""
        whatsapp = extract_whatsapp_number(f"{raw_title}\n{raw_text}")

        venue_name = (obj.get("venue") or "").strip() or None
        district = (obj.get("district") or "").strip() or None
        event_time_text = _format_event_time_text(start_hk, end_hk) if start_hk else None

        listings.append(
            {
                "id": stable_id(canonical),
                "source": "chiyik_discuss" if is_discuss else "chiyik_community",
                "source_group": "discuss" if is_discuss else "chiyik",
                "source_label": "Discuss (今日有局)" if is_discuss else "今日有局",
                "title": raw_title,
                "url": canonical,
                "published_at": None,
                "fetched_at": fetched_iso,
                "event_date": event_date_str,
                "event_datetime": start_hk.isoformat(timespec="seconds") if start_hk else None,
                "event_time_text": event_time_text,
                "whatsapp_number": whatsapp,
                "is_full": detect_is_full(raw_title, spots_open=spots_open),
                "going_count": None,
                "max_spots": spots_total,
                "spots_open": spots_open,
                "venue": venue_name,
                "district": district,
                "excerpt": make_excerpt(raw_text, max_len=180),
            }
        )

    return listings


def _build_godaball_title(obj: Dict[str, Any]) -> str:
    """Build a concise factual title strictly from non-null GoDaBall fields."""
    venue_obj = obj.get("venue") if isinstance(obj.get("venue"), dict) else {}
    venue_name = (venue_obj.get("name") or "").strip()
    district = (venue_obj.get("district") or "").strip()

    parts: List[str] = []
    if venue_name:
        parts.append(venue_name)
    elif district:
        parts.append(district)

    lvl = (obj.get("level") or "").strip()
    lvl_max = (obj.get("level_max") or "").strip()
    if lvl and lvl_max and lvl != lvl_max:
        parts.append(f"{lvl}–{lvl_max}")
    elif lvl:
        parts.append(lvl)

    sd = (obj.get("single_double") or "").strip()
    if sd:
        parts.append(sd)

    price = obj.get("price")
    if isinstance(price, (int, float)) and price > 0:
        parts.append(f"${int(price)}")

    shuttle = (obj.get("shuttle") or "").strip()
    if shuttle:
        parts.append(shuttle)

    return " · ".join(parts) if parts else f"GoDaBall Event #{obj.get('id', '')}"


def parse_godaball_html(
    html: str,
    source: SourceConfig,
    fetched_at: datetime,
    max_days: int = 21,
) -> List[Dict[str, Any]]:
    """Parse public listings from 去打波 (https://godaball.com/) RSC HTML."""
    rsc = _decode_next_f_stream(html)
    marker = '"events":[{'
    idx = rsc.find(marker)
    if idx == -1:
        raise ValueError("godaball events payload not found in HTML")

    decoder = json.JSONDecoder()
    events, _ = decoder.raw_decode(rsc, idx + len('"events":'))
    if not isinstance(events, list):
        raise ValueError("godaball events payload is not a list")

    fetched_hk = fetched_at.astimezone(HK_TZ)
    fetched_iso = fetched_hk.isoformat(timespec="seconds")
    cutoff_date = fetched_hk.date() + timedelta(days=max_days)

    listings: List[Dict[str, Any]] = []
    for obj in events:
        if not isinstance(obj, dict):
            continue
        if obj.get("status") not in (None, "active"):
            continue

        ev_id = str(obj.get("id") or "").strip()
        if not ev_id:
            continue

        event_date_str = (obj.get("event_date") or "").strip() or None
        if event_date_str:
            try:
                ev_d = date.fromisoformat(event_date_str)
            except ValueError:
                ev_d = None
            if ev_d and ev_d > cutoff_date:
                continue

        start_hk = _combine_hk_date_time(event_date_str, obj.get("time_start"))
        end_hk = _combine_hk_date_time(event_date_str, obj.get("time_end"))

        if end_hk and end_hk < fetched_hk:
            continue
        if start_hk and not end_hk and start_hk < fetched_hk - timedelta(hours=3):
            continue

        canonical = canonicalize_url(f"https://godaball.com/event/{ev_id}")
        venue_obj = obj.get("venue") if isinstance(obj.get("venue"), dict) else {}
        venue_name = (venue_obj.get("name") or "").strip() or None
        district = (venue_obj.get("district") or "").strip() or None

        raw_post = obj.get("raw_post") if isinstance(obj.get("raw_post"), dict) else {}
        published_hk = _parse_iso_to_hk(raw_post.get("posted_at") or raw_post.get("created_at"))

        notes = (obj.get("notes") or "").strip()
        title = _build_godaball_title(obj)
        whatsapp = extract_whatsapp_number(notes)

        spots_left_raw = obj.get("spots_left")
        spots_open = spots_left_raw if isinstance(spots_left_raw, int) else None

        is_full_flag = bool(obj.get("is_full"))
        is_full = is_full_flag or detect_is_full(f"{title} {notes}", spots_open=spots_open)

        excerpt_parts: List[str] = []
        if district:
            excerpt_parts.append(f"[{district}]")
        num_players = (str(obj.get("number_of_players") or "")).strip()
        if num_players:
            excerpt_parts.append(f"人數: {num_players}")
        if notes:
            excerpt_parts.append(notes)
        excerpt = make_excerpt(" · ".join(excerpt_parts), max_len=180) if excerpt_parts else None

        event_time_text = _format_event_time_text(start_hk, end_hk) if start_hk else None

        listings.append(
            {
                "id": stable_id(canonical),
                "source": source.id,
                "source_group": source.source_group,
                "source_label": source.label,
                "title": title,
                "url": canonical,
                "published_at": published_hk.isoformat(timespec="seconds") if published_hk else None,
                "fetched_at": fetched_iso,
                "event_date": event_date_str,
                "event_datetime": start_hk.isoformat(timespec="seconds") if start_hk else None,
                "event_time_text": event_time_text,
                "whatsapp_number": whatsapp,
                "is_full": is_full,
                "going_count": None,
                "max_spots": None,
                "spots_open": spots_open,
                "venue": venue_name,
                "district": district,
                "excerpt": excerpt,
            }
        )

    return listings


# Discuss.com.hk (Discuz) forum HTML parser — kept ready and fixture-tested
_DISCUSS_TBODY_RE = re.compile(
    r'<tbody[^>]+id=["\']normalthread_(\d+)["\'][^>]*>(.*?)</tbody>',
    re.IGNORECASE | re.DOTALL,
)
_DISCUSS_THREAD_LINK_RE = re.compile(
    r'<a[^>]+href=["\']([^"\']*viewthread\.php\?[^"\']*tid=(\d+)[^"\']*)["\'][^>]*>(.*?)</a>',
    re.IGNORECASE | re.DOTALL,
)
_DISCUSS_POST_DATE_RE = re.compile(
    r"(20\d{2}-\d{1,2}-\d{1,2}(?:\s+\d{1,2}:\d{2}(?:\s*[AP]M)?)?)",
    re.IGNORECASE,
)


def _parse_discuss_published(block_html: str) -> Optional[str]:
    m = _DISCUSS_POST_DATE_RE.search(block_html)
    if not m:
        return None
    raw = m.group(1).strip()
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %I:%M %p", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(raw, fmt).replace(tzinfo=HK_TZ)
            return dt.isoformat(timespec="seconds")
        except ValueError:
            continue
    return None


def parse_discuss_forum_html(
    html: str,
    source: SourceConfig,
    fetched_at: datetime,
) -> List[Dict[str, Any]]:
    """Parse normal (non-pinned) threads from a Discuss.com.hk forumdisplay HTML page."""
    fetched_hk = fetched_at.astimezone(HK_TZ)
    fetched_iso = fetched_hk.isoformat(timespec="seconds")
    ref_date = fetched_hk.date()

    listings: List[Dict[str, Any]] = []
    seen_tids = set()

    blocks: List[Tuple[str, str]] = [
        (m.group(1), m.group(2)) for m in _DISCUSS_TBODY_RE.finditer(html)
    ]

    for tid, block_html in blocks:
        if tid in seen_tids:
            continue

        title: Optional[str] = None
        for link_m in _DISCUSS_THREAD_LINK_RE.finditer(block_html):
            if link_m.group(2) != tid:
                continue
            candidate_title = clean_plain_text(link_m.group(3))
            if candidate_title and not candidate_title.isdigit():
                title = candidate_title
                break

        if not title:
            continue

        seen_tids.add(tid)
        canonical = canonicalize_url(f"https://www.discuss.com.hk/viewthread.php?tid={tid}")
        event_d = parse_chinese_or_raw_date(title, ref_date=ref_date)
        published_at = _parse_discuss_published(block_html)
        whatsapp = extract_whatsapp_number(title)

        listings.append(
            {
                "id": stable_id(canonical),
                "source": source.id,
                "source_group": source.source_group,
                "source_label": source.label,
                "title": title,
                "url": canonical,
                "published_at": published_at,
                "fetched_at": fetched_iso,
                "event_date": event_d.isoformat() if event_d else None,
                "event_datetime": None,
                "event_time_text": None,
                "whatsapp_number": whatsapp,
                "is_full": detect_is_full(title),
                "going_count": None,
                "max_spots": None,
                "spots_open": None,
                "venue": None,
                "district": None,
                "excerpt": None,
            }
        )

    return listings


def deduplicate_listings(listings: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Deduplicate listings by canonical URL (preserving priority order)."""
    seen_urls = set()
    result: List[Dict[str, Any]] = []
    for item in listings:
        canon = canonicalize_url(item["url"])
        if canon in seen_urls:
            continue
        seen_urls.add(canon)
        item = dict(item)
        item["url"] = canon
        result.append(item)
    return result


def filter_and_sort_listings(
    listings: List[Dict[str, Any]],
    now_hk: datetime,
) -> List[Dict[str, Any]]:
    """Hide clearly past games and sort upcoming dated games before undated ones."""
    now_hk = now_hk.astimezone(HK_TZ)
    today_hk = now_hk.date()
    kept: List[Dict[str, Any]] = []

    for item in listings:
        ev_dt = _parse_iso_to_hk(item.get("event_datetime"))
        ev_d_str = item.get("event_date")

        if ev_dt is not None:
            if ev_dt < now_hk - timedelta(hours=3):
                continue
        elif ev_d_str:
            try:
                ev_d = date.fromisoformat(ev_d_str)
            except ValueError:
                ev_d = None
            if ev_d is not None and ev_d < today_hk:
                continue

        kept.append(item)

    def sort_key(item: Dict[str, Any]) -> Tuple[int, str, int, str]:
        prio = _SOURCE_GROUP_PRIORITY.get(str(item.get("source_group") or ""), 9)
        ev_dt = item.get("event_datetime")
        ev_d = item.get("event_date")
        if ev_dt:
            return (0, ev_dt, prio, item.get("id", ""))
        if ev_d:
            return (0, f"{ev_d}T23:59:59+08:00", prio, item.get("id", ""))
        pub = item.get("published_at") or item.get("fetched_at") or ""
        inv_pub = "".join(chr(255 - ord(c)) if ord(c) < 255 else c for c in pub)
        return (1, inv_pub, prio, item.get("id", ""))

    kept.sort(key=sort_key)
    return kept
