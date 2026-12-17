"""Offline Hong Kong transit time & transport mode estimator from ONMANTIN and Sheung Wan.

Uses known coordinates for ~95+ HK badminton venues (with 18-district centroid fallback)
and Hong Kong MTR stations to classify whether a trip needs:
  - "walk"    (walkable from origin)
  - "mtr"     (MTR directly near venue)
  - "mtr_bus" (MTR plus bus/minibus/LRT transfer)
Never guesses when neither venue nor district is known.
"""

from __future__ import annotations

import math
import re
from typing import Dict, Optional, Tuple

# (latitude, longitude, is_hong_kong_island)
Coord = Tuple[float, float, bool]

ORIGINS: Dict[str, Coord] = {
    "onmantin": (22.3091, 114.1827, False),    # ONMANTIN (朗賢峯), Ho Man Tin MTR
    "sheung_wan": (22.2866, 114.1516, True),   # Sheung Wan MTR Station
}

# Major Hong Kong MTR stations (lat, lng, is_hk_island) for MTR vs MTR+Bus classification
_MTR_STATIONS: Tuple[Coord, ...] = (
    # Island Line
    (22.2813, 114.1289, True),  # Kennedy Town
    (22.2840, 114.1356, True),  # HKU
    (22.2858, 114.1427, True),  # Sai Ying Pun
    (22.2866, 114.1516, True),  # Sheung Wan
    (22.2819, 114.1582, True),  # Central
    (22.2790, 114.1655, True),  # Admiralty
    (22.2775, 114.1731, True),  # Wan Chai
    (22.2818, 114.1753, True),  # Exhibition Centre
    (22.2802, 114.1851, True),  # Causeway Bay
    (22.2827, 114.1917, True),  # Tin Hau
    (22.2881, 114.1935, True),  # Fortress Hill
    (22.2909, 114.2007, True),  # North Point
    (22.2879, 114.2097, True),  # Quarry Bay
    (22.2846, 114.2165, True),  # Tai Koo
    (22.2814, 114.2220, True),  # Sai Wan Ho
    (22.2791, 114.2286, True),  # Shau Kei Wan
    (22.2769, 114.2397, True),  # Heng Fa Chuen
    (22.2643, 114.2371, True),  # Chai Wan
    # South Island Line
    (22.2481, 114.1681, True),  # Wong Chuk Hang
    (22.2435, 114.1554, True),  # Lei Tung
    (22.2425, 114.1490, True),  # South Horizons
    # Tsuen Wan / Kwun Tong / Tuen Ma / Tung Chung / East Rail — Kowloon
    (22.2976, 114.1722, False),  # Tsim Sha Tsui / East TST
    (22.3049, 114.1717, False),  # Jordan
    (22.3048, 114.1665, False),  # Austin
    (22.3048, 114.1615, False),  # Kowloon
    (22.3130, 114.1707, False),  # Yau Ma Tei
    (22.3193, 114.1694, False),  # Mong Kok
    (22.3222, 114.1728, False),  # Mong Kok East
    (22.3246, 114.1683, False),  # Prince Edward
    (22.3178, 114.1602, False),  # Olympic
    (22.3268, 114.1536, False),  # Nam Cheong
    (22.3308, 114.1622, False),  # Sham Shui Po
    (22.3354, 114.1563, False),  # Cheung Sha Wan
    (22.3373, 114.1483, False),  # Lai Chi Kok
    (22.3379, 114.1376, False),  # Mei Foo
    (22.3320, 114.1687, False),  # Shek Kip Mei
    (22.3369, 114.1761, False),  # Kowloon Tong
    (22.3029, 114.1816, False),  # Hung Hom
    (22.3051, 114.1895, False),  # Whampoa
    (22.3091, 114.1827, False),  # Ho Man Tin
    (22.3173, 114.1877, False),  # To Kwa Wan
    (22.3257, 114.1912, False),  # Sung Wong Toi
    (22.3307, 114.1997, False),  # Kai Tak
    (22.3381, 114.1872, False),  # Lok Fu
    (22.3417, 114.1938, False),  # Wong Tai Sin
    (22.3401, 114.2017, False),  # Diamond Hill
    (22.3349, 114.2089, False),  # Choi Hung
    (22.3235, 114.2141, False),  # Kowloon Bay
    (22.3154, 114.2191, False),  # Ngau Tau Kok
    (22.3122, 114.2264, False),  # Kwun Tong
    (22.3067, 114.2330, False),  # Lam Tin
    (22.2955, 114.2374, False),  # Yau Tong
    # New Territories — TKO / Kwai Tsing / Tsuen Wan
    (22.3043, 114.2525, False),  # Tiu Keng Leng
    (22.3075, 114.2600, False),  # Tseung Kwan O
    (22.2957, 114.2688, False),  # LOHAS Park
    (22.3157, 114.2644, False),  # Hang Hau
    (22.3226, 114.2582, False),  # Po Lam
    (22.3571, 114.1279, False),  # Kwai Fong
    (22.3633, 114.1311, False),  # Kwai Hing
    (22.3705, 114.1251, False),  # Tai Wo Hau
    (22.3736, 114.1178, False),  # Tsuen Wan
    (22.3686, 114.1097, False),  # Tsuen Wan West
    (22.3585, 114.1070, False),  # Tsing Yi
    # New Territories — Sha Tin / Tai Po / North
    (22.3646, 114.1707, False),  # Hin Keng
    (22.3731, 114.1786, False),  # Tai Wai
    (22.3747, 114.1862, False),  # Che Kung Temple
    (22.3772, 114.1954, False),  # Sha Tin Wai
    (22.3826, 114.1879, False),  # Sha Tin
    (22.3829, 114.2036, False),  # City One
    (22.3953, 114.1982, False),  # Fo Tan
    (22.4176, 114.2259, False),  # Heng On
    (22.4248, 114.2315, False),  # Ma On Shan
    (22.4288, 114.2439, False),  # Wu Kai Sha
    (22.4446, 114.1705, False),  # Tai Po Market
    (22.4510, 114.1611, False),  # Tai Wo
    (22.4921, 114.1387, False),  # Fanling
    (22.5011, 114.1279, False),  # Sheung Shui
    # New Territories — Tuen Mun / Yuen Long / Islands
    (22.3952, 113.9731, False),  # Tuen Mun
    (22.4117, 113.9788, False),  # Siu Hong
    (22.4481, 114.0044, False),  # Tin Shui Wai
    (22.4478, 114.0252, False),  # Long Ping
    (22.4461, 114.0353, False),  # Yuen Long
    (22.2892, 113.9416, False),  # Tung Chung
)

