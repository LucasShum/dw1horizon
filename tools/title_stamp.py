#!/usr/bin/env python3
"""Our own pictures for the Press Start screen (TITLE256) and the title menu (TITLE2, also the VS mode's background):
nothing of the disc's pictures is kept. Everything is drawn from content/title/*.png, ours: each background carries
the HORIZON logo where the disc's picture had its logo.

  title_stamp.py OUTDIR [--extracted DIR]    OUTDIR/ETCNA/TITLE256.TIM, TITLE2.TIM and the two wide-mode side strips
                                             TITLEW1.TIM, TITLEW2.TIM
  title_stamp.py --tim FILE                  replace the picture of one TITLE256 in place (its Spanish copy:
                                             tools/localize/build.py)

TITLE256 (the Press Start screen; main.c renderPressStartToContinue draws texture rows 0-239 at the screen's top left,
and the blinking Press Start Button line from rows 240+ over it) gets content/title/start-background.png in rows 0-239.
The palette entries the rows 240-255 use (the line, a language list, its clear colour) are kept as the disc has them,
whatever the release's order (the Japanese palette is the USA colours in another order); the picture takes the other
palette entries, Floyd-Steinberg dithered, and no pixel of it lands on a clear colour. TITLE2 (the title menu,
renderMainMenuBackground) takes content/title/menu-background.png, its whole palette: nothing of the disc's picture
is kept. Both keep the TIM's header, CLUT place and size, so every release's file takes them.

The wide picture of Horizon Play (docs/player.md) shows 112 more pixels at most beyond each side of the 320 px
picture: content/title/{start,menu}-sides.png (224x240, the left strip then the right strip) become the 8-bit TIMs
ETCNA/TITLEW1.TIM and ETCNA/TITLEW2.TIM, two new files with their own 256 colours. Their image goes to VRAM (64,0)
and their CLUT to (0,255): the place of the console's frame buffers, free when the wide core moves them below line 512
(main.c modTitleSidesLoad/Render). On a console and in every other emulator the files are never read.

The European TITLE256 (the same file on the five European discs) sets its Press Start Button in narrower letters, 115
columns, and its language list (English French Spanish Italian German) follows at column 115. Our executable draws the
USA line, u 0..120 of row 241 (main.c PRESS_START_QUAD), which showed that list's E after "Button": press_start_fit
moves the European line to the middle of those 121 columns and clears the rest of them.
"""
import argparse, hashlib, os, struct, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)        # tools.image and tools.mediancut: plain Python, the player's derive has no Pillow

# the Press Start Button line our executable shows (main.c PRESS_START_QUAD: u, v, w, h), and per release (by the SHA-1
# of TITLE256 as its disc has it) the width of that release's own line, which starts at u 0 of the same rows
PRESS_START = (0, 241, 121, 10)
RELEASE_PRESS_START = {'c0d12ef9a5a689798b0b2965d95e574c525ab904': 115}      # European TITLE256
CLEAR = 255     # TITLE256's transparent index, around the line
# The colours (15-bit CLUT values) at the USA and European TITLE256 indices our recipes draw its Press Start line with:
# white letters, grey shade, the two edge tones and the clear colour. The Japanese TITLE256 has the same 256 colours
# in another order (white is 71 there, clear is 8), so the recipes look the index up in the disc's own palette.
USA_COLOURS = {0: 0x7FFF, 91: 0x56B5, 181: 0x2529, 192: 0x2108, 255: 0x8000}


def disc_index(data, index):
    """the index in data's own CLUT (an 8-bit TIM) of the colour USA's TITLE256 has at index"""
    cw = struct.unpack_from('<H', data, 16)[0]
    hits = [i for i, v in enumerate(struct.unpack_from(f'<{cw}H', data, 20)) if v == USA_COLOURS[index]]
    if len(hits) != 1:
        sys.exit(f'TITLE256: the colour {USA_COLOURS[index]:#06x} of USA index {index} is at {hits} in this disc')
    return hits[0]


