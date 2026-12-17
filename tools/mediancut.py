"""Pillow's MEDIANCUT quantizer (Image.quantize(colors, method=MEDIANCUT), kmeans 0) in plain Python, the same
palette and indices: the localize step's tournament banners and the title step's pictures (tools/title_stamp.py) are
quantized with it on the player's path, which has no Pillow (docs/derive.md).

    quantize(pixels, colors) -> (palette [(r, g, b)], indices)     pixels: [(r, g, b)] row-major

A port of Pillow 12.3.0's src/libImaging/Quant.c (quantize, median_cut, splitlists, map_image_pixels_from_median_box)
and QuantHeap.c, step for step where the result depends on it:
  - the colour table is keyed by PIXEL_HASH (a 32-bit hash): two colours with the same hash are one entry, the first
    one seen (Pillow's pixel_cmp compares the hashes); its count is both's. Above 65536 entries Pillow rescales the
    colours (not ported: a banner has at most 256 x 256 pixels; quantize refuses more entries);
  - boxes are split in the order of Pillow's binary heap on their pixel counts (ties as its heap leaves them), along
    the axis of the largest range weighted 77/150/29, the higher values going left, the split value's run kept left;
    a box of volume 1 is not split;
  - palette entries are numbered in the tree's order (left first), each the rounded average of the pixels in its box;
  - each colour is mapped from its box's entry to the nearest entry (squared RGB distance) found among the entries no
    farther than twice that distance from it, in order of distance then index, as Quant.c's distance tables.
Standard library only.
"""

from collections import Counter
from operator import itemgetter

_AXIS = (itemgetter(0), itemgetter(1), itemgetter(2))

MAX_HASH_ENTRIES = 65536


def _hash(r, g, b):
    return ((r * 463) ^ ((g << 8) * 10069) ^ ((b << 16) * 64997)) & 0xFFFFFFFF


class _Box:
    __slots__ = ('cols', 'count', 'l', 'r', 'volume', '_ranges')

    def __init__(self, cols, count):
        self.cols, self.count, self.l, self.r, self.volume, self._ranges = cols, count, None, None, -1, None

    def bounds(self, axis):
        """(highest, lowest) value of the colours on the axis (the three axes found once per box)"""
        rg = self._ranges
        if rg is None:
            r, g, b, _ = zip(*self.cols)
            rg = self._ranges = ((max(r), min(r)), (max(g), min(g)), (max(b), min(b)))
        return rg[axis]


