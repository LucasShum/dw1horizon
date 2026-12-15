#!/usr/bin/env python3
"""Audit: the Tamer must never start (or be put) inside another entity's collision box with no way out.

Engine rule (decomp map.c entityCheckEntityCollision, GAME_STATE 0, entity == ENTITY_TABLE[0]): the Tamer's check
is a plain box overlap with every visible living entity other than the partner (the partner is the `source` and is
skipped, tamer.c checkMapInteraction), whatever the step direction. A Tamer standing inside an NPC's box (radii
added, inclusive) therefore cannot take any step that still overlaps it, and a 50-unit step cannot leave a box
deeper than that: he is blocked in every direction until the NPC goes away. The map check (map_collision.c) is
applied as well, so a start on or beside a blocked tile can be stuck too.

Checked for every arrival point (warps whose target map or coordinates are set) of:
  * every original screen in extracted/MAP (all placements in its digimon list treated as present: conservative);
  * every authored new screen (tools/check_npc_routes.py: placements, with its clock/wild-battle visibility states).
Not covered (not data): wandering NPCs, scripted NPC walks, and Tamer positions set by script walks (tamer.walk).

Needs the USA extraction for the first part (skipped without it). Exit status 1 on any stuck start.
    python3 tools/check_entry_overlap.py [--info]
"""
import argparse
import glob
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import content
import dwmap
from maps import reach

TAMER_RADIUS = 100

# Original screens whose arrival starts inside a placed Digimon's box in content/maps' data and that nobody has yet
# shown in play to be stuck (the digimon list entry may be hidden or hostile at that moment: see the scripts of the
# screen). Reviewed 2026-12-15: a new entry here needs a reason; a fixed one must leave the list (the test says so).
# Screen number: (arrival, what stands there).
CANDIDATES = {
    32: ((-994, -1315), 'TUNN09 Drimogemon, placed exactly on the arrival (exit 1); script 32 plays it digging'),
    40: ((-336, -1146), 'GCAN05 Agumon id 3, wild, 140 units away'),
    49: ((-42, -819), 'GCAN11 four stationary entries stacked at (-109,-853)'),
    76: ((52, 3683), 'GIAS07 Goblimon 125'),
    79: ((-86, 1745), 'KODA00 Tyrannomon 132 (wild, range 10)'),
    234: ((0, 2472), 'MIHA06 Vademon 150'),
}
# Repaired by a story recipe the audit does not run (tools/test_ogre02_arrival.py proves it).
REPAIRED = {47: 'story/mods/what-the-island-forgot/maps/ogre02-arrival.py'}


def species_radii():
    out = {}
    for p in (ROOT / 'content/species').glob('*.json'):
        d = json.loads(p.read_text())
        out[d['id']] = d['model']['radius']
    return out


def inside(x, z, ex, ez, er, r=TAMER_RADIUS):
    """entityIsInEntity: inclusive box overlap."""
    return abs(x - ex) <= r + er and abs(z - ez) <= r + er


def arrivals(m):
    return [(w['x'], w['z']) for w in m.warps if w['targetMap'] != -1]


def stuck_at(m, x, z, bodies, blk=None):
    """True when no step of the engine's 32 headings can be taken from (x, z): each one is cut by the map's
    leading edges or ends overlapping a body."""
    if blk is None:
        blk = reach._table(m)
    for dx, dz in reach._moves():
        nx, nz = x + dx, z + dz
        if not reach._step_ok(m, nx, nz, dx, dz, TAMER_RADIUS, blk):
            continue
        if any(inside(nx, nz, bx, bz, br) for bx, bz, br in bodies):
            continue
        return False
    return True


