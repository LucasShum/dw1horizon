"""Correctly rounded sin, cos, tan, atan, atan2, asin and acos: the same double on every machine.

The C library's sin, cos, atan2 ... (which Python's math module calls) are accurate to about one unit in the last place,
but each library rounds differently: glibc (CPython on Linux) and musl (Pyodide, the browser's Python) give another
last bit for ~3% of the arguments our model scripts use. A model script turns those angles into integer keyframes, and
one flipped rounding is a different MMD (MUGP.MMD came out 20 bytes longer in Pyodide; 24 species portraits of
DIGI.DAT differed). These functions return the double nearest the exact value (as mpmath at 200 bits would), so the
bytes no longer depend on the library. On the build's arguments glibc gave the correctly rounded value but for ~0.1%,
and none of those changed a byte of the everything disc (tools/derive/README.md).

How: the argument is an exact rational; the value is computed with Python integers in fixed point (P fraction bits,
P chosen from the library's own result so that ~32 bits beyond a double's are kept), with an error bound of a few
units; if both ends of the bound round to the same double that double is the answer (int / int is correctly rounded
in CPython), else P grows. Zeros, infinities and NaN go to the C library (those results are exact everywhere).
Results are cached (the scripts call sin and cos millions of times on ~10 000 angles).

  install()    replaces math.sin, cos, tan, atan, atan2, asin, acos with these (tools/derive does it around every
               step: every derived byte is made with them); uninstall() puts the library's back.
Standard library only.
"""
import functools
import math

_LIB = {n: getattr(math, n) for n in ('sin', 'cos', 'tan', 'atan', 'atan2', 'asin', 'acos')}
GUARD = 32             # bits kept beyond the result's own 53 (a rounding boundary closer than SLACK just grows P)
SLACK = 1 << 12        # the error bound, in units of 2^-P (the true error is a few units)