class _Heap:
    """QuantHeap.c: a binary heap on [1..n], the largest pixel count on top."""
    def __init__(self):
        self.h = [None]

    @staticmethod
    def cf(a, b):
        return a.count - b.count

    def add(self, v):
        h = self.h
        h.append(None)
        k = len(h) - 1
        while k != 1:
            if self.cf(v, h[k // 2]) <= 0:
                break
            h[k] = h[k // 2]
            k >>= 1
        h[k] = v

    def remove(self):
        h = self.h
        n = len(h) - 1
        if not n:
            return None
        top, v = h[1], h[n]
        h.pop()
        n -= 1
        k = 1
        while k * 2 <= n:
            l = k * 2
            if l < n and self.cf(h[l], h[l + 1]) < 0:
                l += 1
            if self.cf(v, h[l]) > 0:
                break
            h[k] = h[l]
            k = l
        if n:
            h[k] = v
        return top


def _volume(b):
    if b.volume < 0:
        if not b.cols:
            b.volume = 0
        else:
            v = 1
            for axis in range(3):
                hi, lo = b.bounds(axis)
                v *= hi - lo + 1
            b.volume = v
    return b.volume


def _split(node):
    """Quant.c split + splitlists: the node's colours in two boxes (node.l: the high side of the axis)."""
    f = []
    for axis, w in enumerate((77, 150, 29)):
        hi, lo = node.bounds(axis)
        f.append((hi - lo) * w)
    axis = 0
    for i in (1, 2):
        if f[axis] < f[i]:
            axis = i
    cols = sorted(node.cols, key=_AXIS[axis], reverse=True)     # (membership depends on values only; equal values keep their order)
    left, n0, i = 0, 0, 0
    while i < len(cols):
        left += cols[i][3]
        n0 += cols[i][3]
        i += 1
        if left * 2 > node.count:
            break
    if i < len(cols):
        v = cols[i - 1][axis]
        while i < len(cols) and cols[i][axis] == v:
            n0 += cols[i][3]
            i += 1
    lo_part, hi_part = cols[:i], cols[i:]
    if not hi_part:                                          # (the last value's run goes right)
        v = cols[-1][axis]
        j = len(cols)
        while j > 0 and cols[j - 1][axis] == v:
            j -= 1
        lo_part, hi_part = cols[:j], cols[j:]
        n0 = sum(c[3] for c in lo_part)
    node.l = _Box(lo_part, n0)
    node.r = _Box(hi_part, node.count - n0)
    node.cols = None


def quantize(pixels, colors):
    """-> (palette [(r, g, b)], indices) as Pillow's quantize(colors, MEDIANCUT) of an RGB image of these pixels."""
    try:
        counts = Counter(pixels)                             # (each colour once, in the order first seen, with its count)
    except TypeError:                                        # (pixels given as lists)
        pixels = [tuple(p) for p in pixels]
        counts = Counter(pixels)
    table = {}                                               # hash -> [r, g, b, count] (the first colour seen)
    hashed = {p: _hash(*p) for p in counts}                  # (each colour's hash, found once)
    for p, n in counts.items():
        k = hashed[p]
        e = table.get(k)
        if e is None:
            table[k] = [p[0], p[1], p[2], n]
        else:
            e[3] += n
    if len(table) > MAX_HASH_ENTRIES:
        raise ValueError(f'{len(table)} colours: Pillow rescales above {MAX_HASH_ENTRIES} (not ported)')
    root = _Box([tuple(e) for e in table.values()], len(pixels))
    heap = _Heap()
    heap.add(root)
    n = colors
    while True:
        n -= 1
        if not n:
            break
        while True:
            b = heap.remove()
            if b is None:
                break
            if _volume(b) != 1:
                break
        if b is None:
            break
        _split(b)
        heap.add(b.l)
        heap.add(b.r)
    box_of = {}                                              # hash -> palette entry
    entries = [0]

    def annotate(b):
        if b.l is not None:
            annotate(b.l); annotate(b.r)
            return
        for c in b.cols:
            box_of[hashed[(c[0], c[1], c[2])]] = entries[0]
        if b.cols:
            entries[0] += 1
    annotate(root)
    npal = entries[0]
    sums = [[0, 0, 0, 0] for _ in range(npal)]
    for p, n in counts.items():
        s = sums[box_of[hashed[p]]]
        s[0] += p[0] * n; s[1] += p[1] * n; s[2] += p[2] * n; s[3] += n
    pal = [tuple(int(.5 + s[i] / s[3]) for i in range(3)) for s in sums]
    dist = [[(a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2 for b in pal] for a in pal]
    order = [sorted(range(npal), key=row.__getitem__) for row in dist]     # (the sort is stable: equal distances stay in index order)
    seen = {}
    for p in counts:
        box = box_of[hashed[p]]
        q = pal[box]
        best = (q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2 + (q[2] - p[2]) ** 2
        v, limit, row = box, best << 2, dist[box]
        for j in order[box]:
            if row[j] > limit:
                break
            q = pal[j]
            d = (q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2 + (q[2] - p[2]) ** 2
            if d < best:
                best, v = d, j
        seen[p] = v
    return pal, [seen[p] for p in pixels]


def _use_native():
    """With the C module dwnative present (tools/native/build.py), quantize runs in C for pixels of 0..255 ints: the
    same palette and indices; anything else (and what this one raises on) stays here."""
    global quantize
    try:
        from derive import crmath
    except ImportError:
        try:
            from tools.derive import crmath
        except ImportError:
            return
    n = crmath.native()
    if n is None:
        return
    c_quantize, py_quantize = n.mediancut, quantize

    def quantize(pixels, colors):
        r = c_quantize(pixels, colors)
        return py_quantize(pixels, colors) if r is None else r
    quantize.__doc__ = py_quantize.__doc__


_use_native()
