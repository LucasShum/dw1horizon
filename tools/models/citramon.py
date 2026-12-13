"""Citramon (487) is BomberNanimon (232) in orange with a leaf: the same model, rig and clips, a recoloured texture and
a small leaf of extra faces on the stem.

The model is BomberNanimon's imported base (content/models/imports/models.json, entry "twin"). Nothing of the game is
stored here: `make` recolours the palette (the low-saturation entries turn orange along a ramp per row, the stem brown,
the warning lettering is painted over, the flames, gloves and boots keep their colours), fills the spare palette row 13
with greens and appends the leaf, 56 triangles on the stem's bone, to the model. The leaf is hand-made geometry in
that bone's own coordinates.
"""
import colorsys
import struct

from mmd import TMD, Prim, Tim4

STEM_ROW = 11
LEAF_ROW = 13
LEAF_OBJECT = 13                # the stem's object (the bone under the head)
LETTERS = (7, 10, 13, 14, 15)   # row 8 indices of the lettering, painted with index 4
LEAF_VERTS = (
    (-4, 2, -1), (-12, -5, -2), (-4, -6, -1), (-2, -7, -1), (-16, -13, -3), (-5, -14, -1), (-2, -15, -2),
    (-19, -21, -4), (-7, -23, -2), (-3, -23, -2), (-21, -29, -4), (-9, -31, -3), (-6, -32, -3), (-22, -38, -5),
    (-13, -39, -3), (-10, -40, -4), (-24, -47, -6), (-17, -48, -5), (-15, -48, -5), (-25, -55, -6),
    (-22, -56, -6), (-21, -56, -6), (-27, -64, -7),
)
LEAF_TRIS = (
    (0, 1, 2), (0, 2, 1), (0, 2, 3), (0, 3, 2), (1, 4, 2), (1, 2, 4), (2, 4, 5), (2, 5, 4), (2, 5, 3), (2, 3, 5),
    (3, 5, 6), (3, 6, 5), (4, 7, 5), (4, 5, 7), (5, 7, 8), (5, 8, 7), (5, 8, 6), (5, 6, 8), (6, 8, 9), (6, 9, 8),
    (7, 10, 8), (7, 8, 10), (8, 10, 11), (8, 11, 10), (8, 11, 9), (8, 9, 11), (9, 11, 12), (9, 12, 11),
    (10, 13, 11), (10, 11, 13), (11, 13, 14), (11, 14, 13), (11, 14, 12), (11, 12, 14), (12, 14, 15),
    (12, 15, 14), (13, 16, 14), (13, 14, 16), (14, 16, 17), (14, 17, 16), (14, 17, 15), (14, 15, 17),
    (15, 17, 18), (15, 18, 17), (16, 19, 17), (16, 17, 19), (17, 19, 20), (17, 20, 19), (17, 20, 18),
    (17, 18, 20), (18, 20, 21), (18, 21, 20), (19, 22, 20), (19, 20, 22), (20, 22, 21), (20, 21, 22),
)


def _rgb(c):
    return (c & 31) / 31, (c >> 5 & 31) / 31, (c >> 10 & 31) / 31


def _mk(h, s, v):
    r, g, b = colorsys.hsv_to_rgb(h, s, v)
    return (round(b * 31) << 10) | (round(g * 31) << 5) | round(r * 31)


def orange(row):
    """One palette row's entries with every low-saturation colour turned orange along a ramp of its own brightness."""
    vm = max([colorsys.rgb_to_hsv(*_rgb(x))[2] for x in row if x and colorsys.rgb_to_hsv(*_rgb(x))[1] < 0.3] or [1])
    out = list(row)
    for i, c in enumerate(row):
        if c == 0:
            continue
        h, s, v = colorsys.rgb_to_hsv(*_rgb(c))
        if s < 0.3:
            out[i] = (c & 0x8000) | _mk(0.065, 1.0 - 0.25 * (v / vm) ** 3, 0.42 + 0.58 * (v / vm) ** 0.6)
    return out


def _palette(tim):
    pal = tim.pal
    for ri, row in enumerate(pal):
        if ri == STEM_ROW:
            for i, c in enumerate(row):
                if c:
                    row[i] = (c & 0x8000) | _mk(0.07, 0.8, 0.36)
            continue
        pal[ri] = orange(row)
    for i in LETTERS:
        pal[8][i] = pal[8][4]
    pal[LEAF_ROW] = [0] + [_mk(0.30, 0.85, 0.25 + 0.55 * i / 15) for i in range(1, 16)]


def _leaf(tmd, tim):
    """The leaf's faces: triangles that copy the stem's first quad, in palette row 13, on the stem's object."""
    ob = tmd.objects[LEAF_OBJECT]
    model = None
    for prim in ob.prims:
        d = prim.decode()
        if d['mode'] == 60 and (d['cba'] >> 6) - tim.cy == STEM_ROW:
            model = d
            break
    if model is None:
        raise ValueError('the stem has no quad to copy')
    at = ob.vert_start + ob.nvert
    tmd.verts[at:at] = [(x, y, z, 0) for x, y, z in LEAF_VERTS]
    for other in tmd.objects:
        if other is not ob and other.vert_start >= at:
            other.vert_start += len(LEAF_VERTS)
    first = ob.nvert
    ob.nvert += len(LEAF_VERTS)
    for tri in LEAF_TRIS:
        d = dict(model, mode=52, olen=None, uv=model['uv'][:3], norms=model['norms'][:3], uvpad=[0],
                 colors=model['colors'][:3])
        d['cba'] = (model['cba'] & ~(0x3f << 6)) | ((tim.cy + LEAF_ROW) << 6)
        d['verts'] = [first + i for i in tri]
        ob.prims.append(Prim.encode(d))


def make(model, texture):
    """BomberNanimon's (MMD, TIM) -> Citramon's."""
    tim = Tim4(texture)
    off_tmd, off_anim = struct.unpack_from('<II', model, 0)
    tmd = TMD.parse(model, off_tmd)
    _palette(tim)
    _leaf(tmd, tim)
    body = tmd.build()
    return struct.pack('<II', 8, 8 + len(body)) + body + model[off_anim:], tim.to_bytes()
