#!/usr/bin/env python3
"""Toy Town, the plaza (OMOC01, screen 144): the blue brick under the pavilion is solid.

The original's collision leaves the floor under the big blue brick free, and the brick's top is only background (the
four pavilion pillars and the roof are pieces drawn over the characters, the top face between them is not), so the
tamer could walk up onto the brick and stand on it as on a carpet. The footprint is walled: every free tile whose
centre is drawn on the brick's top face (the polygon below, in background pixels). The white arch's passage in front of
it, the plaza and the exits are untouched. No picture is changed; the map is the player's own with the collision edited.

    python3 omoc01-brick.py OUT_DIR        writes OUT_DIR/OMOC01.MAP and OMOC01.TFS (they replace the disc's)
"""
import os, shutil, sys
from mapbase import extracted, Cam, dwmap, check_arrivals
from maps import reach

# the brick's top face on the 640x768 background (left-back, right-back, right end, right-front, front corner)
TOP_FACE = [(424, 562), (617, 528), (640, 534), (640, 610), (597, 620), (456, 662)]
WALL = 0x80


def inside(poly, u, v):
    n, c = len(poly), False
    for i in range(n):
        (x0, y0), (x1, y1) = poly[i], poly[(i + 1) % n]
        if (y0 > v) != (y1 > v) and u < x0 + (v - y0) * (x1 - x0) / (y1 - y0): c = not c
    return c


def footprint(m):
    """The free tiles drawn on the brick's top face (tile index list)."""
    b = dwmap.camera_basis(m)
    out = []
    for tz in range(100):
        for tx in range(100):
            if m.collision[tz * 100 + tx]: continue
            u, v = dwmap.project(m, b, ((tx - 50) * 100 + 50, 0, (49 - tz) * 100 + 50))[:2]
            if inside(TOP_FACE, u, v): out.append(tz * 100 + tx)
    return out


def main(out):
    os.makedirs(out, exist_ok=True)
    src = extracted('OMOC01')
    shutil.copyfile(src + '.TFS', os.path.join(out, 'OMOC01.TFS'))
    m = dwmap.MapFile(open(src + '.MAP', 'rb').read())
    before = reach.from_spawn_coordinates(m, starts=[(m.warps[0]['x'], m.warps[0]['z'])])
    tiles = footprint(m)
    if not 40 <= len(tiles) <= 100: sys.exit(f'OMOC01: the brick footprint has {len(tiles)} tiles, expected about 70')
    col = list(m.collision)
    for i in tiles: col[i] = WALL
    m.collision = col
    check_arrivals(m, 'OMOC01')
    after = reach.from_spawn_coordinates(m, starts=[(m.warps[0]['x'], m.warps[0]['z'])])
    # every exit and arrival that was reachable still is; what is lost is only the brick's own tiles
    lost = before - after
    wanted = {(((i % 100) * 100 - 4950), (4950 - (i // 100) * 100)) for i in tiles}
    stray = [p for p in lost if not any(abs(p[0] - w[0]) <= 200 and abs(p[1] - w[1]) <= 200 for w in wanted)]
    if stray: sys.exit(f'OMOC01: walling the brick cut off other floor: {sorted(stray)[:6]}')
    for k, w in enumerate(m.warps):
        if w['x'] or w['z']:
            if (w['x'], w['z']) in before and (w['x'], w['z']) not in after:
                sys.exit(f'OMOC01: arrival {k} is no longer reachable')
    open(os.path.join(out, 'OMOC01.MAP'), 'wb').write(m.build())
    print(f'OMOC01: brick footprint {len(tiles)} tiles walled, reach {len(before)} -> {len(after)}')


if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    main(sys.argv[1])
