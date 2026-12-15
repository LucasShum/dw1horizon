#!/usr/bin/env python3
"""Audit of the technique clips (slots 0x2E + i) of the imported species of a build, and of their care-slot hover.

  audit_technique_clips.py BUILD_DIR [--json OUT] [--ids 215 223 ...]

For each imported species with at least six techniques it measures, per technique slot, how far the body moves
(`excursion`: the largest, over the clip's ticks, of the mean world distance of the mesh vertices to their place at
tick 0, in body heights, root travel left out) and a fingerprint of the clip. It reports

  static   a technique whose clip never moves the body more than STATIC_EXCURSION: the attack plays as a held stand pose
  shared   a species whose six or more techniques play at most MAX_DISTINCT_SHARED different clips
  hover    a species that hovers in its field idle (lowest mesh point above HOVER_MIN) whose care slots (5, 7-13) come
           down to the ground or rise far above that hover: the height jumps when the partner is fed or praised

Exit status 1 when a species not in KNOWN_OPEN fails; KNOWN_OPEN is the list still to be authored.
Standard library and numpy (the card-game venv); the build must have imported-models/ and species/.
"""
import argparse, glob, hashlib, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import animsheet, mmd  # noqa: E402

STATIC_EXCURSION = 0.06
MAX_DISTINCT_SHARED = 2
HOVER_MIN = 25.0
CARE_SLOTS = (5, 7, 8, 10, 11, 12, 13)
CARE_SPREAD = 130.0     # a care slot's lowest point may differ from the idle's by this much (mesh units)
# species whose technique clips are still shared or static (see docs/reference/technique-clips.md for the follow-up)
KNOWN_OPEN = {213, 217, 251, 310, 312, 315, 316, 326, 407, 479, 480,      # shared clips
              239, 297, 302, 303, 306, 308, 400,                                                # held stand pose
              215, 275}     # care-slot hover: the audit reads the raw import; 215 gets its care heights from field_hover in the
                            # final provider (so this is a false positive there), 275's field_hover still lacks the care slots


def _verts(model, skeleton):
    return {b: [v[:3] for v in model.tmd.obj_verts(o)] for b, (o, _) in enumerate(skeleton) if o >= 0}


def _world(model, local, pose):
    pose = [list(p) for p in pose]
    pose[0] = [4096] * 3 + [0] * 6
    mats = mmd.bone_matrices(model, pose)
    pts = []
    for b, vs in local.items():
        M = mats[b]
        for v in vs:
            pts.append([sum(M[i][j] * v[j] for j in range(3)) + M[i][3] for i in range(3)])
    return pts


def excursion(model, skeleton, frames, local):
    base = _world(model, local, frames[0])
    top = max(p[1] for p in base) - min(p[1] for p in base)
    best = 0.0
    for t in range(1, len(frames), max(1, len(frames) // 12)):
        cur = _world(model, local, frames[t])
        d = sum(sum((a[i] - b[i]) ** 2 for i in range(3)) ** .5 for a, b in zip(cur, base)) / len(base)
        best = max(best, d)
    return best / max(1.0, top + 1)


def lowest(model, skeleton, frames, local):
    low = []
    for t in range(0, len(frames), max(1, len(frames) // 8)):
        pose = [list(p) for p in frames[t]]
        pts = _world(model, local, pose)
        low.append(-(max(p[1] for p in pts)) - pose[0][7])
    return min(low), max(low)


def audit(build, ids=None):
    exe = mmd.exe()
    rows = []
    for path in sorted(glob.glob(os.path.join(build, 'imported-models', '*.MMD'))):
        sid = os.path.basename(path)[:-4]
        if not sid.isdigit() or (ids and int(sid) not in ids):
            continue
        sid = int(sid)
        sp = glob.glob(os.path.join(build, 'species', f'{sid}-*.json')) or glob.glob(
            os.path.join(ROOT, 'content', 'species', f'{sid}-*.json'))
        techniques = len(json.load(open(sp[0])).get('techniques') or []) if sp else 0
        nb, skeleton = exe.bone_count[sid], exe.skeleton[sid]
        model = mmd.MMD.load(path, sid)
        local = _verts(model, skeleton)
        row = dict(id=sid, techniques=techniques, static=[], clips=[], hover=[])
        if techniques >= 6:
            for slot in range(0x2E, 0x2E + techniques):
                if slot >= len(model.anims.table) or model.anims.table[slot] is None:
                    continue
                frames = animsheet.slot_frames(model, nb, slot)[0]
                row['clips'].append(hashlib.md5(repr(frames).encode()).hexdigest()[:8])
                if excursion(model, skeleton, frames, local) < STATIC_EXCURSION:
                    row['static'].append(slot)
        idle = animsheet.slot_frames(model, nb, 0)[0]
        lo, _ = lowest(model, skeleton, idle, local)
        if lo > HOVER_MIN:
            for slot in CARE_SLOTS:
                if slot < len(model.anims.table) and model.anims.table[slot] is not None:
                    c0, c1 = lowest(model, skeleton, animsheet.slot_frames(model, nb, slot)[0], local)
                    if min(abs(c0 - lo), abs(c1 - lo)) > CARE_SPREAD or c1 - c0 > CARE_SPREAD * 2:
                        row['hover'].append(slot)
        row['clips'] = len(set(row['clips']))
        row['shared'] = techniques >= 6 and 0 < row['clips'] <= MAX_DISTINCT_SHARED
        rows.append(row)
    return rows


def failing(rows):
    return [r for r in rows if (r['static'] or r['shared'] or r['hover']) and r['id'] not in KNOWN_OPEN]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('build')
    ap.add_argument('--json')
    ap.add_argument('--ids', nargs='*', type=int)
    a = ap.parse_args()
    rows = audit(a.build, a.ids)
    for r in rows:
        if r['static'] or r['shared'] or r['hover']:
            print(r['id'], 'techniques', r['techniques'], 'clips', r['clips'], 'static', r['static'],
                  'shared' if r['shared'] else '', 'care-hover', r['hover'],
                  '(known open)' if r['id'] in KNOWN_OPEN else '')
    if a.json:
        json.dump(rows, open(a.json, 'w'), indent=1)
    bad = failing(rows)
    print(f'{len(rows)} species; {len(bad)} new failures')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
