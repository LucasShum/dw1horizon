"""ZwartOmnimon (486) is Omnimon (461) in black: the same model, rig and clips, a recoloured texture.

The model is Omnimon's imported base (content/models/imports/models.json, entry "twin"). Nothing of the game is stored
here: `make` rewrites palette rows of Omnimon's own texture and repoints the palette row of chosen faces.

Palette rows 13, 14 and 15 are spare. They take copies of rows 3, 4 and 8 (row 13 also the entries 2 to 5 and 14 of
row 10), the cape and wolf-head faces are repointed to them or to rows 9 and 11, and then every row is recoloured:
the greys and blues turn near black, the gold of row 4 (the arms) turns yellow or black, the wolf head (bone 11) has its own
row 11 colours. Polygons, pixels and clip programs are untouched.
"""
import colorsys
import random
import struct

from mmd import TMD, Prim, Tim4

# bone -> TMD object of Omnimon's skeleton
CAPE = (23, 24)         # the cape's two bones: the upper part (23) is dotted with holes, the hem (24) is torn
OBJECT = {23: 22, 24: 23, 3: 2, 4: 3, 5: 4, 6: 5, 7: 6, 8: 7, 9: 8, 10: 9, 11: 10, 12: 11, 13: 12}


def _rgb(c):
    return (c & 31) / 31, (c >> 5 & 31) / 31, (c >> 10 & 31) / 31


def _mk(h, s, v):
    r, g, b = colorsys.hsv_to_rgb(h, s, v)
    return round(b * 31) << 10 | round(g * 31) << 5 | round(r * 31)


def _black(v, base, k):
    return _mk(0, 0, base + k * v * v)


def _repoint(model, cy, bones, rule):
    """Faces of `bones` whose palette row `rule(bone, row)` names another row take that row."""
    for b in bones:
        ob = model.objects[OBJECT[b]]
        for n, prim in enumerate(ob.prims):
            d = prim.decode()
            if not d['uv']:
                continue
            row = (d['cba'] >> 6) - cy
            to = rule(b, row)
            if to is not None:
                d['cba'] = (d['cba'] & ~(0x3f << 6)) | ((cy + to) << 6)
                ob.prims[n] = Prim.encode(d)


def _faces(model, cy):
    _repoint(model, cy, range(3, 14), lambda b, row: {3: 13, 10: 13, 8: 15}[row] if row in (3, 10, 8) and b >= 5
             else 14 if row == 4 and b in (3, 4) else None)
    _repoint(model, cy, (12,), lambda b, row: 9 if row == 15 else None)
    _repoint(model, cy, (11,), lambda b, row: 11 if row == 9 else None)


def _palette(tim):
    pal = tim.pal
    pal[13] = list(pal[3])
    for k in (2, 3, 4, 5):
        pal[13][k] = pal[10][k]
    pal[13][14] = pal[10][14]
    pal[15] = list(pal[8])
    pal[14] = list(pal[4])
    o9, o11 = list(pal[9]), list(pal[11])
    for ri, row in enumerate(pal):
        for i, c in enumerate(row):
            if c == 0 or ri in (12, 14):
                continue
            h0, s0, v0 = colorsys.rgb_to_hsv(*_rgb(c))
            f0 = c & 0x8000
            if ri == 9 and v0 >= 0.03:
                row[i] = f0 | _black(v0, 0.015, 0.1)
                continue
            if ri == 11:
                continue
            if ri == 7 and v0 >= 0.08:
                row[i] = f0 | _black(v0, 0.015, 0.1)
                continue
            if ri in (15, 9) and 0.08 < h0 < 0.2 and s0 > 0.3:
                row[i] = f0 | _black(v0, 0.015, 0.1)
                continue
            if ri in (9, 12, 13, 14, 15):
                continue
            if s0 < 0.2 and v0 >= 0.1:
                row[i] = f0 | _black(v0, 0.03, 0.3)
            elif 0.5 < h0 < 0.7 and s0 < 0.55 and v0 >= 0.1:
                row[i] = f0 | _mk(0.62, min(0.3, s0), 0.03 + 0.3 * v0 * v0)
    for i in range(16):
        a, b = o9[i], o11[i]
        if b:
            v = colorsys.rgb_to_hsv(*_rgb(b))[2]
            pal[11][i] = (b & 0x8000) | _black(v, 0.02, 0.35)
        if a:
            v9 = colorsys.rgb_to_hsv(*_rgb(a))[2]
            pal[9][i] = (a & 0x8000) | _black(v9, 0.03, 0.3)
    for i, c in enumerate(pal[4]):
        if c == 0:
            continue
        h0, s0, v0 = colorsys.rgb_to_hsv(*_rgb(c))
        if 0.03 < h0 < 0.09 and s0 > 0.4:
            pal[14][i] = (c & 0x8000) | _mk(0.145, 0.85, min(1, v0 + 0.1))
        elif 0.03 < h0 < 0.22 and s0 > 0.15:
            pal[14][i] = (c & 0x8000) | _black(v0, 0.015, 0.1)
        else:
            pal[14][i] = c


def _tatter(tmd, tim, depth=0.45, holes=0.03):
    """The cape's texels torn to colour 0 (transparent), from a fixed seed: the faces' texture boxes of the cape bones,
    each box once; the upper bone loses 7 % of its texels, the hem the lowest bands (down to `depth` of the box) and
    `holes` of the rest."""
    rng = random.Random(7)
    seen = set()
    for b in CAPE:
        for prim in tmd.objects[OBJECT[b]].prims:
            d = prim.decode()
            if not d['uv']:
                continue
            for corners in [(0, 1, 2)] + ([(1, 3, 2)] if len(d['verts']) == 4 else []):
                us = [d['uv'][k][0] for k in corners]
                vs = [d['uv'][k][1] for k in corners]
                u0, u1, v0, v1 = min(us), max(us), min(vs), max(vs)
                if (u0, u1, v0, v1) in seen:
                    continue
                seen.add((u0, u1, v0, v1))
                for v in range(v0, v1 + 1):
                    for u in range(u0, u1 + 1):
                        if b == CAPE[0]:
                            if rng.random() < 0.07:
                                tim.idx[v * 256 + u] = 0
                            continue
                        t = (v - v0) / max(1, v1 - v0)
                        lim = 1 - depth * (0.3 + 0.7 * rng.random())
                        if t > lim or rng.random() < holes:
                            tim.idx[v * 256 + u] = 0


def make(model, texture):
    """Omnimon's (MMD, TIM) -> ZwartOmnimon's."""
    tim = Tim4(texture)
    off_tmd, off_anim = struct.unpack_from('<II', model, 0)
    tmd = TMD.parse(model, off_tmd)
    _faces(tmd, tim.cy)
    _palette(tim)
    _tatter(tmd, tim)
    body = tmd.build()
    return struct.pack('<II', 8, 8 + len(body)) + body + model[off_anim:], tim.to_bytes()


def _entry_icon(c):
    """One colour of the hand-drawn icon: the greys and blues of the body rules, for content/icons/486.txt."""
    h, s, v = colorsys.rgb_to_hsv(*_rgb(c))
    f = c & 0x8000
    if s < 0.2 and v >= 0.1:
        return f | _black(v, 0.03, 0.3)
    if 0.5 < h < 0.7 and s < 0.55 and v >= 0.1:
        return f | _mk(0.62, min(0.3, s), 0.03 + 0.3 * v * v)
    return c
