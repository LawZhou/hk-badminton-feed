"""Unit tests for HK Badminton Feed parsers, date rollover, WhatsApp extraction, and sorting."""

from __future__ import annotations

import unittest
from datetime import date, datetime
from pathlib import Path
from urllib.parse import quote

from crawler.parsers import (
    HK_TZ,
    canonicalize_url,
    deduplicate_listings,
    detect_is_full,
    extract_whatsapp_number,
    filter_and_sort_listings,
    parse_badmintonhk_sitemap_xml,
    parse_chiyik_html,
    parse_chinese_or_raw_date,
    parse_discuss_forum_html,
    parse_godaball_html,
    parse_meetup_events_html,
    resolve_region_and_district,
    stable_id,
)
from crawler.sources import SourceConfig
from crawler.transit import estimate_transit_times

FIXTURES = Path(__file__).parent / "fixtures"
REF_NOW = datetime(2026, 12, 17, 21, 0, 0, tzinfo=HK_TZ)


class TestDateParsing(unittest.TestCase):
    def test_chinese_date_same_year_and_year_rollover(self) -> None:
        ref = date(2026, 12, 17)
        self.assertEqual(parse_chinese_or_raw_date("12月20日 官涌", ref), date(2026, 12, 20))
        self.assertEqual(parse_chinese_or_raw_date("1月3日 香港公園", ref), date(2027, 1, 3))
        self.assertEqual(parse_chinese_or_raw_date("1月3號 彩虹道", ref), date(2027, 1, 3))
        self.assertEqual(parse_chinese_or_raw_date("12月10日 舊場", ref), date(2026, 12, 10))
        self.assertEqual(parse_chinese_or_raw_date("2027年1月15日 QES", ref), date(2027, 1, 15))

    def test_english_and_slash_dates(self) -> None:
        ref = date(2026, 12, 17)
        self.assertEqual(parse_chinese_or_raw_date("26/Dec Sat 1-3pm", ref), date(2026, 12, 26))
        self.assertEqual(parse_chinese_or_raw_date("17Dec (THURS)", ref), date(2026, 12, 17))
        self.assertEqual(parse_chinese_or_raw_date("1 Jan 2027 (Fri)", ref), date(2027, 1, 1))
        self.assertEqual(parse_chinese_or_raw_date("20/12(Sun) Boundary St", ref), date(2026, 12, 20))
        # Weekday disambiguates 3/1(Sun) -> 2027-01-03 (Sunday), whereas 2027-03-01 is Monday
        self.assertEqual(parse_chinese_or_raw_date("3/1(日) 官涌", ref), date(2027, 1, 3))

    def test_ambiguous_or_missing_date_returns_none(self) -> None:
        ref = date(2026, 12, 17)
        self.assertIsNone(parse_chinese_or_raw_date("長期招波友 逢星期二", ref))
        # Bare 3/5 without weekday is ambiguous (3 May vs 5 Mar) -> do not guess
        self.assertIsNone(parse_chinese_or_raw_date("Game 3/5 官涌", ref))


class TestWhatsAppAndFullDetection(unittest.TestCase):
    def test_whatsapp_extraction_requires_contact_context(self) -> None:
        self.assertEqual(
            extract_whatsapp_number("My WhatsApp / Signal: 9000-1111"),
            "90001111",
        )
        self.assertEqual(
            extract_whatsapp_number("有興趣請先聯絡會長: Organizer 60002222"),
            "60002222",
        )
        self.assertEqual(
            extract_whatsapp_number("報名電話 +852 5000 3333 唔該"),
            "50003333",
        )
        self.assertEqual(
            extract_whatsapp_number("Direct link https://wa.me/85255004444"),
            "55004444",
        )
        # Unrelated numbers must NOT be extracted
        self.assertIsNone(extract_whatsapp_number("Court #20261220 fee $60 per session"))
        self.assertIsNone(extract_whatsapp_number("Random booking ref 90009999 at hotel court 3"))

    def test_whatsapp_url_encoding(self) -> None:
        title = "Inter-Level: 18 Dec @ QES (2+2)"
        msg = f"你好，我想報名「{title}」，請問還有名額嗎？謝謝。"
        url = f"https://wa.me/85290001111?text={quote(msg, safe='')}"
        self.assertTrue(url.startswith("https://wa.me/85290001111?text="))
        self.assertNotIn(" ", url)
        self.assertIn("%2B", url)

    def test_full_detection(self) -> None:
        self.assertTrue(detect_is_full("[已滿] 官涌 2-4pm"))
        self.assertTrue(detect_is_full("12/20 香港公園 暫滿"))
        self.assertTrue(detect_is_full("QES 7-9pm FULL"))
        self.assertFalse(detect_is_full("Playful badminton session"))
        # Meetup maxTickets=1 waitlist approval trick must NOT be treated as FULL
        self.assertFalse(detect_is_full("All Levels @ SYP", going_count=17, max_spots=None))
        self.assertTrue(detect_is_full("Boundary St", going_count=7, max_spots=7))


