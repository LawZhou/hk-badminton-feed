"""Source registry for HK Badminton Games Feed."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List


@dataclass(frozen=True)
class SourceConfig:
    id: str
    source_group: str  # "meetup" or "discuss"
    label: str
    full_name: str
    url: str
    enabled: bool = True
    disabled_reason: str = ""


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
]

DISCUSS_SOURCES: List[SourceConfig] = [
    SourceConfig(
        id="discuss_823",
        source_group="discuss",
        label="Discuss · 羽毛球活動交流",
        full_name="Discuss.com.hk 羽毛球活動交流 (fid=823)",
        url="https://www.discuss.com.hk/forumdisplay.php?fid=823",
        enabled=False,
        disabled_reason=(
            "Blocked by Cloudflare Managed Challenge (HTTP 403) on both robots.txt and forum pages; "
            "not bypassed by policy. Parser is ready and tested with fixtures."
        ),
    ),
    SourceConfig(
        id="discuss_281",
        source_group="discuss",
        label="Discuss · 羽毛球主版",
        full_name="Discuss.com.hk 羽毛球 (fid=281)",
        url="https://www.discuss.com.hk/forumdisplay.php?fid=281",
        enabled=False,
        disabled_reason=(
            "Blocked by Cloudflare Managed Challenge (HTTP 403) on both robots.txt and forum pages; "
            "not bypassed by policy."
        ),
    ),
]

ALL_SOURCES: List[SourceConfig] = DISCUSS_SOURCES + MEETUP_SOURCES
