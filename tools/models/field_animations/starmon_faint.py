"""Starmon's faint (species 243, slot 0x2B): fall once and stay down.

The clip was retargeted from the donor's faint, which is 20 ticks long, onto Starmon's 40-tick slot, and the retarget wrapped
round the donor's clip: at tick 21 the pose snapped back to the standing start (a turn of about 1100 degrees in one tick)
and the whole fall played again, so a defeated Starmon stood up and went down a second time. The fall now plays once
(ticks 1-21) and the last pose, flat on its back, is held to the end of the 40 ticks, which keeps the clip's length, its
sound and the engine's wait for it as they were.

Offline: `tools/models/edit.py get 243`, then
`python3 -m tools.models.field_animations.starmon_faint --source THAT.MMD --out AFTER.MMD`, `edit.py repin 243 AFTER.MMD`
and `edit.py put 243 AFTER.MMD`.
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

SPECIES = 243
SLOT = 0x2B
FALL = 21          # the donor's fall: ticks 1-21; the retarget restarted it at tick 22


def build(data, skeleton):
    nb = len(skeleton)
    old = mmd.MMD.parse(data, nb)
    old.type = SPECIES
    frames, loop, events = animsheet.slot_frames(old, nb, SLOT)
    assert loop is None and len(frames) > FALL
    held = [[[int(round(v)) for v in bone] for bone in frames[min(k, FALL - 1)]] for k in range(len(frames))]
    new = mmd.MMD.parse(data, nb)
    new.type = SPECIES
    clip = mmd.encode_anim(held, nb, None, [e for e in events if e[1] in ('sound', 'tex')], tol=0, repeats=False)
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
    skeleton = json.loads((ROOT / 'content/species/243-starmon.json').read_text())['model']['skeleton']
    data, proof = build(a.source.read_bytes(), skeleton)
    a.out.write_bytes(data)
    print(json.dumps(proof, indent=2, default=str))


if __name__ == '__main__':
    main()
