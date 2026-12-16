"""Musyamon's blade techniques swing the sword (species 325; slots 0x34, 0x38, 0x39, 0x3A, 0x3B, 0x3D).

Offline only (player builds replay the pinned delta): `tools/models/edit.py get 325` on the commit before this change, the
importer output of the species' spec with three more clips (`CLIPS`: the spec copy gets the clips named there, edit.py sources
--unchecked on it, never committed), then

    python3 -m tools.models.field_animations.musyamon_blades --source THAT.MMD --clips CLIPS.MMD --out AFTER.MMD

and `edit.py repin 325 AFTER.MMD`, `edit.py put 325 AFTER.MMD`.

What was wrong ("it kicks instead of swinging its sword"): the delta pointed Quick Slash at the punch and Cross Cutter and Armor
Break (through `technique_aliases`) at Dynamite Kick, Wind Cutter and Death Claw at the charge; the source game's own sword slash
(anim_16, the importer's 0x39) was in the importer output but dropped.

What the source game has (Digimon World 2003's M173MSHA, 15 clips): one sword attack, played as five clips (anim_14 the sword
raised, anim_15 a hold of it, anim_16 the jump slash, anim_17 and anim_18 the way back to the stance) and nothing else with the
blade: no thrust, no throw, no cross cut. Three programs are made of those, each ending eased into the battle idle:

    slash     anim_16 (the importer's 0x39)                         Quick Slash, Wind Cutter
    wind-up   anim_14 eased into anim_16                            Armor Break, Death Claw
    follow    anim_16 eased into anim_18                            Cross Cutter, Blade Throw

Sleep (slot 9) lay about 50 units above the floor, only the sword tip touching it: the body bones' lowest point is brought to the
floor each tick (the sword, bone 22, and the cape, bones 17 and 25-27, may sink), by lowering the chest's height channel.

Poses are the importer's, fitted to our rig's joint offsets (clip_rig.fit). The sound event of each slash stays on its swing.
The build refuses another source, a model that is over the animation storage budget and a change outside these slots.
"""
import argparse
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
import animsheet  # noqa: E402
import mmd  # noqa: E402
import motioncyclelayer  # noqa: E402
import motionstorage  # noqa: E402
from motiontailspace import interpolate_pose  # noqa: E402
from tools.models import clip_rig  # noqa: E402

SPECIES, NB = 325, 28
SOURCE = '128eadd6df6b607845118ff57fcad81214156e835e2015909e9c426eff3a08b2'      # `edit.py get 325` before this change
SLOTS = {0x34: 'slash', 0x39: 'slash', 0x38: 'windup', 0x3B: 'windup', 0x3A: 'follow', 0x3D: 'follow'}
IDLE = 0x21                       # the battle idle: the rig the clips are fitted to and the pose each program ends in
EASE = 3                          # ticks of the blend between two source clips
LEAD = 2                          # ticks of the blend from the battle idle into the slash (it starts 60 units above the idle's hips)
SLEEP, SWORD, CAPE = 9, 22, (17, 25, 26, 27)
SETTLE = 4                        # ticks of the blend back into the battle idle


def ease(a, b, ticks):
    """The `ticks` poses between a and b (not a, not b)."""
    return [interpolate_pose(a, b, round(4096 * i / (ticks + 1))) for i in range(1, ticks + 1)]


def poses(model, slot):
    frames, _, events = animsheet.slot_frames(model, NB, slot)
    return [[[round(v) for v in bone] for bone in pose] for pose in frames], list(events)


def body_low(model, pose):
    """Height of the lowest vertex of the body bones (not the sword, not the cape) in `pose`, the root at rest."""
    skeleton = mmd.exe().skeleton[SPECIES]
    pose = [list(p) for p in pose]
    pose[0] = [4096] * 3 + [0] * 6
    mats = mmd.bone_matrices(model, pose)
    low = None
    for b, (obj, _) in enumerate(skeleton):
        if obj < 0 or b == SWORD or b in CAPE:
            continue
        M = mats[b]
        for v in model.tmd.obj_verts(obj):
            y = -(sum(M[1][j] * v[j] for j in range(3)) + M[1][3])
            low = y if low is None else min(low, y)
    return low