# Exact coordinates for major Hong Kong LCSD sports centres & community halls
_VENUE_COORDS: Tuple[Tuple[re.Pattern, Coord], ...] = (
    # Hong Kong Island — Central & Western
    (re.compile(r"sheung\s+wan|上環", re.I), (22.2860, 114.1497, True)),
    (re.compile(r"sai\s+ying\s+pun|西營盤", re.I), (22.2863, 114.1430, True)),
    (re.compile(r"sun\s+yat\s+sen|中山紀念公園", re.I), (22.2896, 114.1456, True)),
    (re.compile(r"shek\s+tong\s+tsui|石塘咀", re.I), (22.2862, 114.1361, True)),
    (re.compile(r"smithfield|士美非路", re.I), (22.2817, 114.1288, True)),
    (re.compile(r"hk\s+park|hong\s+kong\s+park|香港公園", re.I), (22.2768, 114.1604, True)),
    # Hong Kong Island — Wan Chai
    (re.compile(r"queen\s+elizabeth|\bqes\b|伊利沙伯", re.I), (22.2752, 114.1788, True)),
    (re.compile(r"lockhart\s+road|駱克道", re.I), (22.2797, 114.1818, True)),
    (re.compile(r"harbour\s+r(?:oa)?d|港灣道", re.I), (22.2806, 114.1753, True)),
    (re.compile(r"wong\s+nai\s+chung|黃泥涌", re.I), (22.2693, 114.1862, True)),
    # Hong Kong Island — Eastern
    (re.compile(r"java\s+road|渣華道", re.I), (22.2923, 114.1997, True)),
    (re.compile(r"quarry\s+bay|\bqb\b|鰂魚涌", re.I), (22.2886, 114.2102, True)),
    (re.compile(r"sai\s+wan\s+ho|西灣河", re.I), (22.2819, 114.2225, True)),
    (re.compile(r"island\s+east|港島東", re.I), (22.2848, 114.2222, True)),
    (re.compile(r"chai\s+wan|柴灣", re.I), (22.2654, 114.2400, True)),
    (re.compile(r"siu\s+sai\s+wan|小西灣", re.I), (22.2628, 114.2498, True)),
    (re.compile(r"heng\s+fa\s+chuen|杏花邨", re.I), (22.2772, 114.2398, True)),
    # Hong Kong Island — Southern
    (re.compile(r"aberdeen|香港仔", re.I), (22.2484, 114.1553, True)),
    (re.compile(r"yue\s+kwong\s+road|漁光道", re.I), (22.2508, 114.1573, True)),
    (re.compile(r"ap\s+lei\s+chau|鴨脷洲", re.I), (22.2446, 114.1557, True)),
    (re.compile(r"wong\s+chuk\s+hang|黃竹坑", re.I), (22.2486, 114.1670, True)),
    (re.compile(r"stanley|赤柱", re.I), (22.2194, 114.2119, True)),
    # Kowloon — Yau Tsim Mong
    (re.compile(r"kowloon\s+park|九龍公園", re.I), (22.3016, 114.1704, False)),
    (re.compile(r"kwun\s+chung|官涌", re.I), (22.3042, 114.1686, False)),
    (re.compile(r"tai\s+kok\s+tsui|大角咀", re.I), (22.3212, 114.1620, False)),
    (re.compile(r"fa\s+yuen\s+st|花園街", re.I), (22.3212, 114.1703, False)),
    (re.compile(r"boundary\s+st|界限街", re.I), (22.3264, 114.1705, False)),
    # Kowloon — Sham Shui Po
    (re.compile(r"pei\s+ho\s+st|北河街", re.I), (22.3303, 114.1610, False)),
    (re.compile(r"shek\s+kip\s+mei|石硤尾", re.I), (22.3340, 114.1674, False)),
    (re.compile(r"pak\s+tin|白田", re.I), (22.3372, 114.1669, False)),
    (re.compile(r"sham\s+shui\s+po|深水埗體育館", re.I), (22.3318, 114.1550, False)),
    (re.compile(r"po\s+on\s+road|保安道", re.I), (22.3396, 114.1563, False)),
    (re.compile(r"cheung\s+sha\s+wan|長沙灣", re.I), (22.3373, 114.1537, False)),
    (re.compile(r"lai\s+chi\s+kok|荔枝角", re.I), (22.3390, 114.1365, False)),
    # Kowloon — Kowloon City
    (re.compile(r"ho\s+man\s+tin|何文田|fat\s+kwong|佛光街", re.I), (22.3137, 114.1816, False)),
    (re.compile(r"hung\s+hom|紅磡|bailey\s+st|庇利街", re.I), (22.3095, 114.1886, False)),
    (re.compile(r"to\s+kwa\s+wan|土瓜灣", re.I), (22.3173, 114.1904, False)),
    (re.compile(r"kowloon\s+city|九龍城體育館", re.I), (22.3292, 114.1887, False)),
    (re.compile(r"east\s+kai\s+tak|東啟德", re.I), (22.3340, 114.2016, False)),
    (re.compile(r"kai\s+tak|啟德", re.I), (22.3282, 114.2025, False)),
    # Kowloon — Wong Tai Sin
    (re.compile(r"choi\s+hung|彩虹道", re.I), (22.3396, 114.1955, False)),
    (re.compile(r"morse\s+park|摩士公園", re.I), (22.3389, 114.1912, False)),
    (re.compile(r"ma\s+chai\s+hang|馬仔坑", re.I), (22.3446, 114.1892, False)),
    (re.compile(r"chuk\s+yuen|竹園", re.I), (22.3455, 114.1931, False)),
    (re.compile(r"po\s+kong\s+village|蒲崗村道", re.I), (22.3452, 114.2054, False)),
    (re.compile(r"ngau\s+chi\s+wan|牛池灣", re.I), (22.3345, 114.2089, False)),
    # Kowloon — Kwun Tong
    (re.compile(r"kowloon\s+bay|九龍灣", re.I), (22.3285, 114.2107, False)),
    (re.compile(r"choi\s+wing\s+road|彩榮路", re.I), (22.3316, 114.2156, False)),
    (re.compile(r"ngau\s+tau\s+kok|牛頭角|chun\s+wah|振華道", re.I), (22.3210, 114.2192, False)),
    (re.compile(r"shun\s+lee|順利邨", re.I), (22.3303, 114.2266, False)),
    (re.compile(r"shui\s+wo\s+st|瑞和街", re.I), (22.3168, 114.2225, False)),
    (re.compile(r"hiu\s+kwong\s+st|曉光街", re.I), (22.3198, 114.2289, False)),
    (re.compile(r"lam\s+tin|藍田", re.I), (22.3097, 114.2367, False)),
    (re.compile(r"lei\s+yue\s+mun|鯉魚門", re.I), (22.2957, 114.2389, False)),
    # New Territories — Sai Kung / TKO
    (re.compile(r"tiu\s+keng\s+leng|調景嶺", re.I), (22.3046, 114.2528, False)),
    (re.compile(r"香港單車館|velodrome", re.I), (22.3128, 114.2623, False)),
    (re.compile(r"tseung\s+kwan\s+o|將軍澳體育館", re.I), (22.3194, 114.2597, False)),
    (re.compile(r"po\s+lam|寶林", re.I), (22.3247, 114.2557, False)),
    (re.compile(r"hang\s+hau|坑口", re.I), (22.3165, 114.2673, False)),
    (re.compile(r"日出康城|lohas\s+park", re.I), (22.2955, 114.2708, False)),
    # New Territories — Kwai Tsing
    (re.compile(r"osman\s+ramju|林士德", re.I), (22.3596, 114.1292, False)),
    (re.compile(r"north\s+kwai\s+chung|北葵涌", re.I), (22.3694, 114.1369, False)),
    (re.compile(r"tsing\s+yi\s+southwest|青衣西南", re.I), (22.3452, 114.1016, False)),
    (re.compile(r"fung\s+shue\s+wo|楓樹窩", re.I), (22.3578, 114.1030, False)),
    (re.compile(r"cheung\s+fat|長發", re.I), (22.3627, 114.1031, False)),
    (re.compile(r"tsing\s+yi|青衣體育館", re.I), (22.3534, 114.1069, False)),
    # New Territories — Tsuen Wan
    (re.compile(r"tai\s+wo\s+hau|大窩口", re.I), (22.3695, 114.1243, False)),
    (re.compile(r"yeung\s+uk\s+road|楊屋道", re.I), (22.3695, 114.1135, False)),
    (re.compile(r"wai\s+tsuen|蕙荃", re.I), (22.3728, 114.1211, False)),
    (re.compile(r"tsuen\s+wan|荃灣體育館|荃景圍", re.I), (22.3712, 114.1112, False)),
    # New Territories — Sha Tin
    (re.compile(r"che\s+kung|車公廟", re.I), (22.3740, 114.1846, False)),
    (re.compile(r"hin\s+keng|顯徑", re.I), (22.3646, 114.1731, False)),
    (re.compile(r"mei\s+lam|美林", re.I), (22.3792, 114.1749, False)),
    (re.compile(r"yuen\s+wo|源禾路", re.I), (22.3852, 114.1920, False)),
    (re.compile(r"yuen\s+chau\s+kok|圓洲角", re.I), (22.3827, 114.2054, False)),
    (re.compile(r"fo\s+tan|火炭", re.I), (22.3956, 114.1981, False)),
    (re.compile(r"heng\s+on|恆安", re.I), (22.4167, 114.2269, False)),
    (re.compile(r"ma\s+on\s+shan|馬鞍山", re.I), (22.4259, 114.2314, False)),
    (re.compile(r"wu\s+kai\s+sha|烏溪沙", re.I), (22.4292, 114.2435, False)),
    # New Territories — Tai Po
    (re.compile(r"tai\s+po\s+hui|大埔墟", re.I), (22.4455, 114.1670, False)),
    (re.compile(r"tung\s+cheong\s+st|東昌街", re.I), (22.4480, 114.1691, False)),
    (re.compile(r"tai\s+wo|太和", re.I), (22.4508, 114.1610, False)),
    (re.compile(r"fu\s+shin|富善|fu\s+heng|富亨|tai\s+po|大埔體育館", re.I), (22.4547, 114.1725, False)),
    # New Territories — Tuen Mun
    (re.compile(r"yau\s+oi|友愛", re.I), (22.3879, 113.9740, False)),
    (re.compile(r"siu\s+lun|兆麟", re.I), (22.3845, 113.9781, False)),
    (re.compile(r"tai\s+hing|大興", re.I), (22.4033, 113.9701, False)),
    (re.compile(r"leung\s+tin|良田|tuen\s+mun|屯門", re.I), (22.4068, 113.9648, False)),
    # New Territories — Yuen Long
    (re.compile(r"fung\s+kam|鳳琴街|yuen\s+long|元朗體育館", re.I), (22.4431, 114.0327, False)),
    (re.compile(r"long\s+ping|朗屏", re.I), (22.4478, 114.0252, False)),
    (re.compile(r"tin\s+shui|天瑞|tin\s+fai|天暉路|tin\s+shui\s+wai|天水圍", re.I), (22.4596, 113.9985, False)),
    # New Territories — North
    (re.compile(r"po\s+wing\s+road|保榮路", re.I), (22.4957, 114.1306, False)),
    (re.compile(r"lung\s+sum|龍琛路|sheung\s+shui|上水", re.I), (22.5050, 114.1292, False)),
    (re.compile(r"wo\s+hing|和興|luen\s+wo\s+hui|聯和墟|fanling|粉嶺", re.I), (22.4930, 114.1436, False)),
    # New Territories — Islands
    (re.compile(r"tung\s+chung|東涌", re.I), (22.2896, 113.9416, False)),
)