def check_start(m, x, z, bodies, label, blk=None):
    """(errors, infos) for one arrival point against the bodies that can be present together."""
    errors, infos = [], []
    hit = [b for b in bodies if inside(x, z, *b)]
    if reach.blocked(m, *reach.model_tile(x, z)) and (m.collision[reach.model_tile(x, z)[1] * 100 + reach.model_tile(x, z)[0]] & 0x80):
        errors.append(f'{label}: arrival ({x},{z}) is on a blocked tile')
    if stuck_at(m, x, z, bodies, blk):
        why = 'inside ' + ', '.join(f'body at ({b[0]},{b[1]}) r{b[2]}' for b in hit) if hit else 'walled in by the map'
        errors.append(f'{label}: arrival ({x},{z}) cannot move in any direction ({why})')
    elif hit:
        infos.append(f'{label}: arrival ({x},{z}) overlaps {len(hit)} body(ies) but a step leaves')
    return errors, infos


def original_screens(radii):
    """(label, map, bodies, used arrival points) for each original screen. A warp is used when some screen's exit
    leads to it (targetMap/targetExit); the digimon list is only read when the screen row has reads_digimon."""
    rows = {}
    for p in glob.glob(str(ROOT / 'content/screens/*.json')):
        d = json.loads(Path(p).read_text())
        if d['id'] < 255:
            rows[d['id']] = d
    maps = {}
    for p in glob.glob(str(ROOT / 'extracted/MAP/*/*.MAP')):
        # as the game gets it before the story's own edits: content/maps (placements, collision) over the disc's
        maps[Path(p).stem] = dwmap.MapFile(content.build_map(Path(p).stem, Path(p).read_bytes()))
    used = {}
    for sid, d in rows.items():
        m = maps.get(d['file'])
        for w in (m.warps if m else []):
            if w['targetMap'] in rows and w['targetMap'] != -1:
                used.setdefault(w['targetMap'], set()).add(w['targetExit'])
    for sid, d in sorted(rows.items()):
        m = maps.get(d['file'])
        if m is None or sid not in used:
            continue
        bodies = [(e['posX'], e['posZ'], radii[e['type']]) for e in m.digimon
                  if d.get('reads_digimon') and e['type'] in radii and e['currentHP'] != 0]
        pts = [(m.warps[k]['x'], m.warps[k]['z']) for k in sorted(used[sid]) if 0 <= k < 10]
        if sid in REPAIRED:
            continue
        yield f"{sid}:{d['file']}", m, bodies, pts


def authored_screens():
    import check_npc_routes as routes
    for s in routes.placements():
        if not s['npcs']:
            continue
        m = routes.authored_geometry(s)
        for state in routes.visible_states(s):
            yield f"{s['screen']}:{s['map']}", m, [s['npcs'][i][1:] for i in state], arrivals(m)


def audit(include_original=True, include_authored=True):
    errors, infos, count = [], [], 0
    sources = []
    if include_original:
        sources.append(original_screens(species_radii()))
    if include_authored:
        sources.append(authored_screens())
    for source in sources:
        for label, m, bodies, points in source:
            blk = reach._table(m)
            for x, z in points:
                count += 1
                e, i = check_start(m, x, z, bodies, label, blk)
                errors += e
                infos += i
    return sorted(set(errors)), sorted(set(infos)), count


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--strict', action='store_true', help='fail on the unproven candidates in CANDIDATES too')
    ap.add_argument('--info', action='store_true', help='also list overlaps a step can leave')
    a = ap.parse_args()
    has_disc = (ROOT / 'extracted/MAP').is_dir()
    errors, infos, count = audit(include_original=has_disc)
    known = [e for e in errors if any(e.startswith(f'{n}:') and f'({x},{z})' in e for n, ((x, z), _) in CANDIDATES.items())]
    if not a.strict:
        errors = [e for e in errors if e not in known]
    if a.info:
        print('\n'.join(infos))
    print('\n'.join(errors))
    print(f'{count} arrivals checked' + ('' if has_disc else ' (original screens skipped: no extraction)')
          + f', {len(errors)} stuck, {len(known) if not a.strict else 0} unproven candidates (see CANDIDATES), '
          f'{len(infos)} overlaps that can be left')
    return 1 if errors else 0


if __name__ == '__main__':
    sys.exit(main())