def grounded(model, frames):
    """`frames` with the chest lowered so the body bones' lowest point is at the floor (smoothed over three ticks)."""
    need = [max(0., body_low(model, f) - 2.) for f in frames]
    drop = [sum(need[max(0, i - 1):i + 2]) / len(need[max(0, i - 1):i + 2]) for i in range(len(need))]
    drop = [min(d, n) if n < d else d for d, n in zip(drop, need)]           # never lower than the body allows
    out = [[list(bone) for bone in f] for f in frames]
    for f, d in zip(out, drop):
        f[1][7] = round(f[1][7] + d)
    return out


def build(source, clips):
    """(bytes, report): the source model with the blade slots as their programs."""
    if hashlib.sha256(source).hexdigest() != SOURCE:
        raise ValueError('musyamon_blades: not the model `edit.py get 325` gave before this change')
    mmd.exe()
    model, ours = mmd.MMD.parse(source, NB), mmd.MMD.parse(source, NB)
    theirs = mmd.MMD.parse(clips, NB)
    ours.type = SPECIES
    rest = poses(model, IDLE)[0][0]
    reference = poses(theirs, IDLE)[0][0]
    fit = lambda frames: [[[round(v) for v in bone] for bone in pose]                      # noqa: E731
                          for pose in clip_rig.fit(frames, reference, rest)]
    slash, slash_events = poses(theirs, 0x39)
    raise_, _ = poses(theirs, 0x2E)
    back, _ = poses(theirs, 0x33)
    slash, raise_, back = fit(slash), fit(raise_), fit(back)
    sound = [e for e in slash_events if e[1] == 'sound']
    out = {}
    start = [rest] + ease(rest, slash[0], LEAD)
    out['slash'] = (start + slash + ease(slash[-1], rest, SETTLE) + [rest], [(k + len(start), kind, c) for k, kind, c in sound])
    lead = raise_ + ease(raise_[-1], slash[0], EASE)
    out['windup'] = (lead + slash + ease(slash[-1], rest, SETTLE) + [rest], [(k + len(lead), kind, c) for k, kind, c in sound])
    follow = start + slash + ease(slash[-1], back[0], EASE)
    out['follow'] = (follow + back + ease(back[-1], rest, SETTLE) + [rest], [(k + len(start), kind, c) for k, kind, c in sound])
    programs, report = {}, {}
    ours_frames, _, sleep_events = animsheet.slot_frames(ours, NB, SLEEP)
    sleep = grounded(ours, [[[round(v) for v in bone] for bone in pose] for pose in ours_frames])
    sleep_anim = mmd.encode_anim(sleep, NB, None, sleep_events, tol=1, repeats=False)
    for name, (samples, events) in out.items():
        programs[name] = mmd.encode_anim(samples, NB, None, events, tol=1, repeats=False)
        report[name] = dict(ticks=len(samples) - 1, slots=sorted(hex(s) for s, n in SLOTS.items() if n == name))
    model.anims.table += [None] * (max(SLOTS) + 1 - len(model.anims.table))
    index = {}
    for name, anim in programs.items():
        index[name] = len(model.anims.anims)
        model.anims.anims.append(anim)
    for slot, name in SLOTS.items():
        model.anims.table[slot] = index[name]
    model.anims.table[SLEEP] = len(model.anims.anims)
    model.anims.anims.append(sleep_anim)
    used = sorted({i for i in model.anims.table if i is not None})
    renumber = {old: new for new, old in enumerate(used)}
    model.anims.anims = [model.anims.anims[i] for i in used]
    model.anims.table = [None if i is None else renumber[i] for i in model.anims.table]
    model.anims.anims, model.anims.table = motioncyclelayer.share_identical_streams(model.anims.anims, model.anims.table)
    data = model.build()
    motionstorage.require(data, NB)
    after = mmd.MMD.parse(data, NB)
    for slot, i in enumerate(ours.anims.table):
        if i is not None and slot not in SLOTS and slot != SLEEP and animsheet.slot_frames(ours, NB, slot) != animsheet.slot_frames(after, NB, slot):
            raise ValueError(f'musyamon_blades: slot {slot:#x} changed')
    return data, report


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--source', required=True)
    ap.add_argument('--clips', required=True)
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    data, report = build(Path(a.source).read_bytes(), Path(a.clips).read_bytes())
    Path(a.out).write_bytes(data)
    for name, row in report.items():
        print(name, row)
    print(motionstorage.audit(data, NB)['resident_bytes'], 'resident bytes of', motionstorage.audit(data, NB)['resident_limit'])


if __name__ == '__main__':
    main()