class TestMeetupParser(unittest.TestCase):
    def test_parse_meetup_fixture(self) -> None:
        src = SourceConfig(
            id="meetup_canadians",
            source_group="meetup",
            label="Meetup · Canadians X HK",
            full_name="Canadians X Badminton Hong Kong",
            url="https://www.meetup.com/canadians-x-badminton-hong-kong/events/",
        )
        html = (FIXTURES / "meetup_sample.html").read_text(encoding="utf-8")
        items = parse_meetup_events_html(html, src, fetched_at=REF_NOW, max_recurring_days=21)
        by_id = {x["id"]: x for x in items}

        # 4 active upcoming within cap (past and distant recurring excluded)
        self.assertEqual(len(items), 4)
        self.assertNotIn("meetup:317000000", by_id)
        self.assertNotIn("meetup:recurring_far", by_id)
        self.assertIn("meetup:recurring_near", by_id)

        ev1 = by_id["meetup:317665181"]
        self.assertEqual(
            ev1["url"],
            "https://www.meetup.com/canadians-x-badminton-hong-kong/events/317665181/",
        )
        self.assertEqual(ev1["event_date"], "2026-12-18")
        self.assertEqual(ev1["whatsapp_number"], "90001111")
        self.assertEqual(ev1["venue"], "Queen Elizabeth Stadium")
        self.assertEqual(ev1["region"], "港島")
        self.assertEqual(ev1["district"], "灣仔")
        self.assertFalse(ev1["is_full"])
        self.assertEqual(ev1["going_count"], 10)
        self.assertEqual(ev1["max_spots"], 13)

        ev_full = by_id["meetup:317835867"]
        self.assertTrue(ev_full["is_full"])
        self.assertEqual(ev_full["whatsapp_number"], "60002222")

        ev_waitlist = by_id["meetup:317730660"]
        self.assertFalse(ev_waitlist["is_full"])
        self.assertIsNone(ev_waitlist["max_spots"])
        self.assertIsNone(ev_waitlist["whatsapp_number"])
        self.assertIsNone(ev_waitlist["excerpt"])


class TestDiscussParserAndDeduplication(unittest.TestCase):
    def test_parse_discuss_fixture_dedupe_and_sort(self) -> None:
        src_823 = SourceConfig(
            id="discuss_823",
            source_group="discuss",
            label="Discuss · 羽毛球活動交流",
            full_name="Discuss fid=823",
            url="https://www.discuss.com.hk/forumdisplay.php?fid=823",
        )
        src_281 = SourceConfig(
            id="discuss_281",
            source_group="discuss",
            label="Discuss · 羽毛球主版",
            full_name="Discuss fid=281",
            url="https://www.discuss.com.hk/forumdisplay.php?fid=281",
        )
        html = (FIXTURES / "discuss_fid823_sample.html").read_text(encoding="utf-8")
        parsed_823 = parse_discuss_forum_html(html, src_823, fetched_at=REF_NOW)
        parsed_281 = parse_discuss_forum_html(html, src_281, fetched_at=REF_NOW)

        # Sticky thread skipped -> 5 normal threads
        self.assertEqual(len(parsed_823), 5)
        self.assertNotIn("discuss:10000001", [x["id"] for x in parsed_823])

        # Dedupe preserves fid=823 over fid=281
        combined = deduplicate_listings(parsed_823 + parsed_281)
        self.assertEqual(len(combined), 5)
        self.assertTrue(all(x["source"] == "discuss_823" for x in combined))

        # Filter past & sort: past 12/10 removed; dated sorted ascending; undated last
        final = filter_and_sort_listings(combined, now_hk=REF_NOW)
        self.assertEqual(
            [x["id"] for x in final],
            [
                "discuss:32100003",  # 2026-12-19 (已滿)
                "discuss:32100001",  # 2026-12-20
                "discuss:32100002",  # 2027-01-03 (year rollover!)
                "discuss:32100004",  # None (undated kept after dated)
            ],
        )
        by_id = {x["id"]: x for x in final}
        self.assertEqual(by_id["discuss:32100002"]["event_date"], "2027-01-03")
        self.assertEqual(by_id["discuss:32100002"]["whatsapp_number"], "50003333")
        self.assertTrue(by_id["discuss:32100003"]["is_full"])
        self.assertIsNone(by_id["discuss:32100004"]["event_date"])

    def test_canonical_url_and_stable_id(self) -> None:
        u1 = "https://www.discuss.com.hk/viewthread.php?tid=32100001&extra=page%3D1"
        u2 = "https://www.discuss.com.hk/viewthread.php?tid=32100001"
        self.assertEqual(canonicalize_url(u1), canonicalize_url(u2))
        self.assertEqual(stable_id(canonicalize_url(u1)), "discuss:32100001")


