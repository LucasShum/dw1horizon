"""IceDevimon's sleep (species 100, slot 9, "asleep") lies on the floor instead of 107 units above it.

The record original takes slot 9 from its animation donor, Devimon, whose body ends the sleep hovering (flyer) with the
lowest vertex about 107 units over the ground ("Icedevimon levita acostado al dormir", Discord 2026-12-17). Each tick the
body is lowered by the height of its lowest vertex above the floor (smoothed over three ticks, root at rest), with the
chest's height channel as Musyamon's and Starmon's sleeps do. Only slot 9 changes; the clip keeps its length and events.

Offline: `python3 tools/models/edit.py --originals get 100`, then
`python3 -m tools.models.field_animations.icedevimon_sleep --source THAT.MMD --out AFTER.MMD`,
`edit.py --originals repin 100 AFTER.MMD` and `edit.py --originals put 100 AFTER.MMD`.
"""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
import animsheet  # noqa: E402
import mmd  # noqa: E402
import motioncyclelayer  # noqa: E402
import motionstorage  # noqa: E402
from motiondiscidentity import changed_programs  # noqa: E402

SPECIES = 100
SLOT = 9
CHEST = 1


def low_point(model, skeleton, pose):
    """Height of the lowest body vertex above the floor in `pose`, the root at rest (y is down in the model)."""
    pose = [list(p) for p in pose]
    pose[0] = [4096] * 3 + [0] * 6
    mats = mmd.bone_matrices(model, pose)
    top = None
    for b, (obj, _) in enumerate(skeleton):
        if obj < 0:
            continue
        M = mats[b]
        for v in model.tmd.obj_verts(obj):
            y = sum(M[1][j] * v[j] for j in range(3)) + M[1][3]
            top = y if top is None else max(top, y)
    return -top


def grounded(model, skeleton, frames):
    need = [max(0., low_point(model, skeleton, f) - 2.) for f in frames]
    drop = [sum(need[max(0, i - 1):i + 2]) / len(need[max(0, i - 1):i + 2]) for i in range(len(need))]
    drop = [min(d, n) for d, n in zip(drop, need)]            # never lower than the body allows
    out = [[list(bone) for bone in f] for f in frames]
    for f, d in zip(out, drop):
        f[CHEST][7] = round(f[CHEST][7] + d)
    return out


def build(data, spec):
    skeleton = spec['model']['skeleton']
    nb = len(skeleton)
    old = mmd.MMD.parse(data, nb)
    old.type = SPECIES
    frames, loop, events = animsheet.slot_frames(old, nb, SLOT)
    frames = [[[int(round(v)) for v in bone] for bone in f] for f in frames]
    lowered = grounded(old, skeleton, frames)
    new = mmd.MMD.parse(data, nb)
    new.type = SPECIES
    clip = mmd.encode_anim(lowered, nb, None, [e for e in events if e[1] in ('sound', 'tex')], tol=0, repeats=False)
    new.anims.anims.append(clip)
    new.anims.table[SLOT] = len(new.anims.anims) - 1
    for anim in new.anims.anims:
        anim.tail = b''
    new.anims.anims, new.anims.table = motioncyclelayer.share_identical_streams(new.anims.anims, new.anims.table)
    out = new.build()
    effective = mmd.MMD.parse(out, nb)
    effective.type = SPECIES
    assert effective.tmd.build() == old.tmd.build()
    changed = changed_programs(old, effective)
    assert changed == [SLOT], changed
    return out, dict(changed_slots=changed, storage=motionstorage.require(out, nb))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    spec = json.loads((ROOT / 'content/species/100-icedevimon.json').read_text())
    data, proof = build(a.source.read_bytes(), spec)
    a.out.write_bytes(data)
    print(json.dumps(proof, indent=2, default=str))


if __name__ == '__main__':
    main()