# ---------------------------------------------------------------- fixed-point pieces (integers scaled by 2^P)
@functools.lru_cache(maxsize=None)
def _pi(p):
    """pi * 2^p (floor, error < 1): Machin's formula with 32 guard bits."""
    q = p + 32
    def atan_inv(n):                     # atan(1/n) * 2^q
        s = t = (1 << q) // n
        n2, k, sign = n * n, 1, -1
        while t:
            t //= n2
            k += 2
            s += sign * (t // k)
            sign = -sign
        return s
    return (16 * atan_inv(5) - 4 * atan_inv(239)) >> 32


def _sincos_taylor(r, p):
    """(sin r, cos r) * 2^p for r = R / 2^p, |r| <= ~0.8 (Taylor)."""
    one = 1 << p
    s, c = r, one
    t = r
    k = 1
    while t:
        t = -(t * r >> p) // (k + 1)          # r^(k+1) / (k+1)!   (cos term)
        c += t
        t = (t * r >> p) // (k + 2)           # r^(k+2) / (k+2)!   (sin term)
        s += t
        k += 2
    return s, c


def _atan_taylor(t, p):
    """atan(t) * 2^p for t = T / 2^p, 0 <= t <= 1: halved until small (atan t = 2 atan(t / (1 + sqrt(1 + t^2)))),
    then Taylor."""
    one = 1 << p
    halvings = 0
    while t > one >> 6:
        root = math.isqrt(one * one + t * t)  # sqrt(1 + t^2) * 2^p
        t = (t << p) // (one + root)
        halvings += 1
    s, term, t2, k = t, t, t * t >> p, 1
    while term:
        term = -(term * t2 >> p)
        k += 2
        s += term // k
    return s << halvings


# Table-based reduction: the argument is split as c + d, c the nearest multiple of 1/2^STEP, so the series above
# only runs on a small |d| (a few terms instead of tens). The tables hold sin, cos and atan of every c at TABLE_P bits
# (made once, by the series above); a call that needs more bits than they hold takes the series alone. Either way the
# value is within a few units of 2^-P of the exact one (far inside SLACK), so _round picks the same double.
TABLE_P = 384
_SC_STEP, _AT_STEP = 7, 8


def _sincos_table():
    out = {}
    for j in range(-((4 << _SC_STEP) // 5) - 2, ((4 << _SC_STEP) // 5) + 3):   # |c| <= ~0.8
        out[j] = _sincos_taylor(j << (TABLE_P - _SC_STEP), TABLE_P)
    return out


def _atan_table():
    return [_atan_taylor(j << (TABLE_P - _AT_STEP), TABLE_P) for j in range((1 << _AT_STEP) + 1)]


_SC = _sincos_table()
_AT = _atan_table()


def _sincos(r, p):
    """(sin r, cos r) * 2^p for r = R / 2^p, |r| <= ~0.8: sin(c + d), cos(c + d) from the table's c."""
    if p > TABLE_P - 16:
        return _sincos_taylor(r, p)
    sh = p - _SC_STEP
    j = (r + (1 << (sh - 1))) >> sh                 # c = j / 2^STEP, |d| <= 2^-(STEP+1)
    sc, cc = _SC[j]
    k = TABLE_P - p
    sc, cc = sc >> k, cc >> k
    sd, cd = _sincos_taylor(r - (j << sh), p)
    return (sc * cd + cc * sd) >> p, (cc * cd - sc * sd) >> p


def _atan_small(t, p):
    """atan(t) * 2^p for t = T / 2^p, 0 <= t <= 1: atan c + atan((t - c) / (1 + t c)) from the table's c."""
    if p > TABLE_P - 16:
        return _atan_taylor(t, p)
    sh = p - _AT_STEP
    j = (t + (1 << (sh - 1))) >> sh                 # c = j / 2^STEP, |u| <= 2^-(STEP+1)
    c = j << sh
    n = t - c
    u = (abs(n) << p) // ((1 << p) + (t * c >> p))
    s, term, u2, k = u, u, u * u >> p, 1
    while term:
        term = -(term * u2 >> p)
        k += 2
        s += term // k
    return (_AT[j] >> (TABLE_P - p)) + (s if n >= 0 else -s)


def _atan_frac(n, d, p):
    """atan(n / d) * 2^p for integers n >= 0, d > 0."""
    if n > d:
        return (_pi(p) >> 1) - _atan_frac(d, n, p)
    return _atan_small((n << p) // d, p)


# ---------------------------------------------------------------- rounding
def _round(value, start):
    """The double nearest value(P) / 2^P, P from `start` up until the error bound cannot change the rounding."""
    p = start
    for _ in range(8):
        v = value(p)
        lo, hi = (v - SLACK) / (1 << p), (v + SLACK) / (1 << p)
        if lo == hi:
            return lo
        p += 64
    return v / (1 << p)


def _bits(lib_result, extra=0):
    """P for a result near lib_result: its exponent plus GUARD fraction bits."""
    e = math.frexp(lib_result)[1] if lib_result else -1074
    return max(64, GUARD + 53 - e + extra)


def _fixed(x, p):
    """x * 2^p as an integer (floor; exact when x has no bits below 2^-p)."""
    n, d = x.as_integer_ratio()
    return (n << p) // d


def _reduce(x, p):
    """(k, r * 2^p) with x = k pi/2 + r, |r| <= pi/4 (pi taken with the bits x's size needs)."""
    q = p + max(0, math.frexp(x)[1]) + 8
    X, half = _fixed(x, q), _pi(q) >> 1
    k = (2 * X + half) // (2 * half)          # round(x / (pi/2))
    return k, (X - k * half) >> (q - p)


def _special(x):
    return x == 0 or not math.isfinite(x)


# ---------------------------------------------------------------- the functions
@functools.lru_cache(maxsize=1 << 16)
def sin(x):
    x = float(x)
    if _special(x):
        return _LIB['sin'](x)
    def v(p):
        k, r = _reduce(x, p)
        s, c = _sincos(r, p)
        return (s, c, -s, -c)[k % 4]
    return _round(v, _bits(_LIB['sin'](x), max(0, -math.frexp(x)[1])))


@functools.lru_cache(maxsize=1 << 16)
def cos(x):
    x = float(x)
    if _special(x):
        return _LIB['cos'](x)
    def v(p):
        k, r = _reduce(x, p)
        s, c = _sincos(r, p)
        return (c, -s, -c, s)[k % 4]
    return _round(v, _bits(_LIB['cos'](x)))


@functools.lru_cache(maxsize=1 << 16)
def tan(x):
    x = float(x)
    if _special(x):
        return _LIB['tan'](x)
    def v(p):
        q = p + 64
        k, r = _reduce(x, q)
        s, c = _sincos(r, q)
        n, d = (s, c) if k % 2 == 0 else (c, -s)
        return (n << p) // d
    return _round(v, _bits(_LIB['tan'](x), max(0, -math.frexp(x)[1])))


@functools.lru_cache(maxsize=1 << 16)
def atan2(y, x):
    y, x = float(y), float(x)
    if _special(y) or _special(x) or math.isnan(x) or math.isnan(y):
        return _LIB['atan2'](y, x)
    (yn, yd), (xn, xd) = abs(y).as_integer_ratio(), abs(x).as_integer_ratio()
    n, d = yn * xd, xn * yd                    # |y/x| = n / d
    def v(p):
        a = _atan_frac(n, d, p)
        if x < 0:
            a = _pi(p) - a
        return a if y > 0 else -a
    return _round(v, _bits(_LIB['atan2'](y, x)))


@functools.lru_cache(maxsize=1 << 16)
def atan(x):
    x = float(x)
    if _special(x) or math.isnan(x):
        return _LIB['atan'](x)
    return atan2(x, 1.0)


def _asin_parts(x, p):
    """(|x|, sqrt(1 - x^2)) * 2^q as integers, q = p + 64 (asin x = atan2(x, sqrt(1-x^2)))."""
    q = p + 64
    n, d = abs(x).as_integer_ratio()
    return (n << q) // d, math.isqrt(((d * d - n * n) << (2 * q)) // (d * d))


@functools.lru_cache(maxsize=1 << 16)
def asin(x):
    x = float(x)
    if _special(x) or abs(x) >= 1:
        return _LIB['asin'](x)                # (asin(+-1) = +-pi/2 rounded, a domain error beyond)
    def v(p):
        s, c = _asin_parts(x, p)
        a = _atan_frac(s, c, p) if c else _pi(p) >> 1
        return a if x > 0 else -a
    return _round(v, _bits(_LIB['asin'](x)))


@functools.lru_cache(maxsize=1 << 16)
def acos(x):
    x = float(x)
    if math.isnan(x) or abs(x) >= 1 or x == 0:
        return _LIB['acos'](x)                # (acos(1) = 0, acos(-1) = pi rounded, acos(0) = pi/2 rounded)
    def v(p):
        s, c = _asin_parts(x, p)
        a = _atan_frac(c, s, p)                # acos |x| = atan(sqrt(1-x^2) / |x|)
        return a if x > 0 else _pi(p) - a
    return _round(v, _bits(_LIB['acos'](x)))


_MINE = {'sin': sin, 'cos': cos, 'tan': tan, 'atan': atan, 'atan2': atan2, 'asin': asin, 'acos': acos}
PYTHON = dict(_MINE)          # the reference functions (tools/native/test_equivalence.py compares the C ones to them)


# the Python dwnative mirrors, relative to tools/
MIRRORED = ('mmd.py', 'retarget.py', 'dwmap.py', 'maps/reach.py', 'mediancut.py', 'sound.py', 'derive/texel.py',
            'models/field_animations/chibi.py', 'derive/crmath.py')


def source_hash(tools=None):
    """sha256 of the files whose functions dwnative mirrors. tools/native/build.py bakes it into the module; a module
    built from other sources is not loaded (an edited function would otherwise keep running its old C version)."""
    import hashlib, os
    tools = tools or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    h = hashlib.sha256()
    for rel in MIRRORED:
        with open(os.path.join(tools, rel), 'rb') as f:
            h.update(f.read().replace(b'\r\n', b'\n'))
    return h.hexdigest()


def native():
    """The optional C module dwnative (tools/native/build.py puts it in tools/), or None: when it is missing, does not
    load on this Python, or DW_NATIVE=0. Loaded once, as sys.modules['dwnative'] (tools/mmd.py takes the same one)."""
    import os, sys
    if os.environ.get('DW_NATIVE', '1') == '0':
        return None
    if 'dwnative' in sys.modules:
        return sys.modules['dwnative']
    import importlib.machinery, importlib.util
    tools = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for suffix in importlib.machinery.EXTENSION_SUFFIXES:
        path = os.path.join(tools, 'dwnative' + suffix)
        if os.path.isfile(path):
            try:
                spec = importlib.util.spec_from_file_location('dwnative', path)
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                mirrored = source_hash(tools)
            except (ImportError, OSError):     # another Python's build, a library the system refuses, unreadable sources
                sys.modules.pop('dwnative', None)
                return None
            if getattr(mod, 'SOURCE_HASH', None) != mirrored:
                sys.modules.pop('dwnative', None)   # loading registers it; retarget.py must not find it there
                return None                       # built from other sources: Python runs everything
            mod.setup(dict(_LIB), {'crmath_atan2': PYTHON['atan2']})
            sys.modules['dwnative'] = mod
            return mod
    return None


_N = native()
if _N is not None:            # correctly rounded in C (CORE-MATH): the same doubles as the functions above
    sin, cos, atan2, atan = _N.sin, _N.cos, _N.atan2, _N.atan
    _MINE.update(sin=sin, cos=cos, atan2=atan2, atan=atan)


def install():
    """math.sin ... are these from now on (for code that looks them up at call time: `math.sin(x)`)."""
    for n, f in _MINE.items():
        setattr(math, n, f)


def uninstall():
    for n, f in _LIB.items():
        setattr(math, n, f)


def clear():
    """Forget the cached results (memory: between a build's steps)."""
    for f in _MINE.values():
        if hasattr(f, 'cache_clear'):
            f.cache_clear()