TITLE_ART = os.path.join(ROOT, 'content', 'title')
MENU_BACKGROUND = os.path.join(TITLE_ART, 'menu-background.png')
START_BACKGROUND = os.path.join(TITLE_ART, 'start-background.png')
# the side strips' file -> (their art, the picture they continue, dithered like it: START's is, the menu's is not)
SIDES = {'ETCNA/TITLEW1.TIM': (os.path.join(TITLE_ART, 'start-sides.png'), 'ETCNA/TITLE256.TIM', True),
         'ETCNA/TITLEW2.TIM': (os.path.join(TITLE_ART, 'menu-sides.png'), 'ETCNA/TITLE2.TIM', False)}
# the logo's box (left, top, right, bottom) on each picture: a share of the palette is chosen from it alone, as a
# palette chosen over the whole picture gives the small logo few colours of its own
LOGO_BOX = {MENU_BACKGROUND: (172, 160, 296, 218), START_BACKGROUND: (55, 32, 265, 130)}
LOGO_COLOURS = 80
SIDE_W, SIDE_H = 112, 240       # each side strip; the file holds the left one, then the right one
SIDES_XY, SIDES_CLUT = (64, 0), (0, 255)     # VRAM places (halfwords) of the strips' image and CLUT: main.c MOD_TITLE_SIDES_*


def rgb15(rgb):
    r, g, b = rgb
    return (r >> 3) | (g >> 3) << 5 | (b >> 3) << 10


def rgb24(v):
    """a 15-bit CLUT value as the 8-bit colour the GPU shows"""
    return (((v & 31) << 3) | ((v & 31) >> 2), ((v >> 5 & 31) << 3) | ((v >> 5 & 31) >> 2),
            ((v >> 10 & 31) << 3) | ((v >> 10 & 31) >> 2))


def _tim8(data, path):
    """-> (CLUT offset, picture offset, picture width, height) of an 8-bit 256-colour TIM with a CLUT, 320 px wide"""
    magic, flag = struct.unpack_from('<II', data, 0)
    if magic != 0x10 or flag & 3 != 1 or not flag & 8:
        sys.exit(f'{path}: not an 8-bit TIM with a CLUT')
    clen, _, _, cw, ch = struct.unpack_from('<IHHHH', data, 8)
    p = 8 + clen
    _, _, _, w2, h = struct.unpack_from('<IHHHH', data, p)
    if (cw, ch, w2 * 2) != (256, 1, 320) or h < 240:
        sys.exit(f'{path}: expected a 256-colour palette and a 320 px picture of 240 rows or more, found {cw}x{ch} and {w2 * 2}x{h}')
    return 20, p + 12, w2 * 2, h


def _art(path, size):
    """the RGB pixels of one of our pictures, [(r, g, b)] row by row (tools/image.py: no Pillow on the player's path)"""
    from tools import image
    im = image.open_image(path).convert('RGB')
    if im.size != size:
        sys.exit(f'{path}: expected {size[0]}x{size[1]}, found {im.size}')
    d = im.data
    return [tuple(d[i:i + 3]) for i in range(0, len(d), 3)]


def _nearest(colours):
    """-> nearest(c): the index of the colour of colours ([(r, g, b)]) nearest to c, by squared distance summed in r, g,
    b order, the lowest index among equals: what NumPy's ((pal - c) ** 2).sum(1).argmin() gives, also for the dither's
    fractional colours. Only the entries whose red alone is no farther than the best so far are measured."""
    pal = [tuple(float(v) for v in c) for c in colours]
    order = sorted(range(len(pal)), key=lambda i: (pal[i][0], i))
    reds = [pal[i][0] for i in order]
    from bisect import bisect_left

    def nearest(c):
        c0, c1, c2 = c
        best, bi = float('inf'), -1
        start = bisect_left(reds, c0)
        for step, run in ((1, range(start, len(order))), (-1, range(start - 1, -1, -1))):
            for k in run:
                i = order[k]
                p = pal[i]
                d = p[0] - c0
                d = d * d
                if d > best:
                    break
                e = p[1] - c1
                d += e * e
                e = p[2] - c2
                d += e * e
                if d < best or d == best and i < bi:
                    best, bi = d, i
        return bi
    return nearest


