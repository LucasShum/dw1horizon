#!/usr/bin/env python3
"""The C module dwnative against the Python functions it replaces: the same results, bit for bit and type for type.

  python3 tools/native/test_equivalence.py [--inputs RECORDED.pkl ...] [--crmath CRMATH_ARGS.pkl ...] [--random N]

Inputs: arguments recorded from real build steps (a pickle {function name: [(args, kwargs)]}), crmath arguments
recorded the same way ({sin|cos|atan2|atan|...: [args]}), and N random ones per function (always: special values,
angles in engine units, matrices of floats and of mixed ints and floats, integer channels for fit_segments). Each runs
through the Python function (crmath.PYTHON, mmd's and retarget's own) and the C one, with crmath installed (as in
the build) and, for the trig-dependent ones, also without it (math's own sin and cos). A result differs when its
structure, a type or a float's bits differ; exceptions must match in type. Exits 1 on any difference.
Standard library only (needs tools/dwnative*, made by tools/native/build.py).
"""
import argparse
import math
import os
import pickle
import random
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path[:0] = [os.path.dirname(TOOLS), TOOLS]
from tools.derive import crmath  # noqa: E402

N = crmath.native()
if N is None:
    sys.exit('dwnative is not built (or DW_NATIVE=0): python3 tools/native/build.py')
import mmd  # noqa: E402
import retarget  # noqa: E402
import dwmap  # noqa: E402
from maps import reach  # noqa: E402
import mediancut  # noqa: E402
import sound  # noqa: E402
from derive import texel  # noqa: E402
sys.path.insert(0, os.path.join(TOOLS, 'models', 'field_animations'))
import chibi  # noqa: E402

def py_functions():
    import importlib
    src = {}
    for modname, names in (('mmd', ('rot_matrix', 'mat_mul', 'matrix_euler', 'fit_segments')), ('retarget', ('m3mul', 'play')),
                           ('dwmap', ()), ('maps/reach', ()), ('mediancut', ()),
                           ('sound', ()), ('derive/texel', ()), ('models/field_animations/chibi', ())):
        # the Python definitions: reload the module source with DW_NATIVE=0 into a private namespace
        path = os.path.join(TOOLS, modname + '.py')
        package = 'derive' if modname.startswith('derive/') else None       # (its relative imports)
        modname = os.path.basename(modname)
        spec = importlib.util.spec_from_file_location((package + '.' if package else '') + '_py_' + modname, path)
        m = importlib.util.module_from_spec(spec)
        m.__package__ = package
        saved = os.environ.get('DW_NATIVE'), sys.modules.pop('dwnative', None)
        os.environ['DW_NATIVE'] = '0'
        try:
            spec.loader.exec_module(m)
        finally:
            if saved[0] is None:
                os.environ.pop('DW_NATIVE')
            else:
                os.environ['DW_NATIVE'] = saved[0]
            if saved[1] is not None:
                sys.modules['dwnative'] = saved[1]
        if modname in ('mmd', 'dwmap', 'reach', 'mediancut', 'sound', 'texel', 'chibi'):
            globals()[modname + '_py'] = m
        for n in names:
            src[n] = getattr(m, n)
    return src


def same(a, b):
    if type(a) is not type(b):
        return False
    if isinstance(a, float):
        return struct.pack('<d', a) == struct.pack('<d', b) or (math.isnan(a) and math.isnan(b))
    if isinstance(a, (list, tuple)):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    if isinstance(a, dict):                     # the keys' order too (it is what json.dump writes)
        return list(a) == list(b) and all(same(a[k], b[k]) for k in a)
    return a == b


def run(f, args, kwargs):
    try:
        return 'ok', f(*args, **kwargs)
    except Exception as e:                      # noqa: BLE001 (compared by type)
        return 'raise', type(e)


# ---------------------------------------------------------------- random inputs
def rnd_float(r):
    k = r.randrange(8)
    if k == 0: return r.choice([0.0, -0.0, 1.0, -1.0, 0.5, 1e-300, 5e-324, float('inf'), -float('inf'), float('nan')])
    if k == 1: return r.randrange(-40000, 40000) * (2 * math.pi / 4096)
    if k == 2: return r.uniform(-1, 1) * 10 ** r.uniform(-15, 3)
    if k == 3: return r.uniform(-1e6, 1e6)
    if k == 4: return float(r.randrange(-4096, 4096))
    if k == 5: return r.uniform(-math.pi, math.pi)
    if k == 6: return r.uniform(-1e22, 1e22)
    return r.uniform(-1, 1)


def rnd_num(r, ints=0.3):
    if r.random() < ints:
        return r.choice([0, 1, -1, 4096, r.randrange(-5000, 5000), r.randrange(-1 << 60, 1 << 60), True])
    return rnd_float(r) if r.random() < 0.2 else r.uniform(-1.5, 1.5)


def rnd_matrix(r, n, ints):
    k = r.randrange(4)
    if k == 0:                                  # a rotation: the common case
        R = mmd_py.rot_matrix(r.randrange(-4096, 4096), r.randrange(-4096, 4096), r.randrange(-4096, 4096))
        if n == 4:
            return [row + [r.randrange(-300, 300)] for row in R] + [[0, 0, 0, 1]]
        return R
    if k == 1:
        return [[int(i == j) for j in range(n)] for i in range(n)]
    return [[rnd_num(r, ints) for _ in range(n)] for _ in range(n)]


