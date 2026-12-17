"""Source registry for HK Badminton Games Feed."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List


@dataclass(frozen=True)
class SourceConfig:
    id: str
    source_group: str  # "discuss", "chiyik", "godaball", "badmintonhk", or "meetup"
    label: str
    full_name: str
    url: str
    enabled: bool = True
    disabled_reason: str = ""
    require_badminton_keyword: bool = False


DISCUSS_SOURCES: List[SourceConfig] = [
    SourceConfig(
        id="discuss_823",
        source_group="discuss",
        label="Discuss · 羽毛球活動交流 (Direct)",
        full_name="Discuss.com.hk 羽毛球活動交流 (fid=823)",
        url="https://www.discuss.com.hk/forumdisplay.php?fid=823",
        enabled=False,
        disabled_reason=(
            "Direct crawl blocked by Cloudflare Managed Challenge (HTTP 403); not bypassed by policy. "
            "Current Discuss threads are included via 今日有局 (badminton.chiyik.com)."
        ),
    ),
    SourceConfig(
        id="discuss_281",
        source_group="discuss",
        label="Discuss · 羽毛球主版 (Direct)",
        full_name="Discuss.com.hk 羽毛球 (fid=281)",
        url="https://www.discuss.com.hk/forumdisplay.php?fid=281",
        enabled=False,
        disabled_reason=(
            "Direct crawl blocked by Cloudflare Managed Challenge (HTTP 403); not bypassed by policy."
        ),
    ),
]

AGGREGATOR_SOURCES: List[SourceConfig] = [
    SourceConfig(
        id="chiyik",
        source_group="chiyik",
        label="今日有局",
        full_name="今日有局 (badminton.chiyik.com — Discuss & community listings)",
        url="https://badminton.chiyik.com/",
    ),
    SourceConfig(
        id="godaball",
        source_group="godaball",
        label="去打波 GoDaBall",
        full_name="去打波 GoDaBall (godaball.com)",
        url="https://godaball.com/",
    ),
    SourceConfig(
        id="badmintonhk",
        source_group="badmintonhk",
        label="街場約戰 BadmintonHK",
        full_name="羽毛球街場約戰 (badmintonhk.com public sitemap)",
        url="https://www.badmintonhk.com/sitemap.xml",
    ),
]

MEETUP_SOURCES: List[SourceConfig] = [
    SourceConfig(
        id="meetup_hkbmg",
        source_group="meetup",
        label="Meetup · HKBMG",
        full_name="Hong Kong Badminton Meetup Group (HKBMG)",
        url="https://www.meetup.com/hongkong-badminton/events/",
    ),
    SourceConfig(
        id="meetup_happy",
        source_group="meetup",
        label="Meetup · HK Happy",
        full_name="HK Happy Badminton Group",
        url="https://www.meetup.com/hk-happy-badminton-group/events/",
    ),
    SourceConfig(
        id="meetup_pobc",
        source_group="meetup",
        label="Meetup · P.O.B.C.",
        full_name="Badminton In HongKong (P.O.B.C.)",
        url="https://www.meetup.com/p-o-b-c-in-hongkong-badminton/events/",
    ),
    SourceConfig(
        id="meetup_funminton",
        source_group="meetup",
        label="Meetup · FUNMINTON",
        full_name="Badminton Hong Kong - FUNMINTON CLUB",
        url="https://www.meetup.com/hk-funminton-club/events/",
    ),
    SourceConfig(
        id="meetup_canadians",
        source_group="meetup",
        label="Meetup · Canadians X HK",
        full_name="Canadians X Badminton Hong Kong",
        url="https://www.meetup.com/canadians-x-badminton-hong-kong/events/",
    ),
    SourceConfig(
        id="meetup_kowloon_tst",
        source_group="meetup",
        label="Meetup · Kowloon TST",
        full_name="Kowloon (TST) Badminton Meetup",
        url="https://www.meetup.com/kowloon-tst-badminton-meetup/events/",
    ),
    SourceConfig(
        id="meetup_early",
        source_group="meetup",
        label="Meetup · Early Badminton",
        full_name="Early Badminton 清晨羽毛球",
        url="https://www.meetup.com/early-badminton/events/",
    ),
    SourceConfig(
        id="meetup_enjoy",
        source_group="meetup",
        label="Meetup · Enjoy Badminton",
        full_name="Hong Kong Enjoy Badminton Meetup Group",
        url="https://www.meetup.com/hong-kong-enjoy-badminton-meetup-group/events/",
    ),
    SourceConfig(
        id="meetup_funfun",
        source_group="meetup",
        label="Meetup · HK Fun Fun",
        full_name="Hong Kong Fun Fun Meetup Group (Badminton events)",
        url="https://www.meetup.com/hong-kong-fun-fun-meetup-group/events/",
        require_badminton_keyword=True,
    ),
]

ALL_SOURCES: List[SourceConfig] = DISCUSS_SOURCES + AGGREGATOR_SOURCES + MEETUP_SOURCES
