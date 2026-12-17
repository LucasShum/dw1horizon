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

def py_functions():
    import importlib
    src = {}
    for modname, names in (('mmd', ('rot_matrix', 'mat_mul', 'matrix_euler', 'fit_segments')), ('retarget', ('m3mul', 'play')),
                           ('dwmap', ())):
        # the Python definitions: reload the module source with DW_NATIVE=0 into a private namespace
        path = os.path.join(TOOLS, modname + '.py')
        spec = importlib.util.spec_from_file_location('_py_' + modname, path)
        m = importlib.util.module_from_spec(spec)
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
        if modname in ('mmd', 'dwmap'):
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--inputs', action='append', default=[])
    ap.add_argument('--crmath', action='append', default=[])
    ap.add_argument('--random', type=int, default=20000)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--mmd', action='append', default=[], help='a directory whose *.MMD animations are parsed too')
    ap.add_argument('--tfs', action='append', default=[], help='a directory whose *.TFS backgrounds are requantized to')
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
    tfs = sorted(os.path.join(dp, f) for top in a.tfs for dp, _, fs in os.walk(top) for f in fs
                 if f.upper().endswith('.TFS'))
    t, b = check_requant(tfs, r, max(1, a.random // 100))
    total += t
    bad += b
    print(f'{total} checks, {bad} differ; {N.fallbacks() - before} calls handed to Python')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