# 18-district centroid fallbacks when specific venue coordinates aren't matched
_DISTRICT_COORDS: Dict[str, Coord] = {
    "中西區": (22.2855, 114.1500, True),
    "灣仔": (22.2775, 114.1780, True),
    "東區": (22.2840, 114.2180, True),
    "南區": (22.2480, 114.1580, True),
    "油尖旺": (22.3130, 114.1690, False),
    "深水埗": (22.3330, 114.1590, False),
    "九龍城": (22.3200, 114.1890, False),
    "黃大仙": (22.3410, 114.1970, False),
    "觀塘": (22.3170, 114.2240, False),
    "葵青": (22.3570, 114.1180, False),
    "荃灣": (22.3710, 114.1150, False),
    "屯門": (22.3930, 113.9730, False),
    "元朗": (22.4450, 114.0280, False),
    "北區": (22.4980, 114.1360, False),
    "大埔": (22.4490, 114.1680, False),
    "沙田": (22.3820, 114.1900, False),
    "西貢": (22.3140, 114.2600, False),
    "離島": (22.2896, 113.9416, False),
}


def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    return 2.0 * r * math.asin(math.sqrt(a))


def _nearest_mtr_km(dest: Coord) -> float:
    best = 999.0
    for st in _MTR_STATIONS:
        if st[2] != dest[2]:
            continue
        d = _haversine_km(dest[0], dest[1], st[0], st[1])
        if d < best:
            best = d
    return best