def to_palette(pixels, w, colours, dither):
    """pixels ([(r, g, b)] row by row, w wide) -> bytes of indices into colours ([(r, g, b)]: the nearest of them by
    exact distance, as Pillow's own matching to a given palette is coarse in the darks), Floyd-Steinberg error diffusion
    when dither. Plain Python, the same float64 arithmetic in the same order as the NumPy version it replaces."""
    nearest = _nearest(colours)
    if not dither:
        seen = {}
        return bytes(seen[p] if p in seen else seen.setdefault(p, nearest(p)) for p in pixels)
    pal = [tuple(float(v) for v in c) for c in colours]
    h = len(pixels) // w
    out = bytearray(w * h)
    nxt = [0.0] * (3 * (w + 2))
    for y in range(h):
        cur, nxt = nxt, [0.0] * (3 * (w + 2))
        row = pixels[y * w:(y + 1) * w]
        for x in range(w):
            r, g, b = row[x]
            k = 3 * (x + 1)
            c = (r + cur[k], g + cur[k + 1], b + cur[k + 2])
            i = nearest(c)
            out[y * w + x] = i
            p = pal[i]
            for j in range(3):
                e = c[j] - p[j]
                cur[k + 3 + j] += e * 7 / 16
                nxt[k - 3 + j] += e * 3 / 16
                nxt[k + j] += e * 5 / 16
                nxt[k + 3 + j] += e / 16
    return bytes(out)


def wide_canvas(picture, sides):
    """the wide picture as one image, 544x240 ([(r, g, b)] row by row): the left strip, the 320 px picture, the right
    strip. The palette is chosen over all of it, so the strips' colours (their own file's CLUT is the picture's) match
    the picture at the joins."""
    s = _art(sides, (2 * SIDE_W, SIDE_H))
    p = _art(picture, (320, 240))
    out = []
    for y in range(SIDE_H):
        out += s[y * 2 * SIDE_W:y * 2 * SIDE_W + SIDE_W] + p[y * 320:(y + 1) * 320] + s[y * 2 * SIDE_W + SIDE_W:(y + 1) * 2 * SIDE_W]
    return out


def _quantize(pixels, colors):
    """Pillow's quantize(colors, MEDIANCUT, no dither).getpalette()[:3 * colors], zero-padded (tools/mediancut.py)"""
    from tools import mediancut
    pal, _ = mediancut.quantize(pixels, colors)
    flat = [v for c in pal for v in c][:3 * colors]
    return flat + [0] * (3 * colors - len(flat))


def choose_palette(picture, sides, count):
    """count colours ([r, g, b, ...]) for a picture and its side strips: LOGO_COLOURS of them from the logo's box alone,
    the others from the wide picture"""
    x0, y0, x1, y1 = LOGO_BOX[picture]
    p = _art(picture, (320, 240))
    box = [c for y in range(y0, y1) for c in p[y * 320 + x0:y * 320 + x1]]
    return _quantize(box, LOGO_COLOURS) + _quantize(wide_canvas(picture, sides), count - LOGO_COLOURS)


def menu_background(data, path):
    """data (bytearray of an 8-bit TIM) with its picture and palette replaced by our own title menu background
    (content/title/menu-background.png, 320x240; the palette is chosen over the wide picture, see wide_canvas): the TIM keeps its header, CLUT place and size, so every release's
    TITLE2 takes it. Nothing of the disc's picture is kept."""
    clut, pix, w, h = _tim8(data, path)
    if h != 240:
        sys.exit(f'{path}: expected 240 rows, found {h}')
    pal = choose_palette(MENU_BACKGROUND, SIDES['ETCNA/TITLEW2.TIM'][0], 256)
    final = [rgb15(pal[3 * i:3 * i + 3]) or 0x0421 for i in range(256)]     # 0x0000 draws transparent
    usable = [i for i in range(256) if final[i] != 0x8000]
    q = to_palette(_art(MENU_BACKGROUND, (320, 240)), 320, [rgb24(final[i]) for i in usable], False)
    struct.pack_into('<256H', data, clut, *final)
    data[pix:pix + 320 * 240] = bytes(usable[i] for i in q)
    return data