class TestChiyikAndGoDaBallParsers(unittest.TestCase):
    def test_parse_chiyik_fixture(self) -> None:
        src = SourceConfig(
            id="chiyik",
            source_group="chiyik",
            label="今日有局",
            full_name="今日有局",
            url="https://badminton.chiyik.com/",
        )
        html = (FIXTURES / "chiyik_sample.html").read_text(encoding="utf-8")
        items = parse_chiyik_html(html, src, fetched_at=REF_NOW)
        self.assertEqual(len(items), 3)
        by_id = {x["id"]: x for x in items}

        d1 = by_id["discuss:32363470"]
        self.assertEqual(d1["source"], "chiyik_discuss")
        self.assertEqual(d1["source_group"], "discuss")
        self.assertEqual(d1["url"], "https://www.discuss.com.hk/viewthread.php?tid=32363470")
        self.assertEqual(d1["district"], "黃大仙")
        self.assertEqual(d1["region"], "九龍")
        self.assertEqual(d1["spots_open"], 2)
        self.assertFalse(d1["is_full"])
        self.assertIsNone(d1["whatsapp_number"])

        d_full = by_id["discuss:32363471"]
        self.assertTrue(d_full["is_full"])
        self.assertEqual(d_full["spots_open"], 0)

        sub = by_id["chiyik:abc-123"]
        self.assertEqual(sub["source"], "chiyik_community")
        self.assertEqual(sub["source_group"], "chiyik")
        self.assertEqual(sub["url"], "https://badminton.chiyik.com/submission/abc-123")
        self.assertEqual(sub["whatsapp_number"], "90001111")

    def test_parse_godaball_fixture(self) -> None:
        src = SourceConfig(
            id="godaball",
            source_group="godaball",
            label="去打波 GoDaBall",
            full_name="去打波 GoDaBall",
            url="https://godaball.com/",
        )
        html = (FIXTURES / "godaball_sample.html").read_text(encoding="utf-8")
        items = parse_godaball_html(html, src, fetched_at=REF_NOW, max_days=21)
        # Distant 2027-03-10 event excluded by 21-day cap
        self.assertEqual(len(items), 2)
        by_id = {x["id"]: x for x in items}

        g1 = by_id["godaball:70916"]
        self.assertEqual(g1["url"], "https://godaball.com/event/70916")
        self.assertEqual(g1["venue"], "坑口體育館")
        self.assertEqual(g1["district"], "西貢")
        self.assertEqual(g1["region"], "新界")
        self.assertIn("坑口體育館", g1["title"])
        self.assertIn("初中–初高", g1["title"])
        self.assertIn("$65", g1["title"])
        self.assertFalse(g1["is_full"])
        self.assertEqual(g1["spots_open"], 2)
        self.assertIsNone(g1["whatsapp_number"])

        g2 = by_id["godaball:70917"]
        self.assertTrue(g2["is_full"])
        self.assertEqual(g2["region"], "港島")

    def test_region_resolution_does_not_guess_unknown(self) -> None:
        self.assertEqual(resolve_region_and_district(district="油尖旺"), ("九龍", "油尖旺"))
        self.assertEqual(resolve_region_and_district(title="19/12 @ HK Park 8-10pm"), ("港島", "中西區"))
        self.assertEqual(resolve_region_and_district(title="Palace One Club Session 3-6pm"), (None, None))

    def test_parse_badmintonhk_sitemap_fixture(self) -> None:
        src = SourceConfig(
            id="badmintonhk",
            source_group="badmintonhk",
            label="街場約戰 BadmintonHK",
            full_name="羽毛球街場約戰",
            url="https://www.badmintonhk.com/sitemap.xml",
        )
        xml_text = (FIXTURES / "badmintonhk_sitemap_sample.xml").read_text(encoding="utf-8")
        items = parse_badmintonhk_sitemap_xml(xml_text, src, fetched_at=REF_NOW, max_days=21)
        # Past 2026-02-21 and non-session /sessions skipped -> 2 upcoming sessions
        self.assertEqual(len(items), 2)
        by_id = {x["id"]: x for x in items}

        b1 = by_id["badmintonhk:8b7267c9"]
        self.assertEqual(b1["venue"], "官涌體育館")
        self.assertEqual(b1["region"], "九龍")
        self.assertEqual(b1["district"], "油尖旺")
        self.assertEqual(b1["event_date"], "2026-12-18")

        b2 = by_id["badmintonhk:f45f33b9"]
        self.assertEqual(b2["venue"], "保安道體育館")
        self.assertEqual(b2["region"], "九龍")
        self.assertEqual(b2["district"], "深水埗")
        self.assertIn("單打", b2["title"])
        self.assertIsNotNone(b2["transit_min"])

    def test_transit_time_estimates(self) -> None:
        # Ho Man Tin SC is walkable from ONMANTIN, MTR from Sheung Wan
        hmt = estimate_transit_times(venue="何文田體育館", district="九龍城")
        self.assertIsNotNone(hmt)
        self.assertEqual(hmt["onmantin"]["mode"], "walk")
        self.assertEqual(hmt["sheung_wan"]["mode"], "mtr")
        self.assertLess(hmt["onmantin"]["minutes"], hmt["sheung_wan"]["minutes"])

        # Sheung Wan SC is walkable from Sheung Wan, MTR from ONMANTIN
        sw = estimate_transit_times(venue="上環體育館", district="中西區")
        self.assertIsNotNone(sw)
        self.assertEqual(sw["sheung_wan"]["mode"], "walk")
        self.assertEqual(sw["onmantin"]["mode"], "mtr")
        self.assertLess(sw["sheung_wan"]["minutes"], sw["onmantin"]["minutes"])

        # Shun Lee Estate SC / Aberdeen SC require MTR + Bus from both origins
        sl = estimate_transit_times(venue="順利邨體育館", district="觀塘")
        self.assertIsNotNone(sl)
        self.assertEqual(sl["onmantin"]["mode"], "mtr_bus")
        self.assertEqual(sl["sheung_wan"]["mode"], "mtr_bus")

        # Unknown location returns None (no guessing)
        self.assertIsNone(estimate_transit_times(venue=None, district=None, title="Palace One Club Session"))

    def test_timed_sorts_before_date_only_and_late_today_hidden(self) -> None:
        late_now = datetime(2026, 12, 17, 22, 0, 0, tzinfo=HK_TZ)
        items = [
            {
                "id": "bhk:today",
                "source_group": "badmintonhk",
                "url": "https://www.badmintonhk.com/sessions/a-2026-12-17-111111",
                "event_date": "2026-12-17",
                "event_datetime": None,
            },
            {
                "id": "bhk:tomorrow",
                "source_group": "badmintonhk",
                "url": "https://www.badmintonhk.com/sessions/b-2026-12-18-222222",
                "event_date": "2026-12-18",
                "event_datetime": None,
            },
            {
                "id": "discuss:tomorrow_timed",
                "source_group": "discuss",
                "url": "https://www.discuss.com.hk/viewthread.php?tid=12345",
                "event_date": "2026-12-18",
                "event_datetime": "2026-12-18T21:00:00+08:00",
            },
        ]
        result = filter_and_sort_listings(items, now_hk=late_now)
        # Date-only today hidden after 21:00; timed tomorrow sorts ahead of date-only tomorrow
        self.assertEqual([x["id"] for x in result], ["discuss:tomorrow_timed", "bhk:tomorrow"])


if __name__ == "__main__":
    unittest.main()
