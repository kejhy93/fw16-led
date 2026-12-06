"""Canvas helpers and the row layout shared by the dash screens."""
import math

from ...font import FONT, GLYPH_H, GLYPH_W
from ...panels import H, W_PANEL

PANEL_W = W_PANEL            # columns per module (9)
BODY = GLYPH_H + 1           # first row below the header and one blank row
COLUMN_BOTTOM = H - GLYPH_H - 2   # last row of a labelled column (label sits below it)
LABEL_Y = H - GLYPH_H        # top row of a column's letter label


def blank(w, h):
    return [[0.0] * h for _ in range(w)]


def put(c, x, y, v):
    """Max-blend one pixel, silently clipping (also handles a single panel)."""
    if 0 <= x < len(c) and 0 <= y < len(c[0]) and v > c[x][y]:
        c[x][y] = v


def text(c, s, x, y, v=1.0, scale=1):
    for ch in s:
        for gy, row in enumerate(FONT.get(ch, FONT[" "])):
            for gx, bit in enumerate(row):
                if bit == "1":
                    for sx in range(scale):
                        for sy in range(scale):
                            put(c, x + gx * scale + sx, y + gy * scale + sy, v)
        x += GLYPH_W * scale + 1


def col(panel, x):
    """Canvas column of column `x` on module `panel`."""
    return panel * PANEL_W + x


def header(c, panel, s):
    """Up to two 3x5 glyphs centred on the header rows of a panel."""
    text(c, s, col(panel, (PANEL_W - ((GLYPH_W + 1) * len(s) - 1)) // 2), 0)


def stacked(c, s, x):
    """Up to three glyphs at scale 2, stacked top to bottom from column `x`."""
    step = (len(c[0]) - 2 * GLYPH_H) // 2
    for i, ch in enumerate(s[:3]):
        text(c, ch, x, i * step, scale=2)


def big_digits(c, s, x):
    """Two characters at scale 3, one above the other, filling a panel from column `x`."""
    text(c, s[0], x, 0, scale=3)
    text(c, s[1], x, len(c[0]) // 2, scale=3)


def two_digits(value):
    """0..99 right-aligned in two characters, or "--" when unknown."""
    return "--" if value is None else str(max(0, min(99, int(round(value))))).rjust(2)


def clamp01(v):
    return 0.0 if v < 0 else 1.0 if v > 1 else v


def approach(cur, target, dt, rate):
    return cur + (target - cur) * (1 - math.exp(-rate * dt))


def seconds_bar(c, now, y):
    filled = (now.second + now.microsecond / 1e6) / 60 * len(c)
    for x in range(len(c)):
        put(c, x, y, 0.75 * clamp01(filled - x))


def vbar(c, x, bottom, height, level, v):
    """Vertical bar filling `level` (0..1) of `height` rows upward from `bottom`."""
    fill = level * height
    for i in range(height):
        put(c, x, bottom - i, v * clamp01(fill - i))


def labelled_column(c, x0, letter, present):
    """Letter under a column that spans BODY..COLUMN_BOTTOM."""
    text(c, letter, x0, LABEL_Y, 1.0 if present else 0.3)
