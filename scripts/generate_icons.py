"""Generate crisp anti-aliased PNG PWA icons (180, 192, 512) using Python stdlib only."""

from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path
from typing import Tuple


def _dist_seg(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> float:
    dx, dy = x2 - x1, y2 - y1
    l2 = dx * dx + dy * dy
    if l2 == 0:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def _blend(dst: Tuple[float, float, float], src: Tuple[float, float, float], alpha: float) -> Tuple[float, float, float]:
    a = max(0.0, min(1.0, alpha))
    return (
        dst[0] * (1.0 - a) + src[0] * a,
        dst[1] * (1.0 - a) + src[1] * a,
        dst[2] * (1.0 - a) + src[2] * a,
    )


def _sample(nx: float, ny: float) -> Tuple[float, float, float]:
    """Sample icon color at normalized coords in [0, 1] x [0, 1]."""
    # Deep badminton court green gradient
    t = 0.5 * (nx + ny)
    col = (
        15.0 * (1 - t) + 9.0 * t,
        118.0 * (1 - t) + 74.0 * t,
        83.0 * (1 - t) + 52.0 * t,
    )

    # Subtle inner court border
    bx = abs(nx - 0.5)
    by = abs(ny - 0.5)
    border_d = abs(max(bx, by) - 0.415)
    if border_d < 0.008 and max(bx, by) < 0.43:
        col = _blend(col, (255.0, 255.0, 255.0), 0.18 * (1.0 - border_d / 0.008))

    # Rotate coordinates around center (0.5, 0.52) by +35 deg so shuttlecock tilts -35 deg
    cx, cy = nx - 0.50, ny - 0.52
    ang = math.radians(35.0)
    ca, sa = math.cos(ang), math.sin(ang)
    rx = cx * ca - cy * sa
    ry = cx * sa + cy * ca

    # Feather trapezoid: top y=-0.25 (half-w=0.17), bottom y=0.06 (half-w=0.075)
    if -0.25 <= ry <= 0.06:
        frac = (ry - (-0.25)) / 0.31
        hw = 0.17 * (1.0 - frac) + 0.075 * frac
        if abs(rx) <= hw:
            col = _blend(col, (255.0, 255.0, 255.0), 0.18)

    # Feather struts & cross bands
    segments = [
        (-0.17, -0.25, -0.075, 0.06, 0.015),
        (0.17, -0.25, 0.075, 0.06, 0.015),
        (-0.17, -0.25, 0.17, -0.25, 0.014),
        (-0.085, -0.25, -0.036, 0.06, 0.011),
        (0.0, -0.25, 0.0, 0.06, 0.011),
        (0.085, -0.25, 0.036, 0.06, 0.011),
        (-0.128, -0.11, 0.128, -0.11, 0.011),
        (-0.095, -0.02, 0.095, -0.02, 0.011),
    ]
    for x1, y1, x2, y2, w in segments:
        d = _dist_seg(rx, ry, x1, y1, x2, y2)
        if d < w + 0.006:
            a = max(0.0, min(1.0, (w + 0.006 - d) / 0.008))
            col = _blend(col, (255.0, 255.0, 255.0), a)

    # Cork dome (centered at (0, 0.11), radius 0.076, lower half + neck)
    in_cork = (0.06 <= ry <= 0.11 and abs(rx) <= 0.076) or (
        ry >= 0.11 and math.hypot(rx, ry - 0.11) <= 0.076
    )
    if in_cork:
        col = (254.0, 240.0, 138.0)

    # Red collar band
    if 0.052 <= ry <= 0.082 and abs(rx) <= 0.078:
        col = (239.0, 68.0, 68.0)

    return col


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", crc)


def write_icon_png(path: Path, size: int) -> None:
    """Render and write an RGB PNG icon with 2x2 supersampling."""
    rows = bytearray()
    inv = 1.0 / size
    offsets = (0.25, 0.75)
    for y in range(size):
        rows.append(0)  # PNG filter type 0
        for x in range(size):
            r = g = b = 0.0
            for oy in offsets:
                ny = (y + oy) * inv
                for ox in offsets:
                    nx = (x + ox) * inv
                    sr, sg, sb = _sample(nx, ny)
                    r += sr
                    g += sg
                    b += sb
            rows.append(int(round(r * 0.25)))
            rows.append(int(round(g * 0.25)))
            rows.append(int(round(b * 0.25)))

    ihdr = struct.pack("!IIBBBBB", size, size, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes(rows), level=9)
    png = b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", idat) + _png_chunk(b"IEND", b"")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)


def main() -> None:
    out_dir = Path("site/icons")
    for sz in (180, 192, 512):
        out = out_dir / f"icon-{sz}.png"
        write_icon_png(out, sz)
        print(f"Generated {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
