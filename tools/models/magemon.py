"""Magemon (488) is Wizardmon (241) in red and flame colours: the same model, rig and clips.

The model is Wizardmon's imported base (content/models/imports/models.json, entry "twin"). `make` recolours the palette
(the purples and olive yellows turn red orange, the stripes yellow, the staff shaft brown, the staff head and the inner
cape dark red), draws flame patterns over the hat's skull and band texels, and removes the staff's barbs (the twelve
faces of palette row 9 on the staff's object). Nothing of the game is stored here.
"""
import colorsys
import random
import struct

from mmd import TMD, Tim4

BARB_OBJECT = 9
BARB_ROW = 9


def _rgb(c):
    return (c & 31) / 31, (c >> 5 & 31) / 31, (c >> 10 & 31) / 31


def _mk(h, s, v):
    r, g, b = colorsys.hsv_to_rgb(h % 1, min(1, s), min(1, v))
    return (round(b * 31) << 10) | (round(g * 31) << 5) | round(r * 31)


def _recolour(tim):
    orig = [list(r) for r in tim.pal]
    pal = tim.pal
    for row in pal:
        for i, c in enumerate(row):
            if c == 0:
                continue
            h, s, v = colorsys.rgb_to_hsv(*_rgb(c))
            f = c & 0x8000
            if s > 0.3 and (h < 0.07 or h > 0.95):       # the red and orange stripes: yellow flames
                row[i] = f | _mk(0.125, 0.95, min(1, 0.55 + v * 0.55))
                continue
            if s > 0.18 and 0.55 < h < 0.9:             # purple: red orange
                row[i] = f | _mk(0.04, 0.95, min(1, v * 1.3 + 0.1))
            elif s > 0.25 and 0.08 < h < 0.22:          # yellow and olive: red orange
                row[i] = f | _mk(0.045, 0.95, min(1, v))
            elif s <= 0.18 and v < 0.45:                # near black and navy: dark brown
                row[i] = f | _mk(0.04, 0.6, v * 0.9)
    for i, c in enumerate(orig[12]):                    # the staff's shaft
        if c:
            h, s, v = colorsys.rgb_to_hsv(*_rgb(c))
            if s > 0.25:
                pal[12][i] = (c & 0x8000) | _mk(0.07, 0.65, 0.2 + 0.5 * v)
    rnd = random.Random(3)
    for x in range(20, 32):                             # the hat's skull block: flames
        height = [10, 17, 22, 14, 19, 9][(x - 20) % 6] + rnd.randint(-1, 1)
        for y in range(100, 123):
            d = 123 - y
            tim.idx[y * 256 + x] = 0 if d <= height - 6 else 3 if d <= height else 9
    pal[3] = list(orig[3])                              # hands, feet and hair keep their colours
    for r, dark in ((11, True), (14, False)):           # the inner cape
        for i, c in enumerate(orig[r]):
            if c:
                v = colorsys.rgb_to_hsv(*_rgb(c))[2]
                pal[r][i] = (c & 0x8000) | (_mk(0.0, 0.9, 0.22 + 0.3 * v) if dark else _mk(0.06, 0.95, 0.55 + 0.25 * v))
    for x0, x1, y0, y1, top, heights in ((128, 144, 12, 23, 22, [9, 6, 8, 5, 9, 7, 5, 8]),
                                         (112, 124, 64, 92, 87, [9, 6, 8, 5, 9, 7, 5, 8])):
        for x in range(x0, x1):                         # the hat's band: flames
            height = heights[(x - x0) % 8]
            for y in range(y0, y1):
                d = top - y
                tim.idx[y * 256 + x] = 0 if d <= height - 4 else 3 if d <= height - 1 else 12
    for r in (8, 10):                                   # the staff head: flat dark red
        for k in (5, 9, 13, 14):
            pal[r][k] = pal[r][3]
        for k in range(1, 16):
            v = max(0.45, colorsys.rgb_to_hsv(*_rgb(orig[r][k]))[2]) if orig[r][k] else 0.6
            pal[r][k] = (0x8000 & pal[r][k]) | _mk(0.0, 0.92, 0.18 + 0.3 * min(v, 0.85))


def make(model, texture):
    """Wizardmon's (MMD, TIM) -> Magemon's."""
    tim = Tim4(texture)
    off_tmd, off_anim = struct.unpack_from('<II', model, 0)
    tmd = TMD.parse(model, off_tmd)
    ob = tmd.objects[BARB_OBJECT]
    ob.prims = [p for p in ob.prims if not (p.mode & 4 and (p.decode()['cba'] >> 6) - tim.cy == BARB_ROW)]
    _recolour(tim)
    body = tmd.build()
    return struct.pack('<II', 8, 8 + len(body)) + body + model[off_anim:], tim.to_bytes()