def rnd_anim(r):
    """A random animation program: keys, finite and infinite loops, texture and sound instructions."""
    a = mmd.Anim()
    nb = r.randrange(2, 12)
    a.has_scale = r.random() < 0.3
    a.pose = [[r.randrange(-3000, 3000) for _ in range(9 if a.has_scale else 6)] for _ in range(nb - 1)]
    frame, ins = 1, []
    for _ in range(r.randrange(1, 30)):
        k = r.random()
        if k < 0.6:
            bones = []
            for b in r.sample(range(nb), r.randrange(1, nb)):
                chans = r.sample(mmd.CHANNELS, r.randrange(1, 4))
                bones.append(dict(bone=b, div=r.choice([1, 2, 3, 5, 7, 16, r.randrange(1, 300)]),
                                  vals={ch: r.randrange(-5000, 5000) for ch in chans}))
            ins.append(dict(op='key', frame=frame, bones=bones))
        elif k < 0.7:
            ins.append(dict(op='loop_start', count=r.choice([0, 1, 2, 3, 0xFF]), **({'raw': 0x1000 | 2} if r.random() < 0.2 else {})))
        elif k < 0.8:
            ins.append(dict(op='loop_end', frame=frame, jump=r.randrange(1, frame + 1)))
        elif k < 0.9:
            ins.append(dict(op='tex', frame=frame, src=(1, 2), size=(3, 4), dst=(5, 6)))
        else:
            ins.append(dict(op='sound', frame=frame, bank=4, note=r.randrange(60)))
        frame += r.choice([0, 1, 2, 5, 20])
    if r.random() < 0.8:
        ins.append(dict(op='end'))
    a.instrs = ins
    a.frame_count = frame + r.choice([0, 1, 10, -1])
    return a, nb


