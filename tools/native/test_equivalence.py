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

def py_functions():
    import importlib
    src = {}
    for modname, names in (('mmd', ('rot_matrix', 'mat_mul', 'matrix_euler', 'fit_segments')), ('retarget', ('m3mul', 'play'))):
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
        if modname == 'mmd':
            globals()['mmd_py'] = m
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--inputs', action='append', default=[])
    ap.add_argument('--crmath', action='append', default=[])
    ap.add_argument('--random', type=int, default=20000)
    ap.add_argument('--seed', type=int, default=1)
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
    print(f'{total} checks, {bad} differ; {N.fallbacks() - before} calls handed to Python')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
