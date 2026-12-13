"""MetalGurumon (485) is MetalGarurumon (191) in other colours: the same model, rig and clips, a recoloured palette.

The model is MetalGarurumon's imported base (content/models/imports/models.json, entry "twin"). Only the texture
differs: `finish` rewrites palette entries of MetalGarurumon's sized texture, so nothing of the game is stored here.
The blue turns black, the metal grey (rows 11 to 15) turns dark steel, the orange turns tan, the red of palette
row 6 turns yellow, and a hand-made 22x31 emblem (the drawing below, 15 colours) is painted on the belly.
Polygons and clip programs are untouched.
"""
import colorsys

from mmd import Tim4

STEEL_ROWS = (11, 12, 13, 14, 15)
DARK_ROWS = (14, 15)
EYE_ROW = 6
EMBLEM_ROW = 9
EMBLEM_AT = (80, 64)                    # x, y of the emblem in the 256x128 texture
EMBLEM_PAL = (0x0, 0xcbbd, 0xbbbe, 0xcbbd, 0xbb9d, 0xbb9c, 0xb77b, 0xb759, 0xb337, 0xab13, 0xa6ef, 0xa2cf, 0xa2cd, 0x9ead, 0x9aac, 0x9a6b)
EMBLEM = (
    '2222222444224442222222',
    '2222444446776444442222',
    '222784417dffd714487222',
    '22695138bcaacb85159622',
    '228517bdccddccdb715822',
    '27626cdcc9889ccdc62672',
    '2755bcc97311379ccb5572',
    '865bcc9313333139ccb568',
    '669dae5133113315ead966',
    '25dad933333333339cad52',
    '75ead71338cc83317dae57',
    '75ead7117daad7117dae67',
    '76ece7119eaae9117ece67',
    '65bfd7118feef8115dfb56',
    '6268733338998333378626',
    '79a7143331111333417a97',
    '7ce8244433333344428ec7',
    '7cc7444113333114447cc7',
    '7dc9548b844448a8459cd7',
    '7ecc98bec7447ceb89cce7',
    '6bcabbcacb55bcacbbacb6',
    '49eacdadadeedadadcae94',
    '28faaadecaaaacedaaaf82',
    '48fdcfdbeaaaaebdfcdf84',
    '67bffb78eeddee87bffb76',
    '867bf8559ffff9558fb768',
    'b766766569bb965667667b',
    'f96666698466489666669f',
    'df96667f956659f76669fd',
    'dfe9669f966669f9669efd',
    '9fefebddb9669bddbefef9',
)


def _rgb(colour):
    return (colour & 31) / 31, (colour >> 5 & 31) / 31, (colour >> 10 & 31) / 31


def _make(h, s, v):
    r, g, b = colorsys.hsv_to_rgb(h, s, v)
    return round(b * 31) << 10 | round(g * 31) << 5 | round(r * 31)


def _entry(row, colour):
    """The new colour of one palette entry."""
    h, s, v = colorsys.rgb_to_hsv(*_rgb(colour))
    stp = colour & 0x8000
    if row in STEEL_ROWS and s < 0.15 and v > 0.6:
        return stp | _make(0, 0, 0.14 + 0.6 * v)
    if row in DARK_ROWS and 0.6 <= h < 0.82 and s >= 0.2:
        return stp | _make(0.67, 0.3, 0.12 + 0.22 * v)
    if 0.6 <= h < 0.82 and s >= 0.2:
        return stp | _make(0, 0, 0.03 + 0.3 * v * v)
    if row == EYE_ROW and (h < 0.1 or h > 0.9) and s > 0.5:
        return stp | _make(0.14, 0.95, min(1, v + 0.35))
    if 0.1 <= h < 0.2 and s > 0.3:
        return stp | _make(0.075, min(1, 0.35 + s * 0.5), v * 0.88)
    return colour


def recolour(texture):
    """The twin's texture is MetalGarurumon's as it is: the size row (sizes.json, "finish") paints copies of palette
    rows whose blue tones must still be blue, and `finish` recolours the result."""
    return texture


def finish(texture):
    """MetalGarurumon's sized TIM bytes (legs painted into palette rows 11 to 15) -> MetalGurumon's."""
    tim = Tim4(texture)
    for r, row in enumerate(tim.pal):
        for i, colour in enumerate(row):
            if colour:
                row[i] = _entry(r, colour)
    tim.pal[EMBLEM_ROW] = list(EMBLEM_PAL)
    x0, y0 = EMBLEM_AT
    for dy, line in enumerate(EMBLEM):
        for dx, c in enumerate(line):
            tim.idx[(y0 + dy) * 256 + x0 + dx] = int(c, 16)
    return tim.to_bytes()