def start_background(data, path='ETCNA/TITLE256.TIM'):
    """data (bytearray of a release's TITLE256, with its Press Start line in rows 240+, in any language) with rows 0-239
    replaced by content/title/start-background.png: the palette entries rows 240+ use stay as they are, the picture
    takes the others (dithered), and no pixel of it is drawn with a clear colour (0x8000 or 0x0000: transparent)."""
    clut, pix, w, h = _tim8(data, path)
    vals = struct.unpack_from('<256H', data, clut)
    keep = sorted(set(data[pix + 240 * w:pix + w * h]))
    free = [i for i in range(256) if i not in keep]
    kept = {vals[i] for i in keep}
    qp = choose_palette(START_BACKGROUND, SIDES['ETCNA/TITLEW1.TIM'][0], len(free))
    pal = [None] * 256
    for n, i in enumerate(free):
        c = list(qp[3 * n:3 * n + 3])
        while rgb15(c) in kept | {0, 0x8000}:      # a colour of ours equal to one the line needs would make disc_index
            c[2] = min(255, c[2] + 8) if c[2] < 248 else c[2] - 8       # (title_letters) ambiguous: one step away
        pal[i] = tuple(c)
    final = [vals[i] if i in keep else rgb15(pal[i]) or 0x0421 for i in range(256)]
    usable = [i for i in range(256) if final[i] not in (0, 0x8000)]     # a clear colour would draw transparent
    q = to_palette(_art(START_BACKGROUND, (320, 240)), 320, [rgb24(final[i]) for i in usable], True)
    data[pix:pix + 320 * 240] = bytes(usable[i] for i in q)
    struct.pack_into('<256H', data, clut, *final)
    return data


def sides_tim(path, centre, dither=True):
    """the wide-mode side strips (content/title/*-sides.png: 224x240, the left strip then the right one) as an 8-bit TIM
    of their own (image at SIDES_XY, CLUT at SIDES_CLUT in VRAM). centre: the finished TITLE256 or TITLE2 they continue:
    its 256 colours are the strips' too, so a strip's tone at the join is the picture's own, Floyd-Steinberg dithered
    like the picture."""
    sides = _art(path, (2 * SIDE_W, SIDE_H))
    vals = struct.unpack_from('<256H', centre, 20)
    usable = [i for i, v in enumerate(vals) if v not in (0, 0x8000)]     # a clear colour would draw transparent
    q = to_palette(sides, 2 * SIDE_W, [rgb24(vals[i]) for i in usable], dither)
    out = struct.pack('<II', 0x10, 9)
    out += struct.pack('<IHHHH', 12 + 512, *SIDES_CLUT, 256, 1)
    out += struct.pack('<256H', *vals)
    out += struct.pack('<IHHHH', 12 + SIDE_W * 2 * SIDE_H, *SIDES_XY, SIDE_W, SIDE_H)
    return out + bytes(usable[i] for i in q)


def press_start_fit(data):
    """data (bytearray of a release's own TITLE256 as its disc has it): a narrower Press Start Button line moved to the
    middle of the columns our executable shows, nothing else in them (the European line is followed by its language
    list). Any other file: unchanged."""
    width = RELEASE_PRESS_START.get(hashlib.sha1(data).hexdigest())
    if width is None:
        return data
    p = 8 + struct.unpack_from('<I', data, 8)[0]
    w, pix = struct.unpack_from('<H', data, p + 8)[0] * 2, p + 12
    u, v, qw, qh = PRESS_START
    dx = (qw - width) // 2
    for y in range(v - 1, v + qh + 1):       # one row more above and under: the line's own empty rows
        row = pix + y * w + u
        line = bytes(data[row:row + width])
        data[row:row + qw] = bytes([CLEAR]) * qw
        data[row + dx:row + dx + width] = line
    return data


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('out', nargs='?')
    ap.add_argument('--extracted', default=os.path.join(ROOT, 'extracted'))
    ap.add_argument('--tim', help='replace the picture of this TITLE256 in place')
    a = ap.parse_args()
    if a.tim:
        data = start_background(bytearray(open(a.tim, 'rb').read()), a.tim)
        open(a.tim, 'wb').write(data)
        return
    if not a.out:
        ap.error('OUTDIR or --tim')
    made = {}
    for path in ('ETCNA/TITLE256.TIM', 'ETCNA/TITLE2.TIM'):
        data = bytearray(open(os.path.join(a.extracted, path), 'rb').read())
        if path == 'ETCNA/TITLE256.TIM':
            data = start_background(press_start_fit(data), path)
        else:
            data = menu_background(data, path)
        made[path] = data
    for path, (png, picture, dither) in SIDES.items():
        made[path] = sides_tim(png, made[picture], dither)
    for path, data in made.items():
        dst = os.path.join(a.out, path)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        open(dst, 'wb').write(data)
        print(dst)


if __name__ == '__main__':
    main()