def random_cases(r, count):
    cases = {k: [] for k in ('rot_matrix', 'mat_mul', 'm3mul', 'matrix_euler', 'fit_segments', 'play')}
    for _ in range(max(1, count // 20)):
        a, nb = rnd_anim(r)
        cases['play'].append(((a, nb, r.choice([None, 0, 3, 0x23, 0x24]), r.choice([6000, 6000, 1, 0, 50])), {}))
    for _ in range(count):
        cases['rot_matrix'].append(((rnd_num(r, 0.6), rnd_num(r, 0.6), rnd_num(r, 0.6)), {}))
        cases['mat_mul'].append(((rnd_matrix(r, 4, 0.3), rnd_matrix(r, 4, 0.3)), {}))
        cases['m3mul'].append(((rnd_matrix(r, 3, 0.3), rnd_matrix(r, 3, 0.3)), {}))
        M = rnd_matrix(r, 3, 0.1)
        prev = r.choice([None, [r.uniform(-9000, 9000) for _ in range(3)], [r.randrange(-9000, 9000) for _ in range(3)]])
        hint = r.choice([None, None, r.uniform(-2048, 2048), r.randrange(-2048, 2048)])
        cases['matrix_euler'].append(((M, prev, hint), {}))
    for _ in range(max(1, count // 20)):
        n, nc = r.randrange(1, 200), r.randrange(1, 6)
        Vs = []
        for _c in range(nc):
            v, V, slope = r.randrange(-3000, 3000), [], r.randrange(-60, 60)
            for _i in range(n):
                V.append(v)
                if r.random() < 0.1:
                    slope = r.randrange(-60, 60)
                v += slope + r.choice([0, 0, 0, 1, -1])
            Vs.append(V)
        forced = [r.randrange(0, n + 2) for _ in range(r.randrange(0, 3))]
        cases['fit_segments'].append(((Vs, forced, r.choice([0, 0, 1, 2])), {}))
    return cases


ANIM_FIELDS = ('frame_count', 'has_scale', 'pose', 'instrs', 'tail')


def anim_cases(paths, r, count):
    """Anim._parse arguments: every animation of the given MMD files with its model's object count (and a few wrong
    ones), then `count` byte-mutated, cut or shifted copies of them as bytes, bytearray or memoryview."""
    real = []
    for path in paths:
        d = open(path, 'rb').read()
        if len(d) < 24 or struct.unpack_from('<I', d, 0)[0] != 8:
            continue
        off_anim, nobj = struct.unpack_from('<I', d, 4)[0], struct.unpack_from('<I', d, 16)[0]
        try:
            sec = mmd_py.AnimSection.parse(d, off_anim, len(d), None)
        except Exception:                       # noqa: BLE001 (not an MMD this test can split)
            continue
        bounds = sec.offsets + [len(d) - off_anim]
        for k, o in enumerate(sec.offsets):
            real.append((d, off_anim + o, off_anim + bounds[k + 1], nobj))
    cases = [(d, s, e, nb) for d, s, e, nobj in real for nb in (nobj, nobj - 1, nobj + 1, 1, 0)]
    for _ in range(count if real else 0):
        d, s, e, nb = r.choice(real)
        b = bytearray(d[s:e])
        for _m in range(r.choice([0, 1, 1, 2, 5, 20])):
            if b:
                b[r.randrange(len(b))] = r.choice([0, 0xFF, 0x10, 0x20, 0x30, 0x40, 0x50, 0x80, r.randrange(256)])
        cut = r.choice([len(b), len(b), r.randrange(len(b) + 1)])
        pre = bytes(r.randrange(256) for _ in range(r.choice([0, 0, 3, 8])))
        buf = r.choice([bytes, bytearray, lambda x: memoryview(bytes(x))])(pre + bytes(b[:cut]))
        end = r.choice([len(buf), len(buf), len(buf) - 1, r.randrange(len(buf) + 1)])
        nb = r.choice([nb, nb, nb + r.randrange(-2, 3), 2])
        cases.append((buf, len(pre) + r.choice([0, 0, 0, 1, -1 if pre else 0]), end, nb))
    cases += [(b'', 0, 0, 2), (b'\x00\x00', 0, 2, 1), (b'\x00\x80', 0, 2, 1), (b'\x00\x00', 0, 3, 1),
              (b'\x00\x00', -1, 2, 1), (b'\x00\x00\x00\x00', 0, 4, True), (b'\x00\x00', 0.0, 2, 1),
              (b'\x00\x00', 0, 2, 1 << 70), ('ab', 0, 2, 1), (None, 0, 0, 1)]
    return cases


def check_anims(paths, r, count, note):
    """mmd.Anim._parse and Anim.build (C) against the Python ones: fields, end position, built bytes or exception type"""
    total = bad = 0
    for d, s, e, nb in anim_cases(paths, r, count):
        x, y = run(mmd_py.Anim._parse, (d, s, e, nb), {}), run(mmd.Anim._parse, (d, s, e, nb), {})
        if x[0] == 'ok' and y[0] == 'ok':
            ok = same([getattr(x[1][0], f) for f in ANIM_FIELDS] + [x[1][1]],
                      [getattr(y[1][0], f) for f in ANIM_FIELDS] + [y[1][1]])
            if ok:
                ok = same(run(mmd_py.Anim.build, (x[1][0],), {}), run(mmd.Anim.build, (x[1][0],), {}))
        else:
            ok = x == y
        total += 1
        if not ok:
            bad += 1
            if bad <= 10:
                print('DIFF anim', repr(bytes(d[s:e]) if isinstance(d, (bytes, bytearray)) else d)[:200], s, e, nb)
    for _ in range(count):                      # programs nobody parsed: odd frames, counts, raw loop words, values
        a, nb = rnd_anim(r)
        if r.random() < 0.1:
            a.instrs[r.randrange(len(a.instrs))]['op'] = 'other'
        if r.random() < 0.05:
            a.tail = b'\x01\x02'
        if r.random() < 0.05:
            a.pose = [tuple(row) for row in a.pose]
        if r.random() < 0.05:
            a.instrs[0]['frame'] = 1 << 20
        total += 1
        if not same(run(mmd_py.Anim.build, (a,), {}), run(mmd.Anim.build, (a,), {})):
            bad += 1
            if bad <= 10:
                print('DIFF anim build', repr(a.instrs)[:200])
    print(f'anim parse/build ({note}): {total} cases, {bad} differ')
    return total, bad


def rnd_colour(r):
    k = r.randrange(20)
    if k == 0:
        return tuple(r.choice([0, 255, 256, -1, 1.0, 127.5, True, 1 << 70, 24, 23]) for _ in range(3))
    if k == 1:
        return tuple(r.choice([0, 255]) for _ in range(3))
    return tuple(r.randrange(256) for _ in range(3))


def check_requant(paths, r, count):
    """dwmap.Requant and RequantTimes (C searches) against the Python ones: real backgrounds' day CLUTs and time-of-day
    models, random colours, random palettes full of ties, models that round on halves"""
    total = bad = 0

    def cmp(note, x, y, colours):
        nonlocal total, bad
        for c in colours:
            total += 1
            u, w = run(x, c, {}), run(y, c, {})
            if u != w:
                bad += 1
                if bad <= 10:
                    print('DIFF', note, c, u, w)

    seen = set()
    for path in paths:
        d = open(path, 'rb').read()
        if d in seen:
            continue
        seen.add(d)
        try:
            t, tp = dwmap.TfsFile(d), dwmap_py.TfsFile(d)
        except Exception:                       # noqa: BLE001
            continue
        cols = [rnd_colour(r) for _ in range(count)]
        cmp(path, dwmap_py.Requant(tp.palette_rgb(0), tp.cluts[0]), dwmap.Requant(t.palette_rgb(0), t.cluts[0]), cols)
        if len(t.cluts) > 1:
            x, y = dwmap_py.RequantTimes(tp), dwmap.RequantTimes(t)
            cmp(path + ' times', x, y, cols)
            if r.random() < 0.3:                # models with ints, halves, extremes; skip changed after construction
                lm = [tuple(r.choice([1.0, 0.5, 0.25, 1, 2, r.uniform(0, 2), 1.5, 1e308, 0.0]) for _ in range(4)) for _ in x._lm]
                x._lm, y._lm, x.cache, y.cache = list(lm), list(lm), {}, {}
                cmp(path + ' lm', x, y, cols[:count // 4])
    for _ in range(max(1, count // 10)):        # palettes with many equal and near colours: ties to the lowest index
        n = r.randrange(0, 40)
        pal = [tuple(r.choice([0, 8, 16, 255, r.randrange(256)]) for _ in range(3)) for _ in range(n)]
        raw = [r.choice([0, 1]) for _ in range(n)] or None
        x, y = dwmap_py.Requant(pal, raw), dwmap.Requant(pal, raw)
        if r.random() < 0.3:
            sk = set(r.sample(range(max(n, 1)), r.randrange(0, max(n, 1))))
            x.skip, y.skip = set(sk), set(sk)
        cmp('random palette', x, y, [rnd_colour(r) for _ in range(50)])
    print(f'requant: {len(seen)} backgrounds, {total} colours, {bad} differ')
    return total, bad


def check_reach(paths, r, count):
    """maps/reach.py reach() (its _flood in C) against the Python one: the same points in the same set order, on real
    maps with their own arrivals, random starts, footprints, radii and steps"""
    total = bad = 0
    maps = []
    for path in paths:
        try:
            maps.append((path, dwmap.MapFile(open(path, 'rb').read())))
        except Exception:                       # noqa: BLE001
            continue
    for k in range(count):
        path, m = maps[k % len(maps)] if k < len(maps) else r.choice(maps)
        kw = {}
        if k >= len(maps):
            kw['starts'] = [r.choice([(r.randrange(-5200, 5200), r.randrange(-5200, 5200)),
                                      (r.uniform(-5000, 5000), r.uniform(-5000, 5000)), (0, 0)])
                            for _ in range(r.randrange(0, 4))] or None
            kw['r'] = r.choice([100, 100, 57, 0, 250, -3])
            kw['step'] = r.choice([10, 10, 7, 25, 100])
            kw['seed_policy'] = r.choice(['used_free_arrivals', 'spawn_coordinates'])
            if r.random() < 0.4:
                kw['footprints'] = [(r.randrange(-3000, 3000), r.randrange(-3000, 3000), r.choice([0, 50, 120]))
                                    for _ in range(r.randrange(1, 5))]
                if r.random() < 0.2:
                    kw['footprints'].append((1.5, 0, 50))
        total += 1
        x, y = run(reach_py.reach, (m,), kw), run(reach.reach, (m,), kw)
        same_ = (x[0] == y[0] == 'ok' and list(x[1]) == list(y[1])) or (x[0] == y[0] == 'raise' and x == y)
        if not same_:
            bad += 1
            if bad <= 10:
                print('DIFF reach', path, kw, x[0], y[0], len(x[1]) if x[0] == 'ok' else x, len(y[1]) if y[0] == 'ok' else y)
    print(f'reach: {len(maps)} maps, {total} floods, {bad} differ')
    return total, bad


class _M:
    def __init__(self, t):
        self.type = t


def rnd_pose(r, nb):
    k = r.random()
    def val(i):
        if k < 0.6:
            return r.randrange(2000, 6000) if i < 3 else r.randrange(-4096, 4096) if i < 6 else r.randrange(-500, 500)
        return r.choice([r.randrange(-40000, 40000), rnd_float(r), r.uniform(-5000, 5000), 0, 4096, 1 << 50])
    return [[val(i) for i in range(9)] for _ in range(nb)]


def check_encode(paths, r, count):
    """mmd's _motion_ids, _repeat_runs, _moving (in C) against Python on odd inputs, and encode_anim/find_repeats on
    samples played from real animations and from random ones"""
    total = bad = 0
    def diff(note, x, y):
        nonlocal total, bad
        total += 1
        if not same(x, y):
            bad += 1
            if bad <= 10:
                print('DIFF', note, repr(x)[:200], repr(y)[:200])
    big = [0, 1, -1, 2**61, -2**61, 2**62, 2**63, -2**64, 2**100]
    def val():
        c = r.random()
        return (r.choice(big) if c < 0.03 else r.choice([1.0, 0.5, True, None]) if c < 0.04 else r.randrange(-3, 4))
    for k in range(count):
        nb, n = r.randrange(0, 5), r.randrange(0, 12)
        smp = [[[val() for _ in range(r.choice([9, 9, 9, 6, 10]))] for _ in range(nb + r.choice([0, 0, 0, -1, 1]) * (nb > 0))]
               for _ in range(n + 1)]
        if r.random() < 0.05 and smp:
            smp[r.randrange(len(smp))] = tuple(smp[0])
        nn = n + r.choice([0, 0, 0, -1, 1, -5])
        diff('motion_ids', run(mmd_py._motion_ids, (smp, nn), {}), run(mmd._motion_ids, (smp, nn), {}))
        if nb:
            b = r.randrange(nb + 1)
            diff('moving', run(mmd_py._moving, (smp, b, nn), {}), run(mmd._moving, (smp, b, nn), {}))
        tl = [r.randrange(3) for _ in range(r.randrange(0, 40))]
        if r.random() < 0.05:
            tl.append(None)
        args = (tl, len(tl) + r.choice([0, 0, 0, -1, 1, -50]), r.choice([1, 2, 5, 512, 0, -1]))
        diff('repeat_runs', run(mmd_py._repeat_runs, args, {}), run(mmd._repeat_runs, args, {}))
    e = mmd.exe()
    anims = []
    for path in paths:
        try:
            stem = os.path.splitext(os.path.basename(path))[0]
            nb = e.bone_count[int(stem) if stem.isdigit() else e.type_of(path)]
            anims += [(nb, a) for a in mmd_py.MMD.parse(open(path, 'rb').read(), nb).anims.anims]
        except (Exception, SystemExit):         # noqa: BLE001
            continue
    import copy
    for k in range(max(1, count // 20)):
        if anims and k < 2 * len(anims) and k % 2 == 0:
            nb, a = anims[k // 2] if k // 2 < len(anims) else r.choice(anims)
        else:
            a, nb = rnd_anim(r)
        x = mmd_py.AnimPlayer(a, nb, None)
        smp, events = [], []
        for tick in range(r.choice([40, 200])):
            try:
                more = x.tick()
            except Exception:                   # noqa: BLE001
                break
            smp.append(copy.deepcopy(x.pose))
            if not more:
                break
        if len(smp) < 2:
            continue
        diff('find_repeats', run(mmd_py.find_repeats, (smp,), {}), run(mmd.find_repeats, (smp,), {}))
        ls = r.choice([None, 0, len(smp) // 2])
        u, w = run(mmd_py.encode_anim, (smp, nb, ls), {}), run(mmd.encode_anim, (smp, nb, ls), {})
        diff('encode_anim', u if u[0] != 'ok' else run(u[1].build, (), {}), w if w[0] != 'ok' else run(w[1].build, (), {}))
    print(f'encode: {len(anims)} real animations, {total} checks, {bad} differ')
    return total, bad


def check_players(paths, r, count):
    """mmd.AnimPlayer (its momentum in C) tick by tick against the Python one, and bone_matrices on the poses it makes
    and on random ones, real skeletons and random ones, with and without crmath"""
    total = bad = 0
    def diff(note, x, y):
        nonlocal total, bad
        total += 1
        if not same(x, y):
            bad += 1
            if bad <= 10:
                print('DIFF', note, repr(x)[:200], repr(y)[:200])
    e = mmd.exe()
    anims = []
    for path in paths:
        try:
            stem = os.path.splitext(os.path.basename(path))[0]
            t = int(stem) if stem.isdigit() else e.type_of(path)        # (a build's models are named by type)
            nb = e.bone_count[t]
            mp = mmd_py.MMD.parse(open(path, 'rb').read(), nb)
        except (Exception, SystemExit):         # noqa: BLE001 (type_of exits on a name the executable lacks)
            continue
        anims += [(t, nb, a) for a in mp.anims.anims]
    if anims:
        for k in range(count):
            t, nb, a = anims[k] if k < len(anims) else r.choice(anims)
            if k >= len(anims):
                a, nb = rnd_anim(r)
                t = None
            slot = r.choice([None, 0x23, 3])
            x, y = mmd_py.AnimPlayer(a, nb, slot), mmd.AnimPlayer(a, nb, slot)
            for tick in range(r.choice([60, 300])):
                u, w = run(x.tick, (), {}), run(y.tick, (), {})
                diff('tick', [u, x.pose, x.mom, x.base, x.root, x.frames[-3:], x.jumps, len(x.events), x.ip],
                     [w, y.pose, y.mom, y.base, y.root, y.frames[-3:], y.jumps, len(y.events), y.ip])
                if t is not None and tick % 7 == 0:
                    diff('bone_matrices', run(mmd_py.bone_matrices, (_M(t), x.pose), {}), run(mmd.bone_matrices, (_M(t), y.pose), {}))
                if u[0] != 'ok' or not u[1]:
                    break
    types = [t for t in range(len(e.skeleton)) if e.skeleton[t]]
    real_exe = mmd_py.exe, mmd.exe
    try:
        for k in range(count):
            if k % 3 == 0:                      # a random skeleton: parents before, after, missing, out of range
                nb = r.randrange(1, 30)
                skel = [(r.randrange(-1, 3), r.choice([-1, -1, r.randrange(-1, nb), r.randrange(-1, nb + 2)])) for _ in range(nb)]

                class E:
                    skeleton = {'x': skel}
                mmd_py.exe = mmd.exe = (lambda E=E: E)
                t = 'x'
            else:
                mmd_py.exe, mmd.exe = real_exe
                t = r.choice(types)
                nb = len(e.skeleton[t])
            pose = rnd_pose(r, nb + r.choice([0, 0, 0, -1]))
            for installed in (True, False):
                if installed:
                    crmath.install()
                try:
                    diff('bone_matrices random', run(mmd_py.bone_matrices, (_M(t), pose), {}), run(mmd.bone_matrices, (_M(t), pose), {}))
                finally:
                    crmath.uninstall()
    finally:
        mmd_py.exe, mmd.exe = real_exe
    print(f'players and bone matrices: {len(anims)} real animations, {total} checks, {bad} differ')
    return total, bad


def _hash_twins(r, k):
    """k pairs of different colours with the same Pillow PIXEL_HASH (one table entry in Quant.c)"""
    seen, out = {}, []
    while len(out) < k:
        c = (r.randrange(256), r.randrange(256), r.randrange(256))
        h = mediancut_py._hash(*c)
        if h in seen and seen[h] != c:
            out.append((seen[h], c))
        seen[h] = c
    return out


def check_png(pngs, r, count):
    """dwmap.png_read (rows unfiltered in C) against the Python one on real pictures, and _png_unfilter on random data"""
    total = bad = 0
    def diff(note, x, y):
        nonlocal total, bad
        total += 1
        if not same(x, y):
            bad += 1
            if bad <= 10:
                print('DIFF', note, repr(x)[:150], repr(y)[:150])
    for path in pngs:
        for alpha in (False, True):
            diff(path, run(dwmap_py.png_read, (path, alpha), {}), run(dwmap.png_read, (path, alpha), {}))
    for _ in range(count):
        h, bpp = r.randrange(0, 6), r.choice([1, 2, 3, 4, 6, 8])
        stride = r.choice([0, 1, 2, 3, bpp, bpp * r.randrange(1, 9), r.randrange(0, 40)])
        raw = bytearray(r.randrange(256) for _ in range(h * (stride + 1) + r.choice([0, 0, 0, 3, -1, -stride - 1])))
        for y in range(h):
            if y * (stride + 1) < len(raw):
                raw[y * (stride + 1)] = r.choice([0, 1, 2, 3, 4, 4, 5, 255])
        buf = r.choice([bytes, bytearray, memoryview])(bytes(raw))
        args = (buf, h, stride, r.choice([bpp, bpp, 0, -1]) if r.random() < 0.05 else bpp)
        diff('unfilter', run(dwmap_py._png_unfilter, args, {}), run(dwmap._png_unfilter, args, {}))
    print(f'png: {len(pngs)} pictures, {total} reads, {bad} differ')
    return total, bad


def check_import(maps, pngs, r, count):
    """dwmap._import_rows (C) against Python: real backgrounds retouched pixel by pixel against their own palette and
    their original indices, real pictures against real and random palettes, and small odd rows"""
    total = bad = 0
    def diff(note, args):
        nonlocal total, bad
        total += 1
        x, y = run(dwmap_py._import_rows, args, {}), run(dwmap._import_rows, args, {})
        if not same(x, y):
            bad += 1
            if bad <= 10:
                print('DIFF', note, repr(x)[:150], repr(y)[:150])
    def rnd_pal(k):
        return [tuple(r.randrange(256) for _ in range(3)) for _ in range(k)]
    pals = []
    for path in maps:
        tp = path[:-4] + '.TFS'
        try:
            m, t = dwmap_py.MapFile(open(path, 'rb').read()), dwmap_py.TfsFile(open(tp, 'rb').read())
            W, H, orig = t.image_indices(m)
            target = t.palette_rgb(0)
        except Exception:                       # noqa: BLE001
            continue
        pals.append(target)
        rows = [bytearray(b for v in o for b in target[v]) for o in orig]
        for y in r.sample(range(H), min(H, 12)):
            for _ in range(r.choice([1, 5, 50])):
                x = r.randrange(W)
                rows[y][3 * x:3 * x + 3] = bytes(r.randrange(256) for _ in range(3))
        diff(path + ' pref', (rows, 'RGB', None, W, H, orig, target))
        diff(path + ' plain', (rows, 'RGB', None, W, H, None, target))
        diff(path + ' P', ([bytes(o) for o in orig], 'P', rnd_pal(len(target)), W, H, orig, target))
        diff(path + ' same P', ([bytes(o) for o in orig], 'P', list(target), W, H, orig, target))
    for path in pngs:
        try:
            w, h, mode, rows, pal = dwmap_py.png_read(path)
        except Exception:                       # noqa: BLE001
            continue
        for target in ([(0, 0, 0)] + rnd_pal(255), r.choice(pals) if pals else rnd_pal(16), rnd_pal(r.randrange(1, 40))):
            diff(path, (rows, mode, pal, w, h, None, target))
    for _ in range(count):
        W, H, nt = r.randrange(0, 7), r.randrange(0, 4), r.choice([1, 2, 3, 16, 256, 257, 0])
        target = rnd_pal(nt) if r.random() < 0.7 else [tuple(r.choice([0, 1, 255]) for _ in range(3)) for _ in range(nt)]
        if target and r.random() < 0.05:
            target[r.randrange(nt)] = r.choice([(1, 2), (1, 2, 256), [1, 2, 3], (1.0, 2, 3), (True, 2, 3)])
        mode = r.choice(['RGB', 'RGB', 'P', 'P', 'RGBA'])
        pal = r.choice([None, rnd_pal(r.randrange(0, 5)), list(target), list(target[:2])]) if mode == 'P' else None
        if mode == 'P':
            np = min(len(pal), 255) if pal else 1
            rows = [bytes(r.randrange(np + (r.random() < 0.05)) for _ in range(W + r.choice([0, 0, 1, -1]))) for _ in range(H)]
        else:
            rows = [r.choice([bytes, bytearray])(r.choice([0, 1, 255, 7]) if r.random() < 0.5 else r.randrange(256)
                                                 for _ in range(3 * W + r.choice([0, 0, 0, 3, -1]))) for _ in range(H)]
        pref = None
        if r.random() < 0.5 and nt:
            pref = [r.choice([bytes, bytearray, list] if nt <= 255 else [list])(r.randrange(nt + (r.random() < 0.03)) for _ in range(W + r.choice([0, 0, 0, 1])))
                    for _ in range(H + r.choice([0, 0, -1]))]
            for y, o in enumerate(pref):          # (pixels that are the original's)
                if y < len(rows) and mode == 'RGB' and r.random() < 0.7:
                    rw = bytearray(rows[y])
                    for x, v in enumerate(o):
                        if 3 * x + 3 <= len(rw) and v < nt and len(target[v]) == 3 and r.random() < 0.6:
                            try:
                                rw[3 * x:3 * x + 3] = bytes(target[v])
                            except (TypeError, ValueError):
                                pass
                    rows[y] = type(rows[y])(rw)
        diff('random', (rows, mode, pal, W, H, pref, target))
    print(f'import rows: {len(maps)} maps, {len(pngs)} pictures, {total} cases, {bad} differ')
    return total, bad


def check_adpcm(banks, wavs, r, count):
    """sound.adpcm_encode (its blocks in C) against Python on sound decoded from real banks and WAVs, and _adpcm_block on
    random blocks: loud, quiet, clipped, odd lengths and values"""
    total = bad = 0
    def diff(note, f, g, args):
        nonlocal total, bad
        total += 1
        x, y = run(f, args, {}), run(g, args, {})
        if not same(x, y):
            bad += 1
            if bad <= 10:
                print('DIFF', note, repr(x)[:150], repr(y)[:150])
    pcms = []
    for path in banks:
        d = open(path, 'rb').read()
        for _ in range(8):
            a = r.randrange(0, max(1, len(d) // 16)) * 16
            pcms.append(sound_py.adpcm_decode(d[a:a + 16 * r.choice([4, 40, 400])]))
    for path in wavs:
        try:
            pcms.append(sound_py.read_wav(path)[0])
        except Exception:                       # noqa: BLE001
            pass
    for pcm in pcms:
        for loop in (None, len(pcm) // 3):
            diff('encode', sound_py.adpcm_encode, sound.adpcm_encode, (pcm, loop))
    for _ in range(count):
        L = r.choice([28, 28, 28, 0, 1, 27, 29, 64, 65])
        k = r.randrange(5)
        if k == 0: blk = [r.randrange(-32768, 32768) for _ in range(L)]
        elif k == 1: blk = [r.randrange(-40, 40) for _ in range(L)]
        elif k == 2: blk = [r.choice([-32768, 32767, 0]) for _ in range(L)]
        elif k == 3:
            f, a = r.uniform(0.001, 0.5), r.choice([100, 3000, 32767])
            blk = [int(a * math.sin(i * f)) for i in range(L)]
        else: blk = [r.choice([0, 1, -1, 2**24, -2**24, 2**24 - 1, 2**40, True, 0.5]) for _ in range(L)]
        s1, s2 = (r.randrange(-32768, 32768), r.randrange(-32768, 32768)) if r.random() < 0.8 else (r.choice([0, 2**30, None]), 0)
        diff('block', sound_py._adpcm_block, sound._adpcm_block, (blk, s1, s2))
    print(f'adpcm: {len(pcms)} sounds, {total} cases, {bad} differ')
    return total, bad


def check_texel(r, count):
    """texel._footprint (C) against Python: triangles and quads of texel ints, of floats, slivers, points, odd ones"""
    total = bad = 0
    py = texel_py._footprint.__wrapped__
    for _ in range(count):
        k = r.randrange(6)
        def pt():
            if k == 0: return (r.randrange(256), r.randrange(256))
            if k == 1: return (r.randrange(-3, 4), r.randrange(-3, 4))
            if k == 2: return (r.uniform(0, 256), r.uniform(0, 256))
            if k == 3: return (r.randrange(64) + r.choice([0, .5, .999, 1e-9, -1e-9]), r.randrange(64) * 1.0)
            if k == 4: return tuple(r.choice([0, 1, 255, 0.5, -0.0, float('inf'), float('nan'), True, None, 2**60, -2**70])
                                    for _ in range(2))
            return (r.randrange(-40, 40) + r.random(), r.randrange(-40, 40))
        n = r.choice([3, 4, 4, 3, 5, 2, 1])
        uvs = tuple(pt() for _ in range(n))
        if _ < 2:                                       # (at the 2**20 bound, a single row: the C hands it back)
            uvs = ((0, 0), (2**20 - 1 + _, 0), (5, 0.5))
        if r.random() < 0.1 and n >= 3:                 # a sliver: three points on a line
            a, b = uvs[0], uvs[1]
            uvs = (a, b, a) + uvs[3:]
        x, y = run(py, (uvs,), {}), run(texel._footprint, (uvs,), {})
        total += 1
        if not same(x, y):
            bad += 1
            if bad <= 10:
                print('DIFF footprint', uvs, repr(x)[:150], repr(y)[:150])
    print(f'texel footprints: {total} cases, {bad} differ')
    return total, bad


def check_lows(r, count):
    """chibi._lows (C) against Python on the bone matrices of real skeletons in random poses, and odd inputs"""
    total = bad = 0
    e = mmd.exe()
    types = [t for t in range(len(e.skeleton)) if e.skeleton[t]]
    for k in range(count):
        t = r.choice(types)
        nb = len(e.skeleton[t])
        mats = run(mmd_py.bone_matrices, (_M(t), rnd_pose(r, nb)), {})
        if mats[0] != 'ok':
            continue
        mats = mats[1]
        verts = {}
        for b in r.sample(range(nb), r.randrange(0, nb + 1)):
            kind = r.randrange(4)
            verts[b] = [tuple(r.randrange(-300, 300) if kind < 2 else r.uniform(-300, 300) if kind == 2
                              else r.choice([0, 1.5, 2**53, -2**60, 7]) for _ in range(3)) for _ in range(r.choice([1, 3, 20]))]
        if r.random() < 0.05:
            verts[r.choice([-1, nb, 'x', 0])] = [(1, 2, 3)]
        if r.random() < 0.05 and verts:
            verts[next(iter(verts))] = r.choice([[], [(1, 2)], [[1, 2, 3]], ((1, 2, 3),)])
        x, y = run(chibi_py._lows, (mats, verts), {}), run(chibi._lows, (mats, verts), {})
        total += 1
        if not same(x, y):
            bad += 1
            if bad <= 10:
                print('DIFF lows', repr(x)[:150], repr(y)[:150])
    print(f'chibi lows: {total} cases, {bad} differ')
    return total, bad


def check_mediancut(pngs, r, count):
    """mediancut.quantize (C) against the Python one: real pictures, gradients, few colours, hash twins, odd arguments"""
    total = bad = 0

    def check(px, colors):
        nonlocal total, bad
        total += 1
        x, y = run(mediancut_py.quantize, (px, colors), {}), run(mediancut.quantize, (px, colors), {})
        if not same(x, y):
            bad += 1
            if bad <= 10:
                print('DIFF mediancut', len(px), colors, repr(x)[:150], repr(y)[:150])
    for path in pngs:                           # (one at a time: a picture's pixels as tuples take a lot of memory)
        try:
            w, h, mode, rows, pal = dwmap.png_read(path)
        except Exception:                       # noqa: BLE001
            continue
        if mode == 'P':
            px = [tuple(pal[i][:3]) for row in rows for i in row]
        else:
            px = [tuple(row[3 * x:3 * x + 3]) for row in rows for x in range(w)]
        if 0 < len(px) <= 300000:
            check(px, 255)
    twins = _hash_twins(r, 20)
    for _ in range(count):
        n = r.choice([1, 2, 3, 50, 400, 5000, 40000])
        k = r.randrange(6)
        if k == 0:
            px = [(r.randrange(256), r.randrange(256), r.randrange(256)) for _ in range(n)]
        elif k == 1:
            base = [(r.randrange(256), r.randrange(256), r.randrange(256)) for _ in range(r.randrange(1, 12))]
            px = [r.choice(base) for _ in range(n)]
        elif k == 2:
            px = [(i % 256, (i // 7) % 256, (i * 3) % 256) for i in range(n)]
        elif k == 3:
            px = [r.choice(r.choice(twins)) for _ in range(n)]
        elif k == 4:
            px = [(v, v, v) for v in (r.randrange(256) for _ in range(n))]
        else:
            px = [[r.randrange(256), r.randrange(256), r.randrange(256)] for _ in range(n)]
            if r.random() < 0.2:
                px[0] = (1, 2, 3)
        colors = r.choice([255, 255, 2, 1, 16, 256, 0, -1, 901, 255.0, True])
        check(px, colors)
    for px, colors in [([], 255), ([(1, 2, 3)], 255), ([(1, 2, 300)], 4), ([(1, 2)], 4), ([(1, 2, 3, 4)], 4),
              ([(1.0, 2, 3)], 4), ([(True, 2, 3)], 4), (((1, 2, 3), (4, 5, 6)), 2)]:
        check(px, colors)
    print(f'mediancut: {len(pngs)} pictures, {total} cases, {bad} differ')
    return total, bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--inputs', action='append', default=[])
    ap.add_argument('--crmath', action='append', default=[])
    ap.add_argument('--random', type=int, default=20000)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--mmd', action='append', default=[], help='a directory whose *.MMD animations are parsed too')
    ap.add_argument('--tfs', action='append', default=[], help='a directory whose *.TFS backgrounds are requantized to')
    ap.add_argument('--maps', action='append', default=[], help='a directory whose *.MAP files are flooded (maps/reach.py)')
    ap.add_argument('--png', action='append', default=[], help='a directory whose *.png pictures are quantized (mediancut)')
    ap.add_argument('--sound', action='append', default=[], help='a directory whose sound banks (*.VHB, *.VB) and *.wav '
                    'sounds are encoded to ADPCM')
    ap.add_argument('--sum312', action='store_true',
                    help='a module built with --extra -DDW_SUM_312, against tools/derive/pysum.py as the builtin sum '
                         '(the 3.12/3.13 sum the desktop patcher\'s Python has, on this 3.14)')
    a = ap.parse_args()
    if a.sum312:
        import builtins
        from tools.derive import pysum
        assert N.SUM_VERSION == 312, 'build the module with --extra -DDW_SUM_312'
        builtins.sum = pysum.sum
    elif N.SUM_VERSION != (314 if sys.version_info >= (3, 14) else 312):
        sys.exit('this module follows another Python\'s sum(): use --sum312')
    py = py_functions()
    c = {n: getattr(N, n) for n in py}
    bad = total = 0
    before = N.fallbacks()

    def check(name, f, g, args, kwargs):
        nonlocal bad, total
        total += 1
        x, y = run(f, args, kwargs), run(g, args, kwargs)
        if not same(x, y):
            bad += 1
            if bad <= 20:
                print('DIFF', name, repr(args)[:300], '->', repr(x)[:200], 'vs', repr(y)[:200])

    # crmath: C against the Python functions (uncached), on recorded and random arguments
    r = random.Random(a.seed)
    trig = {'sin': [], 'cos': [], 'atan': [], 'atan2': []}
    for p in a.crmath:
        for name, xs in pickle.load(open(p, 'rb')).items():
            if name in trig:
                trig[name] += xs
    specials = [0.0, -0.0, float('inf'), -float('inf'), float('nan'), 5e-324, -5e-324, 1e300, -1e300, 1.0, -1.0]
    for name in ('sin', 'cos', 'atan'):
        trig[name] += [(x,) for x in specials] + [(rnd_float(r),) for _ in range(a.random)] + [(3,), (-7,)]
    trig['atan2'] += [(y, x) for y in specials for x in specials]
    trig['atan2'] += [(rnd_float(r), rnd_float(r)) for _ in range(a.random)] + [(0, 1), (1, 0), (-1, -0.0)]
    for name, xs in trig.items():
        f, g = crmath.PYTHON[name], getattr(N, name)
        f = getattr(f, '__wrapped__', f)
        n0 = total
        for args in xs:
            check(name, f, g, args, {})
        print(f'{name}: {total - n0} arguments')

    # the replaced functions, with crmath installed (as the build) and with math's own sin, cos, atan2
    cases = random_cases(r, a.random)
    for p in a.inputs:
        for name, items in pickle.load(open(p, 'rb')).items():
            cases.setdefault(name, []).extend(items)
    for installed in (True, False):
        if installed:
            crmath.install()
        try:
            for name, items in cases.items():
                if not installed and name not in ('rot_matrix', 'matrix_euler'):
                    continue
                n0 = total
                for args, kwargs in items:
                    check(name, py[name], c[name], args, kwargs)
                print(f'{name} ({"crmath" if installed else "math"}): {total - n0} calls')
        finally:
            crmath.uninstall()
    mmds = sorted(os.path.join(dp, f) for top in a.mmd for dp, _, fs in os.walk(top) for f in fs
                  if f.upper().endswith('.MMD'))
    t, b = check_anims(mmds, r, a.random, f'{len(mmds)} MMD files')
    total += t
    bad += b
    crmath.install()
    try:
        t, b = check_players(mmds, r, max(1, a.random // 20))
    finally:
        crmath.uninstall()
    total += t
    bad += b
    crmath.install()
    try:
        t, b = check_encode(mmds, r, max(1, a.random // 10))
    finally:
        crmath.uninstall()
    total += t
    bad += b
    tfs = sorted(os.path.join(dp, f) for top in a.tfs for dp, _, fs in os.walk(top) for f in fs
                 if f.upper().endswith('.TFS'))
    t, b = check_requant(tfs, r, max(1, a.random // 100))
    total += t
    bad += b
    pngs = sorted(os.path.join(dp, f) for top in a.png for dp, _, fs in os.walk(top) for f in fs if f.endswith('.png'))
    t, b = check_png(pngs, r, a.random)
    total += t
    bad += b
    t, b = check_mediancut(pngs, r, max(1, a.random // 200))
    total += t
    bad += b
    maps = sorted(os.path.join(dp, f) for top in a.maps for dp, _, fs in os.walk(top) for f in fs
                  if f.upper().endswith('.MAP'))
    if maps:
        t, b = check_reach(maps, r, max(len(maps), a.random // 20))
        total += t
        bad += b
    for t, b in (check_import(maps[::max(1, len(maps) // 60)], pngs[::max(1, len(pngs) // 60)], r, max(1, a.random // 10)),
                 check_adpcm([os.path.join(dp, f) for top in a.sound for dp, _, fs in os.walk(top) for f in sorted(fs)
                              if f.upper().endswith(('.VHB', '.VB'))],
                             [os.path.join(dp, f) for top in a.sound for dp, _, fs in os.walk(top) for f in sorted(fs)
                              if f.lower().endswith('.wav')], r, a.random),
                 check_texel(r, max(1, a.random // 20)),
                 check_lows(r, max(1, a.random))):
        total += t
        bad += b
    print(f'{total} checks, {bad} differ; {N.fallbacks() - before} calls handed to Python')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
