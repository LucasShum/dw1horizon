"""Kogamon (489) is Ninjamon (58) in dark purple and green: the same model, rig and clips, a recoloured texture.

The model is Ninjamon's own, read from the player's disc at build (content/models/imports/models.json, entry "builder").
`recolour` turns the red of palette rows 3, 5 and 7 dark purple and every blue of rows 0 to 7 (the sword's sheath) dark
green. Polygons and pixels are untouched.
"""
import colorsys

from tools.models import nativecopy

DONOR = 58
MODEL = 'IGAM'


def _rgb(c):
    return (c & 31) / 31, (c >> 5 & 31) / 31, (c >> 10 & 31) / 31


def _mk(h, s, v):
    r, g, b = colorsys.hsv_to_rgb(h % 1, min(1, s), min(1, v))
    return (round(b * 31) << 10) | (round(g * 31) << 5) | round(r * 31)


def recolour(tim):
    """Ninjamon's TIM (mmd.Tim4), changed in place."""
    for r in (3, 5, 7):
        for i, c in enumerate(tim.pal[r]):
            if c:
                h, s, v = colorsys.rgb_to_hsv(*_rgb(c))
                if s > 0.5 and (h < 0.03 or h > 0.97):
                    tim.pal[r][i] = (c & 0x8000) | _mk(0.77, 0.75, 0.12 + 0.55 * v)
    for r in range(8):
        for i, c in enumerate(tim.pal[r]):
            if c:
                h, s, v = colorsys.rgb_to_hsv(*_rgb(c))
                if 0.5 < h < 0.68 and s > 0.5:
                    tim.pal[r][i] = (c & 0x8000) | _mk(0.37, 0.9, 0.05 + 0.45 * v)


def build(extracted):
    """(MMD, TIM) from the player's DW1 extraction."""
    return nativecopy.build(extracted, __name__)