def resolve_venue_coord(
    venue: Optional[str] = None,
    district: Optional[str] = None,
    title: Optional[str] = None,
) -> Optional[Coord]:
    """Resolve approximate HK venue coordinates without guessing unknown locations."""
    for text in (venue, title):
        if not text:
            continue
        for pat, coord in _VENUE_COORDS:
            if pat.search(text):
                return coord
    if district and district in _DISTRICT_COORDS:
        return _DISTRICT_COORDS[district]
    return None


# Venues separated from nearby MTR by water/steep hills that realistically need a bus/minibus
_FORCE_BUS_TRANSFER_RE = re.compile(
    r"aberdeen|香港仔|yue\s+kwong\s+road|漁光道|stanley|赤柱|po\s+kong\s+village|蒲崗村道",
    re.IGNORECASE,
)


def estimate_single_transit(
    origin: Coord,
    dest: Coord,
    force_bus: bool = False,
) -> Dict[str, object]:
    """Estimate realistic HK door-to-door transit time and mode ('walk', 'mtr', 'mtr_bus')."""
    dist_km = _haversine_km(origin[0], origin[1], dest[0], dest[1])
    same_side = origin[2] == dest[2]

    # 1. Directly walkable from origin on the same side of the harbour (~<= 12-14 min walk)
    if same_side and dist_km < 0.95:
        walk_min = max(5, int(round(dist_km / 0.072 + 2.0)))
        return {"minutes": walk_min, "mode": "walk"}

    # 2. Check if destination is within walking distance of an MTR station
    mtr_dist_km = _nearest_mtr_km(dest)
    needs_bus = force_bus or mtr_dist_km > 0.85
    mode = "mtr_bus" if needs_bus else "mtr"

    minutes = 10.0
    if dist_km <= 5.0:
        minutes += dist_km * 2.8
    else:
        minutes += 5.0 * 2.8 + (dist_km - 5.0) * 1.65

    if not same_side:
        minutes += 6.0
    if needs_bus:
        minutes += 7.0

    return {"minutes": max(6, int(round(minutes))), "mode": mode}


def estimate_transit_times(
    venue: Optional[str] = None,
    district: Optional[str] = None,
    title: Optional[str] = None,
) -> Optional[Dict[str, Dict[str, object]]]:
    """Return estimated transit minutes & mode from ONMANTIN and Sheung Wan, or None."""
    dest = resolve_venue_coord(venue=venue, district=district, title=title)
    if dest is None:
        return None
    text = f"{venue or ''} {title or ''}"
    force_bus = bool(_FORCE_BUS_TRANSFER_RE.search(text))
    return {
        "onmantin": estimate_single_transit(ORIGINS["onmantin"], dest, force_bus=force_bus),
        "sheung_wan": estimate_single_transit(ORIGINS["sheung_wan"], dest, force_bus=force_bus),
    }
