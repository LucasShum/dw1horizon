"""WereGurumon (484) is WereGarurumon (62) in other colours: the same model, rig and clips, a recoloured palette.

The model is WereGarurumon's record original (content/models/imports/models.json, entry "twin"). Only the texture
differs: `recolour` rewrites palette entries of WereGarurumon's own texture, so nothing of the game is stored here.
The pants are camouflage (a seeded pattern painted over the jeans pixels). The body turns black, the stripes and claw tips silver, the pants green and the sleeves (row 4) tan; the eye rows keep
their whites and turn orange and red to yellow; the teeth (row 3) and the skull on the pants stay as they are.
Pixels, polygons and clip programs are untouched.
"""
import colorsys

from mmd import Tim4

from tools.models.nativecopy import hsv, pack

SLEEVE_ROW = 4
EYE_ROWS = (2, 9)
TEETH_ROWS = (3, 6, 7)      # the whites of these rows stay (teeth, skull)


def _make(h, s, v):
    return pack(0, *colorsys.hsv_to_rgb(h, s, v))


def _black(v, low):
    return _make(0, 0, 0.03 + 0.30 * max(0, (v - low) / (1 - low)))


def _entry(row, colour):
    """The new colour of one palette entry."""
    h, s, v = hsv(colour)
    stp = colour & 0x8000
    if row == SLEEVE_ROW:                # dark olive or neutral entries turn tan, the brown pads stay
        if (0.1 < h < 0.25 and s < 0.16 and v <= 0.7) or (s < 0.05 and 0.1 < v < 0.7):
            return stp | _make(0.09, 0.45, min(0.85, 0.2 + v * 1.3))
        return colour
    if row in EYE_ROWS:                  # only orange and red turn yellow, the whites stay
        if (h < 0.1 or h > 0.95) and s > 0.5 and v > 0.25:
            return stp | _make(0.14, 0.95, min(1, v + 0.35))
        if 0.66 <= h < 0.8 and s >= 0.55 and v < 0.55:
            return stp | _make(0, 0, min(1, 0.45 + v * 0.9))
        if 0.6 <= h < 0.8:
            return stp | _black(v, 0.45)
        return colour
    if 0.5 < h < 0.66 and s > 0.25:      # pants green
        return stp | _make(0.38, 0.8, 0.04 + 0.5 * v)
    if 0.66 <= h < 0.8:
        if s >= 0.55 and v < 0.55:       # stripes and tips turn silver
            return stp | _make(0, 0, min(1, 0.45 + v * 0.9))
        if v >= 0.5:                     # the body turns black
            return stp | _black(v, 0.45)
        return stp | _make(0, 0, 0.02 + 0.3 * v)
    if 0.1 < h < 0.25 and s < 0.16 and v > 0.3 and row not in TEETH_ROWS:
        return stp | _black(v, 0.3)
    return colour


def recolour(texture):
    """WereGarurumon's TIM bytes -> WereGurumon's."""
    tim = Tim4(texture)
    for r, row in enumerate(tim.pal):
        for i, colour in enumerate(row):
            if colour:
                row[i] = _entry(r, colour)
    return tim.to_bytes()


# Camouflage pants: the jeans pixels of the leg faces (bones 10, 11, 12, 15 and 16, whose objects are 9, 10, 11, 14, 15)
# on palette row 7 are repainted with a seeded blotch pattern in four greens and a tan.
LEG_OBJECTS = (9, 10, 11, 14, 15)
JEANS_ROW = 7
JEANS = (0, 1, 2, 4, 6)                  # palette entries of the jeans
CAMO = {0: (0.25, 0.6, 0.20), 1: (0.27, 0.5, 0.38), 2: (0.12, 0.38, 0.62), 4: (0.07, 0.6, 0.25), 6: (0.27, 0.5, 0.38)}
SEED = 7
DARK = {0: 0.08, 1: 0.16}                # palette row 6 entries 0 and 1 (shading of the fingers and feet): near black


def _blur(a, sigma):
    import numpy as np
    k = int(sigma * 3)
    xs = np.arange(-k, k + 1)
    w = np.exp(-xs ** 2 / (2 * sigma * sigma))
    w /= w.sum()
    a = np.pad(a, k, mode='wrap')
    a = np.apply_along_axis(lambda r: np.convolve(r, w, 'valid'), 1, a)
    return np.apply_along_axis(lambda r: np.convolve(r, w, 'valid'), 0, a)


def _pattern(tim):
    """Which jeans entry each pixel of the 256x128 texture gets."""
    import numpy as np
    rng = np.random.RandomState(SEED)
    f = _blur(rng.rand(128, 256), 2.2) + 0.5 * _blur(rng.rand(128, 256), 1.2)
    f = (f - f.min()) / (f.max() - f.min())
    q = np.quantile(f, [0.2, 0.4, 0.8])
    return np.where(f < q[0], 0, np.where(f < q[1], 2, np.where(f < q[2], 1, 4)))


def camouflage(model, tim):
    """Repaint the jeans pixels under the leg faces of `model` (MMD bytes) in `tim` (a Tim4)."""
    import struct
    from mmd import TMD
    tmd = TMD.parse(model, struct.unpack_from('<I', model, 0)[0])
    pick = _pattern(tim)
    for pal, colour in CAMO.items():
        tim.pal[JEANS_ROW][pal] = tim.pal[JEANS_ROW][pal] & 0x8000 | _make(*colour)
    for i, value in DARK.items():
        tim.pal[6][i] = tim.pal[6][i] & 0x8000 | _make(0, 0, value)
    for oi in LEG_OBJECTS:
        for prim in tmd.objects[oi].prims:
            d = prim.decode()
            if not d['uv'] or (d['cba'] >> 6) - tim.cy != JEANS_ROW:
                continue
            for corners in [(0, 1, 2)] + ([(1, 3, 2)] if len(d['verts']) == 4 else []):
                us = [d['uv'][k][0] for k in corners]
                vs = [d['uv'][k][1] for k in corners]
                for y in range(min(vs), max(vs) + 1):
                    for x in range(min(us), max(us) + 1):
                        if tim.idx[y * 256 + x] in JEANS:
                            tim.idx[y * 256 + x] = int(pick[y, x])


def make(model, texture):
    """WereGarurumon's (MMD, TIM) -> WereGurumon's: the palette recolour, then the camouflage pants."""
    tim = Tim4(recolour(texture))
    camouflage(model, tim)
    return model, tim.to_bytes()
