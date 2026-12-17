/* dwnative: optional C versions of the build's hottest pure-Python functions, the same bits as the Python ones.

The Python functions stay the reference and the fallback: tools/native/README.md says how to build this module and
which functions it covers; tools/native/test_equivalence.py runs both on recorded inputs and demands identical
results (value bits and type). Rules kept here:
- every float operation of the Python code, in its order (compiled with -ffp-contract=off, no fast-math);
- sum() as the running CPython's builtin (an exact int loop, then the compensated float loop; 3.14 also compensates the
  ints it meets in the float loop, 3.12 and 3.13 add them as C longs);
- sin, cos, atan2: CORE-MATH's correctly rounded ones (coremath/), the same doubles as tools/derive/crmath.py; used
  only while math.sin, math.cos, math.atan2 are this module's (crmath.install() with the module present); otherwise
  whatever math.sin ... are at the time is called, as the Python code does;
- any input the C code does not handle exactly (bool, big ints, other types or shapes) calls the Python function. */
#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <limits.h>
#include <math.h>
#include <stdint.h>
#include <string.h>

#if PY_VERSION_HEX < 0x030C0000
#error "dwnative needs CPython 3.12 or newer (sum() compensation)"
#endif
/* which builtin sum() py_sum follows: 3.14 compensates the ints of a float sum, 3.12 and 3.13 add them plainly.
   -DDW_SUM_312 forces the older one on 3.14 (test_equivalence.py --sum312 checks it against tools/derive/pysum.py) */
#if PY_VERSION_HEX >= 0x030E0000 && !defined(DW_SUM_312)
#define DW_SUM_VERSION 314
#else
#define DW_SUM_VERSION 312
#endif

double cr_sin(double), cr_cos(double), cr_atan2(double, double);

/* ------------------------------------------------------------------ module state */
static PyObject *math_mod;                       /* the math module (its sin/cos/atan2 are looked up per call) */
static PyObject *lib_sin, *lib_cos, *lib_atan2, *lib_atan;   /* the C library's (math's before crmath.install) */
static PyObject *my_sin, *my_cos, *my_atan2;     /* this module's function objects */
static PyObject *fallback;                       /* dict name -> Python function */
static PyObject *s_sin, *s_cos, *s_atan2;
static long n_fallback;                          /* calls handed to Python */

static PyObject *
call_fallback(const char *name, PyObject *const *args, Py_ssize_t nargs, PyObject *kwnames)
{
    PyObject *f = fallback ? PyDict_GetItemString(fallback, name) : NULL;
    if (f == NULL) {
        PyErr_Format(PyExc_RuntimeError, "dwnative: no Python fallback registered for %s", name);
        return NULL;
    }
    n_fallback++;
    return PyObject_Vectorcall(f, args, nargs, kwnames);
}

/* ------------------------------------------------------------------ correctly rounded sin, cos, atan2 */
static int special(double x) { return x == 0.0 || !isfinite(x); }

static int
call_lib1(PyObject *f, double x, double *out)
{
    PyObject *a = PyFloat_FromDouble(x), *r;
    if (!a) return -1;
    r = PyObject_CallOneArg(f, a);
    Py_DECREF(a);
    if (!r) return -1;
    *out = PyFloat_AsDouble(r);
    Py_DECREF(r);
    return (*out == -1.0 && PyErr_Occurred()) ? -1 : 0;
}

static int
call_lib2(PyObject *f, double y, double x, double *out)
{
    PyObject *args[2] = {PyFloat_FromDouble(y), PyFloat_FromDouble(x)}, *r = NULL;
    if (args[0] && args[1]) r = PyObject_Vectorcall(f, args, 2, NULL);
    Py_XDECREF(args[0]); Py_XDECREF(args[1]);
    if (!r) return -1;
    *out = PyFloat_AsDouble(r);
    Py_DECREF(r);
    return (*out == -1.0 && PyErr_Occurred()) ? -1 : 0;
}

/* crmath.sin(x) for a double: the library's for zeros, infinities and NaN (as crmath does) */
static int crsin(double x, double *out) { if (special(x)) return call_lib1(lib_sin, x, out); *out = cr_sin(x); return 0; }
static int crcos(double x, double *out) { if (special(x)) return call_lib1(lib_cos, x, out); *out = cr_cos(x); return 0; }
static int
cratan2(double y, double x, double *out)
{
    if (special(y) || special(x) || isnan(x) || isnan(y)) return call_lib2(lib_atan2, y, x, out);
    *out = cr_atan2(y, x);
    if (*out == 0.0) {                /* |y/x| underflows: crmath's _round picks the zero's sign by its own bounds */
        PyObject *f = fallback ? PyDict_GetItemString(fallback, "crmath_atan2") : NULL;
        if (!f) { PyErr_SetString(PyExc_RuntimeError, "dwnative: crmath_atan2 not registered"); return -1; }
        n_fallback++;
        return call_lib2(f, y, x, out);
    }
    return 0;
}

static int
as_double(PyObject *o, double *out)
{
    if (PyFloat_CheckExact(o)) { *out = PyFloat_AS_DOUBLE(o); return 0; }
    *out = PyFloat_AsDouble(o);                  /* float(x), as crmath does */
    return (*out == -1.0 && PyErr_Occurred()) ? -1 : 0;
}

static PyObject *
py_sin(PyObject *self, PyObject *x)
{
    double v, r;
    if (as_double(x, &v) < 0 || crsin(v, &r) < 0) return NULL;
    return PyFloat_FromDouble(r);
}

static PyObject *
py_cos(PyObject *self, PyObject *x)
{
    double v, r;
    if (as_double(x, &v) < 0 || crcos(v, &r) < 0) return NULL;
    return PyFloat_FromDouble(r);
}

static PyObject *
py_atan2(PyObject *self, PyObject *const *args, Py_ssize_t nargs)
{
    double y, x, r;
    if (nargs != 2) { PyErr_SetString(PyExc_TypeError, "atan2 expects 2 arguments"); return NULL; }
    if (as_double(args[0], &y) < 0 || as_double(args[1], &x) < 0 || cratan2(y, x, &r) < 0) return NULL;
    return PyFloat_FromDouble(r);
}

static PyObject *
py_atan(PyObject *self, PyObject *xo)
{
    double x, r;
    if (as_double(xo, &x) < 0) return NULL;
    if (special(x) || isnan(x)) {
        if (call_lib1(lib_atan, x, &r) < 0) return NULL;
    } else if (cratan2(x, 1.0, &r) < 0) return NULL;
    return PyFloat_FromDouble(r);
}

/* The trig functions the Python code would call now: 1 = this module's (C), 0 = others (call them). */
typedef struct { PyObject *sin, *cos, *atan2; int cr_sin, cr_cos, cr_atan2; } Trig;

static int
trig_now(Trig *t, int want_atan2)
{
    PyObject *d = PyModule_GetDict(math_mod);
    t->sin = PyDict_GetItemWithError(d, s_sin);
    t->cos = PyDict_GetItemWithError(d, s_cos);
    t->atan2 = want_atan2 ? PyDict_GetItemWithError(d, s_atan2) : NULL;
    if (!t->sin || !t->cos || (want_atan2 && !t->atan2)) {
        if (!PyErr_Occurred()) PyErr_SetString(PyExc_AttributeError, "math.sin/cos/atan2 missing");
        return -1;
    }
    t->cr_sin = t->sin == my_sin; t->cr_cos = t->cos == my_cos; t->cr_atan2 = t->atan2 == my_atan2;
    return 0;
}

static int t_sin(Trig *t, double x, double *o) { return t->cr_sin ? crsin(x, o) : call_lib1(t->sin, x, o); }
static int t_cos(Trig *t, double x, double *o) { return t->cr_cos ? crcos(x, o) : call_lib1(t->cos, x, o); }
static int t_atan2(Trig *t, double y, double x, double *o)
{ return t->cr_atan2 ? cratan2(y, x, o) : call_lib2(t->atan2, y, x, o); }

/* ------------------------------------------------------------------ Python numbers as C values */
/* An exact int (fits int64, not bool) or an exact float; anything else is not handled here (the Python function is). */
typedef struct { int is_int; int64_t i; double d; } Num;

static int
get_num(PyObject *o, Num *n)
{
    if (PyFloat_CheckExact(o)) { n->is_int = 0; n->d = PyFloat_AS_DOUBLE(o); return 1; }
    if (PyLong_CheckExact(o)) {
        int overflow;
        long long v = PyLong_AsLongLongAndOverflow(o, &overflow);
        if (overflow || (v == -1 && PyErr_Occurred())) { PyErr_Clear(); return 0; }
        if (v > ((int64_t)1 << 53) || v < -((int64_t)1 << 53)) return 0;   /* keep int -> double exact */
        n->is_int = 1; n->i = v; n->d = (double)v; return 1;
    }
    return 0;
}

static PyObject *
num_obj(Num n) { return n.is_int ? PyLong_FromLongLong(n.i) : PyFloat_FromDouble(n.d); }

static double dbl(Num n) { return n.is_int ? (double)n.i : n.d; }

/* a * b as Python computes it (int * int exact; else float); 0 when it would leave int64 */
static int
num_mul(Num a, Num b, Num *r)
{
    if (a.is_int && b.is_int) {
        int64_t v;
        if (__builtin_mul_overflow(a.i, b.i, &v) || v > ((int64_t)1 << 53) || v < -((int64_t)1 << 53)) return 0;
        r->is_int = 1; r->i = v; r->d = (double)v; return 1;
    }
    r->is_int = 0; r->d = dbl(a) * dbl(b); return 1;
}

static Num fnum(double d) { Num n; n.is_int = 0; n.i = 0; n.d = d; return n; }

/* sum(items) with start 0, as the running CPython's builtin. Returns 0 when an int would overflow (not handled). */
static int
py_sum(const Num *v, int n, Num *out)
{
    int64_t i_result = 0;
    int k = 0;
    for (; k < n; k++) {                          /* the int loop */
        if (!v[k].is_int) break;
        /* CPython unpacks an item with PyLong_AsLongAndOverflow (32 bits on Windows) and leaves its int loop for
           the generic, uncompensated one when a C long would overflow; those cases go to Python */
        if (v[k].i > LONG_MAX || v[k].i < LONG_MIN) return 0;
        if (__builtin_add_overflow(i_result, v[k].i, &i_result)) return 0;
        if (i_result > LONG_MAX || i_result < LONG_MIN) return 0;
    }
    if (k == n) { out->is_int = 1; out->i = i_result; out->d = (double)i_result; return 1; }
    double hi = (double)i_result + v[k].d;       /* int + float: one plain addition */
    double lo = 0.0;
    for (k++; k < n; k++) {
        double x;
#if DW_SUM_VERSION == 314
        x = dbl(v[k]);                            /* 3.14: floats and ints alike, compensated */
#else
        if (v[k].is_int) {                        /* 3.12, 3.13: a C long added to the running total, uncompensated */
            if (v[k].i > LONG_MAX || v[k].i < LONG_MIN) return 0;
            hi += (double)(long)v[k].i;
            continue;
        }
        x = v[k].d;
#endif
        double t = hi + x;
        if (fabs(hi) >= fabs(x)) lo += (hi - t) + x;
        else lo += (x - t) + hi;
        hi = t;
    }
    out->is_int = 0;
    out->d = (lo && isfinite(lo)) ? hi + lo : hi;
    return 1;
}

/* ------------------------------------------------------------------ matrices */
/* rows of a sequence of sequences into nums: rows x cols; 0 when not exactly that */
static int
get_matrix(PyObject *m, Py_ssize_t rows, Py_ssize_t cols, Num *out)
{
    if (!(PyList_CheckExact(m) || PyTuple_CheckExact(m))) return 0;
    PyObject **rv = PySequence_Fast_ITEMS(m);
    if (PySequence_Fast_GET_SIZE(m) != rows) return 0;
    for (Py_ssize_t i = 0; i < rows; i++) {
        PyObject *r = rv[i];
        if (!(PyList_CheckExact(r) || PyTuple_CheckExact(r)) || PySequence_Fast_GET_SIZE(r) != cols) return 0;
        PyObject **cv = PySequence_Fast_ITEMS(r);
        for (Py_ssize_t j = 0; j < cols; j++)
            if (!get_num(cv[j], &out[i * cols + j])) return 0;
    }
    return 1;
}

static PyObject *
matrix_obj(const Num *v, Py_ssize_t rows, Py_ssize_t cols)
{
    PyObject *out = PyList_New(rows);
    if (!out) return NULL;
    for (Py_ssize_t i = 0; i < rows; i++) {
        PyObject *r = PyList_New(cols);
        if (!r) { Py_DECREF(out); return NULL; }
        PyList_SET_ITEM(out, i, r);
        for (Py_ssize_t j = 0; j < cols; j++) {
            PyObject *x = num_obj(v[i * cols + j]);
            if (!x) { Py_DECREF(out); return NULL; }
            PyList_SET_ITEM(r, j, x);
        }
    }
    return out;
}

/* [[sum(r[k] * b[k][j] for k) for j] for r in a]: a has any number of rows of (at least) n entries, b is n x n.
   Python reads r[0..n-1] only, so longer rows are fine there; here only rows of exactly n are taken (else Python). */
static PyObject *
matmul_n(const char *name, int n, PyObject *const *args, Py_ssize_t nargs)
{
    Num b[16], r[4], p[4], s;
    if (nargs != 2 || !get_matrix(args[1], n, n, b)) goto slow;
    PyObject *a = args[0];
    if (!PyList_CheckExact(a)) goto slow;
    Py_ssize_t rows = PyList_GET_SIZE(a);
    Num *res = PyMem_Malloc(sizeof(Num) * (rows ? rows : 1) * n);
    if (!res) return PyErr_NoMemory();
    for (Py_ssize_t i = 0; i < rows; i++) {
        PyObject *row = PyList_GET_ITEM(a, i);
        if (!(PyList_CheckExact(row) || PyTuple_CheckExact(row)) || PySequence_Fast_GET_SIZE(row) != n) goto slow_free;
        PyObject **cv = PySequence_Fast_ITEMS(row);
        for (int k = 0; k < n; k++)
            if (!get_num(cv[k], &r[k])) goto slow_free;
        for (int j = 0; j < n; j++) {
            for (int k = 0; k < n; k++)
                if (!num_mul(r[k], b[k * n + j], &p[k])) goto slow_free;
            if (!py_sum(p, n, &s)) goto slow_free;
            res[i * n + j] = s;
        }
    }
    PyObject *out = matrix_obj(res, rows, n);
    PyMem_Free(res);
    return out;
slow_free:
    PyMem_Free(res);
slow:
    return call_fallback(name, args, nargs, NULL);
}

static PyObject *
py_m3mul(PyObject *self, PyObject *const *args, Py_ssize_t nargs) { return matmul_n("m3mul", 3, args, nargs); }

static PyObject *
py_mat_mul(PyObject *self, PyObject *const *args, Py_ssize_t nargs) { return matmul_n("mat_mul", 4, args, nargs); }

/* mmd.rot_matrix(rx, ry, rz): libgte RotMatrix as floats */
static const double TURN_K = 2 * 3.14159265358979311599796346854 / 4096;    /* 2 * math.pi / 4096 */

static int
rot3(Trig *t, double ax, double ay, double az, double *m)
{
    double cx, sx, cy, sy, cz, sz;
    if (t_cos(t, ax * TURN_K, &cx) < 0 || t_sin(t, ax * TURN_K, &sx) < 0 || t_cos(t, ay * TURN_K, &cy) < 0 ||
        t_sin(t, ay * TURN_K, &sy) < 0 || t_cos(t, az * TURN_K, &cz) < 0 || t_sin(t, az * TURN_K, &sz) < 0)
        return -1;
    m[0] = cy * cz; m[1] = -cy * sz; m[2] = sy;
    m[3] = sx * sy * cz + cx * sz; m[4] = -sx * sy * sz + cx * cz; m[5] = -sx * cy;
    m[6] = -cx * sy * cz + sx * sz; m[7] = cx * sy * sz + sx * cz; m[8] = cx * cy;
    return 0;
}

static PyObject *
py_rot_matrix(PyObject *self, PyObject *const *args, Py_ssize_t nargs)
{
    Num a[3];
    Trig t;
    double m[9];
    if (nargs != 3 || !get_num(args[0], &a[0]) || !get_num(args[1], &a[1]) || !get_num(args[2], &a[2]))
        return call_fallback("rot_matrix", args, nargs, NULL);
    if (trig_now(&t, 0) < 0 || rot3(&t, dbl(a[0]), dbl(a[1]), dbl(a[2]), m) < 0) return NULL;
    Num v[9];
    for (int i = 0; i < 9; i++) v[i] = fnum(m[i]);
    return matrix_obj(v, 3, 3);
}

/* ------------------------------------------------------------------ matrix_euler */
static const double UNITS_PER_RAD = 4096 / (2 * 3.14159265358979311599796346854);
static PyObject *math_hypot;

static double
py_round(double x)                               /* float.__round__() without ndigits, before PyLong_FromDouble */
{
    double rounded = round(x);
    if (fabs(x - rounded) == 0.5) rounded = 2.0 * round(x / 2.0);
    return rounded;
}

static double
py_fmod(double vx, double wx)                    /* float % float (float_rem) */
{
    double mod = fmod(vx, wx);
    if (mod) {
        if ((wx < 0) != (mod < 0)) mod += wx;
    } else mod = copysign(0.0, wx);
    return mod;
}

static Num num_neg(Num a) { if (a.is_int) { a.i = -a.i; a.d = (double)a.i; } else a.d = -a.d; return a; }

/* min(1.0, x) and max(-1.0, x) as Python's: the first of equals is kept */
static Num py_min_f(double first, Num x) { return dbl(x) < first ? x : fnum(first); }
static Num py_max_f(double first, Num x) { return dbl(x) > first ? x : fnum(first); }

static PyObject *
py_matrix_euler(PyObject *self, PyObject *const *args, Py_ssize_t nargs, PyObject *kwnames)
{
    Num M[9], prev[3], hint;
    int have_prev = 0, have_hint = 0;
    Trig t;
    if (kwnames && PyTuple_GET_SIZE(kwnames)) goto slow;
    if (nargs < 1 || nargs > 3 || !get_matrix(args[0], 3, 3, M)) goto slow;
    if (nargs >= 2 && args[1] != Py_None) {
        PyObject *p = args[1];
        if (!(PyList_CheckExact(p) || PyTuple_CheckExact(p)) || PySequence_Fast_GET_SIZE(p) != 3) goto slow;
        for (int i = 0; i < 3; i++)
            if (!get_num(PySequence_Fast_ITEMS(p)[i], &prev[i])) goto slow;
        have_prev = 1;
    }
    if (nargs >= 3 && args[2] != Py_None) {
        if (!get_num(args[2], &hint)) goto slow;
        have_hint = 1;
    }
    if (trig_now(&t, 1) < 0) return NULL;
    {
        Num sy = py_max_f(-1.0, py_min_f(1.0, M[2]));
        double cy, ry, rx, cx, sx, rz;
        PyObject *h, *hargs[2];
        if (!(hargs[0] = num_obj(M[0]))) return NULL;
        if (!(hargs[1] = num_obj(M[1]))) { Py_DECREF(hargs[0]); return NULL; }
        h = PyObject_Vectorcall(math_hypot, hargs, 2, NULL);
        Py_DECREF(hargs[0]); Py_DECREF(hargs[1]);
        if (!h) return NULL;
        cy = PyFloat_AsDouble(h); Py_DECREF(h);
        if (t_atan2(&t, dbl(sy), cy, &ry) < 0) return NULL;
        if (cy > 1e-6) {
            if (t_atan2(&t, dbl(num_neg(M[5])), dbl(M[8]), &rx) < 0) return NULL;
        } else if (have_hint) {
            rx = dbl(hint) / UNITS_PER_RAD;
        } else {
            rx = have_prev ? dbl(prev[0]) / UNITS_PER_RAD : 0.0;
        }
        if (t_cos(&t, rx, &cx) < 0 || t_sin(&t, rx, &sx) < 0) return NULL;
        if (t_atan2(&t, cx * dbl(M[3]) + sx * dbl(M[6]), cx * dbl(M[4]) + sx * dbl(M[7]), &rz) < 0) return NULL;
        double c1[3] = {rx * UNITS_PER_RAD, ry * UNITS_PER_RAD, rz * UNITS_PER_RAD};
        double best[3];
        if (!have_prev) {
            for (int i = 0; i < 3; i++) best[i] = py_fmod(c1[i] + 2048, 4096) - 2048;
        } else {
            double cands[2][3] = {{c1[0], c1[1], c1[2]}, {c1[0] + 2048, 2048 - c1[1], c1[2] + 2048}};
            double cost = 0;
            int have_best = 0;
            for (int c = 0; c < 2; c++) {
                double u[3];
                Num terms[3], k;
                for (int i = 0; i < 3; i++) {
                    double v = cands[c][i];
                    double q = py_round((dbl(prev[i]) - v) / 4096);     /* (p - v): float, p int or float */
                    if (!(fabs(q) < 1e15)) goto slow;
                    u[i] = v + (double)(4096 * (int64_t)q);
                    terms[i] = fnum(fabs(u[i] - dbl(prev[i])));
                }
                if (!py_sum(terms, 3, &k)) goto slow;
                if (!have_best || k.d < cost - 1e-9) {
                    memcpy(best, u, sizeof best); cost = k.d; have_best = 1;
                }
            }
        }
        Num r[3] = {fnum(best[0]), fnum(best[1]), fnum(best[2])};
        PyObject *out = PyList_New(3);
        if (!out) return NULL;
        for (int i = 0; i < 3; i++) {
            PyObject *x = num_obj(r[i]);
            if (!x) { Py_DECREF(out); return NULL; }
            PyList_SET_ITEM(out, i, x);
        }
        return out;
    }
slow:
    return call_fallback("matrix_euler", args, nargs, kwnames);
}

/* ------------------------------------------------------------------ fit_segments */
/* mmd.fit_segments(Vs, forced=(), tol=0) for int samples and an int tol */
static PyObject *
py_fit_segments(PyObject *self, PyObject *const *args, Py_ssize_t nargs, PyObject *kwnames)
{
    PyObject *Vs, *forced_o = NULL, *tol_o = NULL;
    int64_t tol = 0;
    if (kwnames && PyTuple_GET_SIZE(kwnames)) goto slow;
    if (nargs < 1 || nargs > 3) goto slow;
    Vs = args[0];
    if (nargs >= 2) forced_o = args[1];
    if (nargs >= 3) tol_o = args[2];
    if (tol_o) {
        Num t;
        if (!get_num(tol_o, &t) || !t.is_int) goto slow;
        tol = t.i;
    }
    if (!(PyList_CheckExact(Vs) || PyTuple_CheckExact(Vs))) goto slow;
    Py_ssize_t nc = PySequence_Fast_GET_SIZE(Vs);
    if (nc < 1) goto slow;
    PyObject **vv = PySequence_Fast_ITEMS(Vs);
    if (!(PyList_CheckExact(vv[0]) || PyTuple_CheckExact(vv[0]))) goto slow;
    Py_ssize_t len = PySequence_Fast_GET_SIZE(vv[0]);
    if (len < 1) goto slow;
    for (Py_ssize_t c = 0; c < nc; c++)
        if (!(PyList_CheckExact(vv[c]) || PyTuple_CheckExact(vv[c])) || PySequence_Fast_GET_SIZE(vv[c]) < len) goto slow;
    Py_ssize_t n = len - 1;
    /* Python reads V[0..n] of every channel (n from the first) */
    int64_t *V = PyMem_Malloc(sizeof(int64_t) * nc * len);
    double *lo = PyMem_Malloc(sizeof(double) * nc * 2), *hi = lo + nc;
    Py_ssize_t *cands = PyMem_Malloc(sizeof(Py_ssize_t) * (len + 1));
    int64_t *forced = NULL;
    Py_ssize_t nforced = 0;
    PyObject *knots = NULL;
    if (!V || !lo || !cands) { PyErr_NoMemory(); goto fail; }
    for (Py_ssize_t c = 0; c < nc; c++) {
        PyObject **it = PySequence_Fast_ITEMS(vv[c]);
        for (Py_ssize_t i = 0; i < len; i++) {
            Num x;
            if (!get_num(it[i], &x) || !x.is_int || x.i > ((int64_t)1 << 40) || x.i < -((int64_t)1 << 40))
                goto slow_free;
            V[c * len + i] = x.i;
        }
    }
    if (forced_o) {               /* sorted(set(f for f in forced if 0 < f < n)) */
        PyObject *seq = PySequence_Fast(forced_o, "forced");
        if (!seq) { PyErr_Clear(); goto slow_free; }
        Py_ssize_t fn = PySequence_Fast_GET_SIZE(seq);
        forced = PyMem_Malloc(sizeof(int64_t) * (fn + 1));
        if (!forced) { Py_DECREF(seq); PyErr_NoMemory(); goto fail; }
        for (Py_ssize_t i = 0; i < fn; i++) {
            Num f;
            if (!get_num(PySequence_Fast_ITEMS(seq)[i], &f) || !f.is_int) { Py_DECREF(seq); goto slow_free; }
            if (0 < f.i && f.i < n) {
                Py_ssize_t j = 0;
                while (j < nforced && forced[j] < f.i) j++;
                if (j < nforced && forced[j] == f.i) continue;
                memmove(forced + j + 1, forced + j, sizeof(int64_t) * (nforced - j));
                forced[j] = f.i; nforced++;
            }
        }
        Py_DECREF(seq);
    }
    knots = PyList_New(0);
    if (!knots) goto fail;
    Py_ssize_t a = 0;
    while (a < n) {
        Py_ssize_t lim = n < a + 0x7FFF ? n : a + 0x7FFF;
        for (Py_ssize_t j = 0; j < nforced; j++)
            if (forced[j] > a && forced[j] < lim) lim = forced[j];
        for (Py_ssize_t c = 0; c < nc; c++) { lo[c] = -1e18; hi[c] = 1e18; }
        Py_ssize_t ncand = 0;
        for (Py_ssize_t b = a + 1; b <= lim; b++) {
            int64_t k = b - a;
            int ok = 1, stop = 0;
            for (Py_ssize_t c = 0; c < nc; c++) {
                int64_t d = V[c * len + b] - V[c * len + a];
                if (llabs(d) > 0x7FFF) { stop = 1; break; }
                double q = (double)d / (double)k;
                if (!(lo[c] - 1e-9 <= q && q <= hi[c] + 1e-9)) ok = 0;
                double l2 = (double)(d - tol - 1) / (double)k, h2 = (double)(d + tol + 1) / (double)k;
                if (l2 > lo[c]) lo[c] = l2;               /* max(lo, x): x only when greater */
                if (h2 < hi[c]) hi[c] = h2;
                if (lo[c] > hi[c] + 1e-9) stop = 1;
            }
            int big = 0;
            if (ok && stop)
                for (Py_ssize_t c = 0; c < nc; c++)
                    if (llabs(V[c * len + b] - V[c * len + a]) > 0x7FFF) { big = 1; break; }
            if (ok && !(stop && big)) cands[ncand++] = b;
            if (stop) break;
        }
        Py_ssize_t best = a + 1;
        for (Py_ssize_t ci = ncand - 1; ci >= 0; ci--) {
            Py_ssize_t b = cands[ci], D = b - a;
            int good = 1;
            for (Py_ssize_t c = 0; c < nc && good; c++) {
                int64_t va = V[c * len + a], d = V[c * len + b] - va;
                int64_t sg = d >= 0 ? 1 : -1, ad = llabs(d);
                for (Py_ssize_t k = 1; k < D; k++)
                    if (!(llabs(V[c * len + a + k] - va - sg * (k * ad / D)) <= tol)) { good = 0; break; }
            }
            if (good) { best = b; break; }
        }
        PyObject *vals = PyList_New(nc);
        if (!vals) goto fail;
        for (Py_ssize_t c = 0; c < nc; c++) {
            PyObject *x = PyLong_FromLongLong(V[c * len + best] - V[c * len + a]);
            if (!x) { Py_DECREF(vals); goto fail; }
            PyList_SET_ITEM(vals, c, x);
        }
        PyObject *kn = Py_BuildValue("(nnN)", a, best - a, vals);
        if (!kn || PyList_Append(knots, kn) < 0) { Py_XDECREF(kn); goto fail; }
        Py_DECREF(kn);
        a = best;
    }
    PyMem_Free(V); PyMem_Free(lo); PyMem_Free(cands); PyMem_Free(forced);
    return knots;
fail:
    PyMem_Free(V); PyMem_Free(lo); PyMem_Free(cands); PyMem_Free(forced); Py_XDECREF(knots);
    return NULL;
slow_free:
    PyMem_Free(V); PyMem_Free(lo); PyMem_Free(cands); PyMem_Free(forced); Py_XDECREF(knots);
slow:
    return call_fallback("fit_segments", args, nargs, kwnames);
}

/* ------------------------------------------------------------------ retarget.play: mmd.AnimPlayer to the end */
/* The player of tools/mmd.py (tickAnimation) for retarget.play(anim, nb, slot, max_ticks): per-tick poses with bone 0's
   accumulated root motion, the loop sample and the events. Integer-exact; the player's float `root` (which play()
   does not read) is not kept. Instructions are read once from anim.instrs (their dicts are the events' objects). */
enum { OP_END, OP_KEY, OP_LOOP_START, OP_LOOP_END, OP_TEX, OP_SOUND, OP_OTHER };
typedef struct { int op; int64_t frame, count, raw, jump; Py_ssize_t key0, nkeys; PyObject *obj; } Ins;
typedef struct { int64_t bone, div, mask; int64_t vals[9]; } KeyBone;
static PyObject *s_op, *s_frame, *s_count, *s_raw, *s_jump, *s_bones, *s_bone, *s_div, *s_vals, *s_ch[9];
static PyObject *s_instrs, *s_pose, *s_has_scale, *s_frame_count, *s_tex_quirk, *s_tex, *s_sound;

static int
dict_int(PyObject *d, PyObject *key, int64_t *out, int required)
{
    PyObject *v = PyDict_GetItemWithError(d, key);
    Num n;
    if (!v) return (PyErr_Occurred() || required) ? 0 : 2;
    if (!get_num(v, &n) || !n.is_int) return 0;
    *out = n.i;
    return 1;
}

/* instructions -> C; 0 = something this code does not model exactly (the Python player runs instead) */
static int
read_instrs(PyObject *instrs, Py_ssize_t nb, Ins **pins, Py_ssize_t *pn, KeyBone **pkb)
{
    Py_ssize_t n = PyList_GET_SIZE(instrs), nk = 0, cap = 64;
    Ins *ins = PyMem_Calloc(n + 1, sizeof(Ins));
    KeyBone *kb = PyMem_Malloc(sizeof(KeyBone) * cap);
    if (!ins || !kb) goto bad;
    for (Py_ssize_t i = 0; i < n; i++) {
        PyObject *d = PyList_GET_ITEM(instrs, i), *op;
        if (!PyDict_CheckExact(d) || !(op = PyDict_GetItemWithError(d, s_op)) || !PyUnicode_Check(op)) goto bad;
        ins[i].obj = d;
        if (PyUnicode_CompareWithASCIIString(op, "key") == 0) {
            PyObject *bones = PyDict_GetItemWithError(d, s_bones);
            ins[i].op = OP_KEY;
            if (dict_int(d, s_frame, &ins[i].frame, 1) != 1 || !bones || !PyList_CheckExact(bones)) goto bad;
            ins[i].key0 = nk; ins[i].nkeys = PyList_GET_SIZE(bones);
            for (Py_ssize_t j = 0; j < ins[i].nkeys; j++) {
                PyObject *b = PyList_GET_ITEM(bones, j), *vals;
                if (nk == cap) {
                    KeyBone *k2 = PyMem_Realloc(kb, sizeof(KeyBone) * (cap *= 2));
                    if (!k2) goto bad;
                    kb = k2;
                }
                KeyBone *k = &kb[nk++];
                if (!PyDict_CheckExact(b) || dict_int(b, s_bone, &k->bone, 1) != 1 || dict_int(b, s_div, &k->div, 1) != 1)
                    goto bad;
                if (k->bone < 0 || k->bone >= nb || k->div == 0 || llabs(k->div) > (1 << 30)) goto bad;
                if (!(vals = PyDict_GetItemWithError(b, s_vals)) || !PyDict_CheckExact(vals)) goto bad;
                k->mask = 0;
                for (int c = 0; c < 9; c++) {
                    int got = dict_int(vals, s_ch[c], &k->vals[c], 0);
                    if (got == 0 || (got == 1 && llabs(k->vals[c]) > (1 << 30))) goto bad;
                    if (got == 1) k->mask |= 1 << c;
                }
            }
        } else if (PyUnicode_CompareWithASCIIString(op, "loop_start") == 0) {
            ins[i].op = OP_LOOP_START;
            if (dict_int(d, s_count, &ins[i].count, 1) != 1) goto bad;
            int got = dict_int(d, s_raw, &ins[i].raw, 0);
            if (got == 0) goto bad;
            if (got == 2) ins[i].raw = 0x1000 | ins[i].count;
        } else if (PyUnicode_CompareWithASCIIString(op, "loop_end") == 0) {
            ins[i].op = OP_LOOP_END;
            if (dict_int(d, s_frame, &ins[i].frame, 1) != 1 || dict_int(d, s_jump, &ins[i].jump, 1) != 1) goto bad;
        } else if (PyUnicode_CompareWithASCIIString(op, "tex") == 0) {
            ins[i].op = OP_TEX;
            if (dict_int(d, s_frame, &ins[i].frame, 1) != 1) goto bad;
        } else if (PyUnicode_CompareWithASCIIString(op, "sound") == 0) {
            ins[i].op = OP_SOUND;
            if (dict_int(d, s_frame, &ins[i].frame, 1) != 1) goto bad;
        } else if (PyUnicode_CompareWithASCIIString(op, "end") == 0) {
            ins[i].op = OP_END;
        } else goto bad;                        /* (Python: _word() raises KeyError) */
    }
    ins[n].op = OP_END; ins[n].obj = NULL;      /* _cur() past the end: dict(op='end') */
    *pins = ins; *pn = n; *pkb = kb;
    return 1;
bad:
    PyErr_Clear();
    PyMem_Free(ins); PyMem_Free(kb);
    return 0;
}

static int64_t
ins_word(const Ins *c)
{
    switch (c->op) {
    case OP_LOOP_START: return c->raw;
    case OP_END: return 0;
    case OP_KEY: return c->frame;
    case OP_LOOP_END: return 0x2000 | c->frame;
    case OP_TEX: return 0x3000 | c->frame;
    default: return 0x4000 | c->frame;
    }
}

static int64_t s16i(int64_t v) { return ((v + 0x8000) & 0xFFFF) - 0x8000; }

static PyObject *
py_play(PyObject *self, PyObject *const *args, Py_ssize_t nargs, PyObject *kwnames)
{
    PyObject *anim, *instrs = NULL, *pose0 = NULL, *events = NULL, *out = NULL;
    Ins *ins = NULL;
    KeyBone *kb = NULL;
    int64_t *P = NULL, (*M)[5] = NULL, *frames = NULL;
    Py_ssize_t n_ins = 0, nb, max_ticks = 6000;
    int64_t slot = -1, frame_count;
    int has_slot = 0, has_scale;
    Num t;
    if (kwnames && PyTuple_GET_SIZE(kwnames)) goto slow;
    if (nargs < 3 || nargs > 4) goto slow;
    anim = args[0];
    if (!get_num(args[1], &t) || !t.is_int || t.i < 1 || t.i > 64) goto slow;
    nb = (Py_ssize_t)t.i;
    if (args[2] != Py_None) {
        if (!get_num(args[2], &t) || !t.is_int) goto slow;
        slot = t.i; has_slot = 1;
    }
    if (nargs == 4) {
        if (!get_num(args[3], &t) || !t.is_int || t.i < 0 || t.i > 1000000) goto slow;
        max_ticks = (Py_ssize_t)t.i;
    }
    if (!(instrs = PyObject_GetAttr(anim, s_instrs)) || !(pose0 = PyObject_GetAttr(anim, s_pose))) goto error;
    {
        PyObject *hs = PyObject_GetAttr(anim, s_has_scale), *fc;
        if (!hs) goto error;
        has_scale = PyObject_IsTrue(hs); Py_DECREF(hs);
        if (has_scale < 0) goto error;
        if (!(fc = PyObject_GetAttr(anim, s_frame_count))) goto error;
        int ok = get_num(fc, &t) && t.is_int; Py_DECREF(fc);
        if (!ok) goto slow_free;
        frame_count = t.i;
    }
    if (!PyList_CheckExact(instrs) || !PyList_CheckExact(pose0) || PyList_GET_SIZE(pose0) < nb - 1) goto slow_free;
    if (!read_instrs(instrs, nb, &ins, &n_ins, &kb)) goto slow_free;
    P = PyMem_Malloc(sizeof(int64_t) * 9 * nb);
    M = PyMem_Calloc(9 * nb, sizeof *M);
    frames = PyMem_Malloc(sizeof(int64_t) * (max_ticks + 1));
    if (!P || !M || !frames) { PyErr_NoMemory(); goto error; }
    for (int j = 0; j < 9; j++) P[j] = j < 3 ? 4096 : 0;
    for (Py_ssize_t b = 1; b < nb; b++) {
        PyObject *v = PyList_GET_ITEM(pose0, b - 1);
        Py_ssize_t want = has_scale ? 9 : 6;
        if (!(PyList_CheckExact(v) || PyTuple_CheckExact(v)) || PySequence_Fast_GET_SIZE(v) != want) goto slow_free;
        for (int j = 0; j < 9; j++) {
            if (!has_scale && j < 3) { P[b * 9 + j] = 4096; continue; }
            Num x;
            if (!get_num(PySequence_Fast_ITEMS(v)[has_scale ? j : j - 3], &x) || !x.is_int || llabs(x.i) > (1 << 30))
                goto slow_free;
            P[b * 9 + j] = x.i;
        }
    }
    if (!(out = PyList_New(0)) || !(events = PyList_New(0))) goto error;
    {
        Py_ssize_t ip = 0, loop_start = 0, ticks = 0, loop_start_tick = 0, ntick = 0;
        int64_t frame = 1, loop_end_frame = 1, loop_count = 0, root[3] = {0, 0, 0};
        int running = 1, have_lst = 0;
        Py_ssize_t inf_tick = -1;
        int64_t inf_target = 0;
        while (ntick < max_ticks) {
            /* ---- tick(stop_at_infinite_loop=True) */
            if (!running) break;
            ticks++;
            Py_ssize_t sample = ticks - 1;
            for (Py_ssize_t b = 0; b < nb; b++) {
                for (int j = 0; j < 9; j++) {
                    int64_t *m = M[b * 9 + j];
                    if (m[0] == 0 && m[1] == 0) continue;
                    if (b == 0 && j >= 6) break;
                    int64_t v = P[b * 9 + j] + m[0];
                    if (m[1]) {
                        m[3] -= m[1];
                        if (m[3] <= 0) { m[3] += m[2]; v += m[4]; }
                    }
                    P[b * 9 + j] = (3 <= j && j < 6) ? s16i(v) : v;
                }
            }
            int64_t base[3];
            for (int i = 0; i < 3; i++) {
                int64_t *m = M[6 + i];
                if (i == 0 && has_slot && (slot == 0x23 || slot == 0x24)) { base[i] = 0; continue; }
                int64_t v = m[0];
                if (m[1]) {
                    m[3] -= m[1];
                    if (m[3] <= 0) { m[3] += m[2]; v += m[4]; }
                }
                base[i] = v;
            }
            if (llabs(frame) > ((int64_t)1 << 40)) goto slow_free;
            frames[ticks - 1] = frame;
            int64_t w = ins_word(&ins[ip]);
            if (w & 0x1000) {
                if (ins[ip].op == OP_TEX) {
                    PyObject *e = Py_BuildValue("(nOO)", sample, s_tex_quirk, ins[ip].obj);
                    if (!e || PyList_Append(events, e) < 0) { Py_XDECREF(e); goto error; }
                    Py_DECREF(e);
                }
                loop_count = w & 0xFF;
                if (ip < n_ins) ip++;
                else goto slow_free;            /* (past the end Python keeps reading dict(op='end')) */
                loop_start = ip;
                loop_end_frame = ins_word(&ins[ip]) & 0xFFF;
                loop_start_tick = ticks; have_lst = 1;
            }
            int guard = 0, stopped = 0;
            while (frame == loop_end_frame) {
                if (++guard > 100000) goto slow_free;   /* (Python raises RuntimeError) */
                Ins *c = &ins[ip];
                if (c->op == OP_KEY) {
                    for (Py_ssize_t k = 0; k < c->nkeys; k++) {
                        KeyBone *bb = &kb[c->key0 + k];
                        for (int i = 0; i < 9; i++) {
                            if (!(bb->mask & (1 << i))) continue;
                            int64_t val = bb->vals[i], div = bb->div;
                            int64_t q = (int64_t)((double)val / (double)div);   /* int(val / div) */
                            int64_t r = val - q * div;
                            int64_t *m = M[bb->bone * 9 + i];
                            m[0] = q; m[1] = llabs(r);
                            if (r) { m[4] = r > 0 ? 1 : -1; m[2] = m[3] = div; }
                        }
                    }
                    ip++;
                } else if (c->op == OP_LOOP_START) {
                    loop_count = c->count;
                    ip++;
                    loop_start = ip;
                    loop_start_tick = ticks; have_lst = 1;
                } else if (c->op == OP_LOOP_END) {
                    if (loop_count != 0xFF) loop_count = (loop_count - 1) & 0xFF;
                    if (loop_count == 0) ip++;
                    else {
                        int infinite = loop_count == 0xFF;
                        if (infinite && inf_tick < 0) { inf_tick = ticks; inf_target = c->jump; }
                        if (infinite) { running = 0; stopped = 1; break; }
                        frame = c->jump;
                        ip = loop_start;
                    }
                } else if (c->op == OP_TEX || c->op == OP_SOUND) {
                    PyObject *e = Py_BuildValue("(nOO)", sample, c->op == OP_TEX ? s_tex : s_sound, c->obj);
                    if (!e || PyList_Append(events, e) < 0) { Py_XDECREF(e); goto error; }
                    Py_DECREF(e);
                    ip++;
                } else break;                   /* 'end' */
                if (ip > n_ins) goto slow_free;
                loop_end_frame = ins_word(&ins[ip]) & 0xFFF;
            }
            if (!stopped) {
                if (frame == frame_count) running = 0;
                else frame = s16i(frame + 1);
            }
            /* ---- play(): root motion and the snapshot */
            for (int i = 0; i < 3; i++) root[i] += base[i];
            PyObject *snap = PyList_New(nb);
            if (!snap) goto error;
            for (Py_ssize_t b = 0; b < nb; b++) {
                PyObject *v = PyList_New(9);
                if (!v) { Py_DECREF(snap); goto error; }
                PyList_SET_ITEM(snap, b, v);
                for (int j = 0; j < 9; j++) {
                    PyObject *x = PyLong_FromLongLong(b == 0 && j >= 6 ? root[j - 6] : P[b * 9 + j]);
                    if (!x) { Py_DECREF(snap); goto error; }
                    PyList_SET_ITEM(v, j, x);
                }
            }
            if (PyList_Append(out, snap) < 0) { Py_DECREF(snap); goto error; }
            Py_DECREF(snap);
            ntick++;
        }
        /* ---- loop_sample() */
        PyObject *ls = Py_None;
        Py_INCREF(ls);
        if (inf_tick >= 0) {
            Py_ssize_t start = have_lst && loop_start_tick ? loop_start_tick : 1;
            for (Py_ssize_t tt = start; tt <= inf_tick; tt++)
                if (frames[tt - 1] == inf_target) { Py_DECREF(ls); ls = PyLong_FromSsize_t(tt - 1); break; }
            if (!ls) goto error;
        }
        PyObject *res = Py_BuildValue("(NNN)", out, ls, events);
        out = events = NULL;
        Py_XDECREF(instrs); Py_XDECREF(pose0);
        PyMem_Free(ins); PyMem_Free(kb); PyMem_Free(P); PyMem_Free(M); PyMem_Free(frames);
        return res;
    }
error:
    Py_XDECREF(instrs); Py_XDECREF(pose0); Py_XDECREF(out); Py_XDECREF(events);
    PyMem_Free(ins); PyMem_Free(kb); PyMem_Free(P); PyMem_Free(M); PyMem_Free(frames);
    return NULL;
slow_free:
    Py_XDECREF(instrs); Py_XDECREF(pose0); Py_XDECREF(out); Py_XDECREF(events);
    PyMem_Free(ins); PyMem_Free(kb); PyMem_Free(P); PyMem_Free(M); PyMem_Free(frames);
slow:
    return call_fallback("play", args, nargs, kwnames);
}

/* ------------------------------------------------------------------ mmd.Anim: parse and build (bytes, integers only) */
static PyObject *s_tail, *s_end, *s_key, *s_loop_start, *s_loop_end, *s_src, *s_size, *s_dst, *s_bank, *s_note;

static inline int rd_u16(const unsigned char *b, Py_ssize_t n, int64_t p, int64_t *out)
{
    if (p < 0 || p + 2 > n) return 0;
    *out = b[p] | (b[p + 1] << 8); return 1;
}
static inline int rd_i16(const unsigned char *b, Py_ssize_t n, int64_t p, int64_t *out)
{
    if (!rd_u16(b, n, p, out)) return 0;
    if (*out >= 0x8000) *out -= 0x10000;
    return 1;
}

/* exact int (not bool) that fits int64 */
static int get_i64(PyObject *o, int64_t *out)
{
    if (!PyLong_CheckExact(o)) return 0;
    int overflow;
    long long v = PyLong_AsLongLongAndOverflow(o, &overflow);
    if (overflow || (v == -1 && PyErr_Occurred())) { PyErr_Clear(); return 0; }
    *out = v; return 1;
}

#define NEW_INT(var, v) do { if (!((var) = PyLong_FromLongLong(v))) goto error; } while (0)

/* anim_parse(d, start, end, nbones): Anim._parse's fields as (frame_count, has_scale, pose, instrs, tail, p), or None
   where the Python one is to run (anything it would raise on, or arguments outside the plain case) */
static PyObject *
py_anim_parse(PyObject *self, PyObject *const *args, Py_ssize_t nargs)
{
    if (nargs != 4) Py_RETURN_NONE;
    int64_t start, end, nbones;
    if (!get_i64(args[1], &start) || !get_i64(args[2], &end) || !get_i64(args[3], &nbones)) Py_RETURN_NONE;
    Py_buffer view;
    if (PyObject_GetBuffer(args[0], &view, PyBUF_SIMPLE) < 0) { PyErr_Clear(); Py_RETURN_NONE; }
    const unsigned char *b = view.buf;
    Py_ssize_t n = view.len;
    PyObject *pose = NULL, *instrs = NULL, *res = NULL, *ins = NULL, *t = NULL;
    int ok = 0;                       /* 1: done; 0: hand to Python */
    if (start < 0 || end < 0 || end > n) goto done;
    int64_t w0, p, w;
    if (!rd_u16(b, n, start, &w0)) goto done;
    int per = (w0 & 0x8000) ? 9 : 6;
    p = start + 2;
    if (!(pose = PyList_New(0)) || !(instrs = PyList_New(0))) goto error;
    for (int64_t k = 0; k < nbones - 1; k++) {
        if (p + 2 * per > n) goto done;
        PyObject *row = PyList_New(per);
        if (!row) goto error;
        for (int j = 0; j < per; j++) {
            int64_t v = 0; rd_i16(b, n, p + 2 * j, &v);
            PyObject *o = PyLong_FromLongLong(v);
            if (!o) { Py_DECREF(row); goto error; }
            PyList_SET_ITEM(row, j, o);
        }
        int r = PyList_Append(pose, row); Py_DECREF(row);
        if (r < 0) goto error;
        p += 2 * per;
    }
    while (p + 2 <= end) {
        rd_u16(b, n, p, &w);
        int op = (int)(w >> 12);
        if (w == 0) {
            if (!(ins = Py_BuildValue("{sO}", "op", s_end))) goto error;
            if (PyList_Append(instrs, ins) < 0) goto error;
            Py_CLEAR(ins); p += 2;
            break;
        }
        if (op == 0) {
            PyObject *bones = PyList_New(0), *fr;
            if (!bones) goto error;
            NEW_INT(fr, w & 0xFFF);
            ins = PyDict_New();
            if (!ins || PyDict_SetItem(ins, s_op, s_key) < 0 || PyDict_SetItem(ins, s_frame, fr) < 0
                || PyDict_SetItem(ins, s_bones, bones) < 0) { Py_DECREF(bones); Py_DECREF(fr); goto error; }
            Py_DECREF(fr); Py_DECREF(bones);
            p += 2;
            while (p + 2 <= end) {
                int64_t bw, div;
                rd_u16(b, n, p, &bw);
                if (!(bw & 0x8000)) break;
                if (!rd_i16(b, n, p + 2, &div)) goto done;
                p += 4;
                PyObject *vals = PyDict_New(), *bd = NULL, *o1 = NULL, *o2 = NULL;
                if (!vals) goto error;
                for (int c = 0; c < 9; c++) {
                    if (bw & (0x4000 >> c)) {
                        int64_t v;
                        if (!rd_i16(b, n, p, &v)) { Py_DECREF(vals); goto done; }
                        PyObject *o = PyLong_FromLongLong(v);
                        if (!o || PyDict_SetItem(vals, s_ch[c], o) < 0) { Py_XDECREF(o); Py_DECREF(vals); goto error; }
                        Py_DECREF(o); p += 2;
                    }
                }
                o1 = PyLong_FromLongLong(bw & 0x3F); o2 = PyLong_FromLongLong(div); bd = PyDict_New();
                int bad = !o1 || !o2 || !bd || PyDict_SetItem(bd, s_bone, o1) < 0 || PyDict_SetItem(bd, s_div, o2) < 0
                          || PyDict_SetItem(bd, s_vals, vals) < 0
                          || PyList_Append(PyDict_GetItem(ins, s_bones), bd) < 0;
                Py_XDECREF(o1); Py_XDECREF(o2); Py_XDECREF(bd); Py_DECREF(vals);
                if (bad) goto error;
            }
        } else if (op == 1) {
            if (!(ins = Py_BuildValue("{sOsLsL}", "op", s_loop_start, "count", (long long)(w & 0xFF), "raw", (long long)w)))
                goto error;
            p += 2;
        } else if (op == 2) {
            int64_t j;
            if (!rd_u16(b, n, p + 2, &j)) goto done;
            if (!(ins = Py_BuildValue("{sOsLsL}", "op", s_loop_end, "frame", (long long)(w & 0xFFF), "jump", (long long)j)))
                goto error;
            p += 4;
        } else if (op == 3) {
            int64_t a1, a2, a3;
            if (!rd_u16(b, n, p + 2, &a1) || !rd_u16(b, n, p + 4, &a2) || !rd_u16(b, n, p + 6, &a3)) goto done;
            if (!(ins = Py_BuildValue("{sOsLs(LL)s(LL)s(LL)}", "op", s_tex, "frame", (long long)(w & 0xFFF),
                                      "src", (long long)(a1 >> 8), (long long)(a1 & 0xFF),
                                      "size", (long long)(a2 >> 8), (long long)(a2 & 0xFF),
                                      "dst", (long long)(a3 >> 8), (long long)(a3 & 0xFF)))) goto error;
            p += 8;
        } else if (op == 4) {
            int64_t a1;
            if (!rd_u16(b, n, p + 2, &a1)) goto done;
            if (!(ins = Py_BuildValue("{sOsLsLsL}", "op", s_sound, "frame", (long long)(w & 0xFFF),
                                      "bank", (long long)(a1 >> 8), "note", (long long)(a1 & 0xFF)))) goto error;
            p += 4;
        } else
            goto done;                /* unknown opcode: Python raises its ValueError */
        if (PyList_Append(instrs, ins) < 0) goto error;
        Py_CLEAR(ins);
    }
    {
        int64_t lo = p < n ? p : n, hi = end;
        t = PyBytes_FromStringAndSize((const char *)b + lo, hi > lo ? hi - lo : 0);
        if (!t) goto error;
        res = Py_BuildValue("(LOOOOL)", (long long)(w0 & 0x7FFF), (w0 & 0x8000) ? Py_True : Py_False, pose, instrs,
                            t, (long long)p);
        if (!res) goto error;
        ok = 1;
    }
    goto done;
error:
    PyBuffer_Release(&view);
    Py_XDECREF(pose); Py_XDECREF(instrs); Py_XDECREF(ins); Py_XDECREF(t);
    return NULL;
done:
    PyBuffer_Release(&view);
    Py_XDECREF(pose); Py_XDECREF(instrs); Py_XDECREF(ins); Py_XDECREF(t);
    if (ok) return res;
    Py_RETURN_NONE;
}

/* the little-endian buffer anim_build writes */
typedef struct { unsigned char *b; Py_ssize_t n, cap; } Out;
static int out_u16(Out *o, int64_t v, int is_signed)
{
    if (is_signed ? (v < -0x8000 || v > 0x7FFF) : (v < 0 || v > 0xFFFF)) return 0;
    if (o->n + 2 > o->cap) {
        Py_ssize_t cap = o->cap ? o->cap * 2 : 1024;
        unsigned char *nb = PyMem_Realloc(o->b, cap);
        if (!nb) return -1;
        o->b = nb; o->cap = cap;
    }
    o->b[o->n++] = v & 0xFF; o->b[o->n++] = (v >> 8) & 0xFF;
    return 1;
}
/* a dict's int field: 1, or 0 (missing, not an exact int, too big: Python's way) */
static int fld(PyObject *d, PyObject *key, int64_t *v)
{
    PyObject *o = PyDict_GetItemWithError(d, key);
    if (!o) { PyErr_Clear(); return 0; }
    return get_i64(o, v);
}
static int pair(PyObject *d, PyObject *key, int64_t *a, int64_t *b)
{
    PyObject *o = PyDict_GetItemWithError(d, key);
    if (!o) { PyErr_Clear(); return 0; }
    if (!(PyTuple_CheckExact(o) || PyList_CheckExact(o)) || PySequence_Fast_GET_SIZE(o) != 2) return 0;
    PyObject **it = PySequence_Fast_ITEMS(o);
    return get_i64(it[0], a) && get_i64(it[1], b);
}
static int op_is(PyObject *op, const char *s) { return PyUnicode_CompareWithASCIIString(op, s) == 0; }

/* anim_build(anim): Anim.build(anim) */
static PyObject *
py_anim_build(PyObject *self, PyObject *anim)
{
    Out o = {NULL, 0, 0};
    PyObject *fc = NULL, *hs = NULL, *pose = NULL, *instrs = NULL, *tail = NULL, *res = NULL;
    int r = 0;
#define W(v, sg) do { r = out_u16(&o, (v), (sg)); if (r < 0) goto error; if (!r) goto slow; } while (0)
    if (!(fc = PyObject_GetAttr(anim, s_frame_count)) || !(hs = PyObject_GetAttr(anim, s_has_scale))
        || !(pose = PyObject_GetAttr(anim, s_pose)) || !(instrs = PyObject_GetAttr(anim, s_instrs))
        || !(tail = PyObject_GetAttr(anim, s_tail))) { PyErr_Clear(); goto slow; }
    int64_t v, v2;
    int scale = PyObject_IsTrue(hs);
    if (scale < 0) { PyErr_Clear(); goto slow; }
    if (!get_i64(fc, &v)) goto slow;
    W(v | (scale ? 0x8000 : 0), 0);
    if (!PyList_CheckExact(pose) || !PyList_CheckExact(instrs) || !PyBytes_CheckExact(tail)) goto slow;
    for (Py_ssize_t i = 0; i < PyList_GET_SIZE(pose); i++) {
        PyObject *row = PyList_GET_ITEM(pose, i);
        if (!(PyList_CheckExact(row) || PyTuple_CheckExact(row))) goto slow;
        for (Py_ssize_t j = 0; j < PySequence_Fast_GET_SIZE(row); j++) {
            if (!get_i64(PySequence_Fast_ITEMS(row)[j], &v)) goto slow;
            W(v, 1);
        }
    }
    for (Py_ssize_t i = 0; i < PyList_GET_SIZE(instrs); i++) {
        PyObject *ins = PyList_GET_ITEM(instrs, i);
        if (!PyDict_CheckExact(ins)) goto slow;
        PyObject *op = PyDict_GetItemWithError(ins, s_op);
        if (!op) { PyErr_Clear(); goto slow; }
        if (!PyUnicode_CheckExact(op)) goto slow;
        if (op_is(op, "end")) { W(0, 0); }
        else if (op_is(op, "key")) {
            if (!fld(ins, s_frame, &v)) goto slow;
            W(v, 0);
            PyObject *bones = PyDict_GetItemWithError(ins, s_bones);
            if (!bones) { PyErr_Clear(); goto slow; }
            if (!(PyList_CheckExact(bones) || PyTuple_CheckExact(bones))) goto slow;
            for (Py_ssize_t k = 0; k < PySequence_Fast_GET_SIZE(bones); k++) {
                PyObject *bd = PySequence_Fast_ITEMS(bones)[k];
                if (!PyDict_CheckExact(bd)) goto slow;
                PyObject *vals = PyDict_GetItemWithError(bd, s_vals);
                if (!vals) { PyErr_Clear(); goto slow; }
                if (!PyDict_CheckExact(vals)) goto slow;
                int64_t m = 0, bone, div;
                for (int c = 0; c < 9; c++) {
                    int has = PyDict_Contains(vals, s_ch[c]);
                    if (has < 0) goto error;
                    if (has) m |= 0x4000 >> c;
                }
                if (!fld(bd, s_bone, &bone) || !fld(bd, s_div, &div)) goto slow;
                W(0x8000 | m | bone, 0);
                W(div, 1);
                for (int c = 0; c < 9; c++) {
                    PyObject *x = PyDict_GetItemWithError(vals, s_ch[c]);
                    if (!x) { if (PyErr_Occurred()) goto error; continue; }
                    if (!get_i64(x, &v)) goto slow;
                    W(v, 1);
                }
            }
        } else if (op_is(op, "loop_start")) {
            if (!fld(ins, s_count, &v)) goto slow;          /* evaluated before .get('raw') looks */
            PyObject *raw = PyDict_GetItemWithError(ins, s_raw);
            if (raw) { if (!get_i64(raw, &v2)) goto slow; }
            else { if (PyErr_Occurred()) goto error; v2 = 0x1000 | v; }
            W(v2, 0);
        } else if (op_is(op, "loop_end")) {
            if (!fld(ins, s_frame, &v) || !fld(ins, s_jump, &v2)) goto slow;
            W(0x2000 | v, 0); W(v2, 0);
        } else if (op_is(op, "tex")) {
            int64_t sx, sy, w, hh, dx, dy;
            if (!pair(ins, s_src, &sx, &sy) || !pair(ins, s_size, &w, &hh) || !pair(ins, s_dst, &dx, &dy)) goto slow;
            if (!fld(ins, s_frame, &v)) goto slow;
            if (sx < 0 || sx > (1 << 20) || w < 0 || w > (1 << 20) || dx < 0 || dx > (1 << 20)) goto slow;
            W(0x3000 | v, 0); W(sx << 8 | sy, 0); W(w << 8 | hh, 0); W(dx << 8 | dy, 0);
        } else if (op_is(op, "sound")) {
            int64_t bank, note;
            if (!fld(ins, s_frame, &v) || !fld(ins, s_bank, &bank) || !fld(ins, s_note, &note)) goto slow;
            if (bank < 0 || bank > (1 << 20)) goto slow;
            W(0x4000 | v, 0); W(bank << 8 | note, 0);
        }
    }
#undef W
    {
        Py_ssize_t tl = PyBytes_GET_SIZE(tail);
        res = PyBytes_FromStringAndSize(NULL, o.n + tl);
        if (!res) goto error;
        if (o.n) memcpy(PyBytes_AS_STRING(res), o.b, o.n);
        memcpy(PyBytes_AS_STRING(res) + o.n, PyBytes_AS_STRING(tail), tl);
    }
    PyMem_Free(o.b);
    Py_XDECREF(fc); Py_XDECREF(hs); Py_XDECREF(pose); Py_XDECREF(instrs); Py_XDECREF(tail);
    return res;
error:
    PyMem_Free(o.b);
    Py_XDECREF(fc); Py_XDECREF(hs); Py_XDECREF(pose); Py_XDECREF(instrs); Py_XDECREF(tail);
    return NULL;
slow:
    PyMem_Free(o.b);
    Py_XDECREF(fc); Py_XDECREF(hs); Py_XDECREF(pose); Py_XDECREF(instrs); Py_XDECREF(tail);
    return call_fallback("anim_build", &anim, 1, NULL);
}

/* ------------------------------------------------------------------ dwmap requant searches */

/* an exact int (not bool) in [-lim, lim] */
static int rq_int(PyObject *o, int64_t lim, int64_t *out)
{
    int64_t v;
    if (!get_i64(o, &v) || v < -lim || v > lim) return 0;
    *out = v;
    return 1;
}

/* three ints of a tuple or list of exactly three */
static int rq_rgb(PyObject *o, int64_t lim, int64_t *a, int64_t *b, int64_t *c)
{
    PyObject **it;
    if (PyTuple_CheckExact(o)) { if (PyTuple_GET_SIZE(o) != 3) return 0; it = &PyTuple_GET_ITEM(o, 0); }
    else if (PyList_CheckExact(o)) { if (PyList_GET_SIZE(o) != 3) return 0; it = ((PyListObject *)o)->ob_item; }
    else return 0;
    return rq_int(it[0], lim, a) && rq_int(it[1], lim, b) && rq_int(it[2], lim, c);
}

/* bisect.bisect_left over a list of ints */
static int rq_bisect(PyObject *a, int64_t x, int64_t lim, Py_ssize_t *out)
{
    Py_ssize_t lo = 0, hi = PyList_GET_SIZE(a);
    while (lo < hi) {
        Py_ssize_t mid = (lo + hi) / 2;
        int64_t v;
        if (!rq_int(PyList_GET_ITEM(a, mid), lim, &v)) return 0;
        if (v < x) lo = mid + 1; else hi = mid;
    }
    *out = lo;
    return 1;
}

#define RQ_LIM 4096          /* Requant: every distance stays under its first best, 1 << 30 */
#define RQ_PIX(o, v) (rq_int((o), 255, &(v)) && (v) >= 0)

/* requant(rows, reds, r, g, b): Requant.__call__'s search (no cache), or NotImplemented where Python is to run */
static PyObject *
py_requant(PyObject *self, PyObject *const *args, Py_ssize_t nargs)
{
    int64_t r, g, b;
    if (nargs != 5 || !PyList_CheckExact(args[0]) || !PyList_CheckExact(args[1])
        || !RQ_PIX(args[2], r) || !RQ_PIX(args[3], g) || !RQ_PIX(args[4], b)) goto slow;
    PyObject *rows = args[0], *reds = args[1];
    Py_ssize_t n = PyList_GET_SIZE(rows), lo, hi;
    if (PyList_GET_SIZE(reds) != n || !rq_bisect(reds, r, RQ_LIM, &hi)) goto slow;
    lo = hi - 1;
    int64_t best = (int64_t)1 << 30, v = 0;
    int has_v = 0;
    for (;;) {
        Py_ssize_t j;
        int64_t rl = 0, rh = 0;
        if (lo >= 0 && !rq_int(PyList_GET_ITEM(reds, lo), RQ_LIM, &rl)) goto slow;
        if (hi < n && !rq_int(PyList_GET_ITEM(reds, hi), RQ_LIM, &rh)) goto slow;
        if (lo >= 0 && (hi >= n || r - rl < rh - r)) { j = lo; lo--; }
        else if (hi < n) { j = hi; hi++; }
        else break;
        PyObject *row = PyList_GET_ITEM(rows, j);
        if (!PyTuple_CheckExact(row) || PyTuple_GET_SIZE(row) != 4) goto slow;
        int64_t pr, i, pg, pb;
        if (!rq_int(PyTuple_GET_ITEM(row, 0), RQ_LIM, &pr) || !rq_int(PyTuple_GET_ITEM(row, 1), RQ_LIM, &i)
            || !rq_int(PyTuple_GET_ITEM(row, 2), RQ_LIM, &pg) || !rq_int(PyTuple_GET_ITEM(row, 3), RQ_LIM, &pb)) goto slow;
        int64_t dd = (pr - r) * (pr - r) * 3;
        if (dd > best) break;
        dd += (pg - g) * (pg - g) * 4;
        if (dd > best) continue;
        dd += (pb - b) * (pb - b) * 2;
        if (dd < best || (dd == best && has_v && i < v)) { best = dd; v = i; has_v = 1; }
        else if (dd == best && !has_v) goto slow;       /* (Python: i < None raises) */
    }
    if (!has_v) Py_RETURN_NONE;
    return PyLong_FromLongLong(v);
slow:
    PyErr_Clear();
    Py_RETURN_NOTIMPLEMENTED;
}

#define RT_LIM 65536

/* a float, or an int a double holds exactly */
static int rq_real(PyObject *o, double *out)
{
    if (PyFloat_CheckExact(o)) { *out = PyFloat_AS_DOUBLE(o); return 1; }
    int64_t v;
    if (!rq_int(o, (int64_t)1 << 53, &v)) return 0;
    *out = (double)v;
    return 1;
}

/* round(x) clamped to 0..255, as apply_model; 0 where round() would raise */
static int rq_round255(double x, int64_t *out)
{
    if (!isfinite(x)) return 0;
    double y = nearbyint(x);            /* round(): half to even, the default rounding mode */
    *out = y < 0 ? 0 : y > 255 ? 255 : (int64_t)y;
    return 1;
}

/* requant_times(bands, order, lm, band, r, g, b): RequantTimes.__call__'s search (no cache), or NotImplemented */
static PyObject *
py_requant_times(PyObject *self, PyObject *const *args, Py_ssize_t nargs)
{
    int64_t r, g, b, bw;
    int64_t (*tg)[3] = NULL;
    if (nargs != 7 || !PyList_CheckExact(args[0]) || !PyList_CheckExact(args[1]) || !PyList_CheckExact(args[2])
        || !rq_int(args[3], 256, &bw) || bw <= 0
        || !RQ_PIX(args[4], r) || !RQ_PIX(args[5], g) || !RQ_PIX(args[6], b)) goto slow;
    PyObject *bands = args[0], *order = args[1], *lm = args[2];
    Py_ssize_t nt = PyList_GET_SIZE(lm);
    if (!(tg = PyMem_Malloc(sizeof *tg * (nt ? nt : 1)))) return PyErr_NoMemory();
    double y = (double)(r + g + b) / 3.0;
    for (Py_ssize_t k = 0; k < nt; k++) {
        PyObject *m = PyList_GET_ITEM(lm, k);
        double g0, g1, g2, s;
        if (!PyTuple_CheckExact(m) || PyTuple_GET_SIZE(m) != 4 || !rq_real(PyTuple_GET_ITEM(m, 0), &g0)
            || !rq_real(PyTuple_GET_ITEM(m, 1), &g1) || !rq_real(PyTuple_GET_ITEM(m, 2), &g2)
            || !rq_real(PyTuple_GET_ITEM(m, 3), &s)) goto slow;
        if (!rq_round255(g0 * (y + s * ((double)r - y)), &tg[k][0]) || !rq_round255(g1 * (y + s * ((double)g - y)), &tg[k][1])
            || !rq_round255(g2 * (y + s * ((double)b - y)), &tg[k][2])) goto slow;
    }
    int64_t oi = r / bw;                /* r >= 0: floor division */
    if (oi >= PyList_GET_SIZE(order)) goto slow;
    PyObject *ord = PyList_GET_ITEM(order, oi);
    if (!PyList_CheckExact(ord)) goto slow;
    int64_t best = (int64_t)1 << 60, v = -1;
    Py_ssize_t nb = PyList_GET_SIZE(bands);
    for (Py_ssize_t q = 0; q < PyList_GET_SIZE(ord); q++) {
        int64_t band, lo_r, hi_r;
        if (!rq_int(PyList_GET_ITEM(ord, q), RT_LIM, &band) || band < 0 || band >= nb) goto slow;
        PyObject *bt = PyList_GET_ITEM(bands, band);
        if (!PyTuple_CheckExact(bt) || PyTuple_GET_SIZE(bt) != 4) goto slow;
        PyObject *gs = PyTuple_GET_ITEM(bt, 0), *items = PyTuple_GET_ITEM(bt, 1);
        if (!PyList_CheckExact(gs) || !PyList_CheckExact(items)) goto slow;
        if (PyList_GET_SIZE(gs) == 0) continue;
        if (!rq_int(PyTuple_GET_ITEM(bt, 2), RT_LIM, &lo_r) || !rq_int(PyTuple_GET_ITEM(bt, 3), RT_LIM, &hi_r)) goto slow;
        int64_t dr = r < lo_r ? lo_r - r : r > hi_r ? r - hi_r : 0;
        if (dr * dr * 6 > best) continue;
        Py_ssize_t n = PyList_GET_SIZE(gs), lo, hi;
        if (PyList_GET_SIZE(items) != n || !rq_bisect(gs, g, RT_LIM, &hi)) goto slow;
        lo = hi - 1;
        for (;;) {
            Py_ssize_t j;
            int64_t gl = 0, gh = 0;
            if (lo >= 0 && !rq_int(PyList_GET_ITEM(gs, lo), RT_LIM, &gl)) goto slow;
            if (hi < n && !rq_int(PyList_GET_ITEM(gs, hi), RT_LIM, &gh)) goto slow;
            if (lo >= 0 && (hi >= n || g - gl < gh - g)) { j = lo; lo--; }
            else if (hi < n) { j = hi; hi++; }
            else break;
            int64_t gj;
            if (!rq_int(PyList_GET_ITEM(gs, j), RT_LIM, &gj)) goto slow;
            int64_t dg = gj - g;
            if (dg * dg * 8 > best) break;
            PyObject *it = PyList_GET_ITEM(items, j);
            if (!PyTuple_CheckExact(it) || PyTuple_GET_SIZE(it) != 3) goto slow;
            int64_t i, pr, pg, pb;
            if (!rq_int(PyTuple_GET_ITEM(it, 0), RT_LIM, &i) || !rq_rgb(PyTuple_GET_ITEM(it, 1), RT_LIM, &pr, &pg, &pb)) goto slow;
            (void)pg;
            PyObject *others = PyTuple_GET_ITEM(it, 2);
            if (!PyTuple_CheckExact(others)) goto slow;
            int64_t dd = 2 * ((pr - r) * (pr - r) * 3 + dg * dg * 4 + (pb - b) * (pb - b) * 2);
            if (dd > best) continue;
            Py_ssize_t no = PyTuple_GET_SIZE(others), nz = no < nt ? no : nt, k;
            for (k = 0; k < nz; k++) {
                int64_t qr, qg, qb;
                if (!rq_rgb(PyTuple_GET_ITEM(others, k), RT_LIM, &qr, &qg, &qb)) goto slow;
                dd += (qr - tg[k][0]) * (qr - tg[k][0]) * 3 + (qg - tg[k][1]) * (qg - tg[k][1]) * 4
                    + (qb - tg[k][2]) * (qb - tg[k][2]) * 2;
                if (dd > best) break;
            }
            if (k < nz) continue;
            /* (zip stops at the shorter; an unpacking error of a longer others' next item is never reached) */
            if (dd < best || (dd == best && i < v)) { best = dd; v = i; }
        }
    }
    PyMem_Free(tg);
    if (v < 0) Py_RETURN_NONE;
    return PyLong_FromLongLong(v);
slow:
    PyMem_Free(tg);
    PyErr_Clear();
    Py_RETURN_NOTIMPLEMENTED;
}

/* ------------------------------------------------------------------ maps/reach.py _flood */

#define FL_SPAN 10000                     /* -5000 <= x, z < 5000 */
#define FL_BIG ((int64_t)1 << 40)

static int64_t fl_col(int64_t x) { return x >= 0 ? x / 100 + 50 : 49 - (-x) / 100; }
static int64_t fl_row(int64_t z) { return z >= 0 ? 49 - z / 100 : 50 + (-z) / 100; }
static int64_t fl_fdiv2(int64_t v) { return v >= 0 ? v / 2 : -((-v + 1) / 2); }
static int fl_in(int64_t x, int64_t z) { return -5000 <= x && x < 5000 && -5000 <= z && z < 5000; }
static size_t fl_bit(int64_t x, int64_t z) { return (size_t)(x + 5000) * FL_SPAN + (size_t)(z + 5000); }
#define FL_GET(bm, i) ((bm)[(i) >> 3] & (1u << ((i) & 7)))
#define FL_SET(bm, i) ((bm)[(i) >> 3] |= (unsigned char)(1u << ((i) & 7)))

/* a 2-tuple of exact ints within +-FL_BIG */
static int fl_pt(PyObject *o, int64_t *x, int64_t *z)
{
    if (!PyTuple_CheckExact(o) || PyTuple_GET_SIZE(o) != 2) return 0;
    return get_i64(PyTuple_GET_ITEM(o, 0), x) && get_i64(PyTuple_GET_ITEM(o, 1), z)
        && *x > -FL_BIG && *x < FL_BIG && *z > -FL_BIG && *z < FL_BIG;
}

/* marks a set's in-range points: 1; 0 when an item is not a plain int point (floats compare equal to ints); -1 on an error */
static int fl_mark(PyObject *set, unsigned char *bm)
{
    PyObject *it = PyObject_GetIter(set), *key;
    if (!it) return -1;
    while ((key = PyIter_Next(it))) {
        int64_t x, z;
        int ok = fl_pt(key, &x, &z);
        Py_DECREF(key);
        if (!ok) { Py_DECREF(it); return 0; }
        if (fl_in(x, z)) FL_SET(bm, fl_bit(x, z));
    }
    Py_DECREF(it);
    return PyErr_Occurred() ? -1 : 1;
}

/* flood(blk, boxes, q, seen, r, step): reach._flood with boxes (a set), done in place on q (emptied) and seen (the same
   points added in the same order); NotImplemented, with nothing touched, for anything else */
static PyObject *
py_flood(PyObject *self, PyObject *const *args, Py_ssize_t nargs)
{
    PyObject *blk, *boxes, *q, *seen;
    int64_t r, step;
    unsigned char *sbm = NULL, *bbm = NULL;
    int64_t *qu = NULL;
    PyObject *deque_type = NULL, *tmp = NULL;
    if (nargs != 6) goto slow;
    blk = args[0]; boxes = args[1]; q = args[2]; seen = args[3];
    if (!PyList_CheckExact(blk) || PyList_GET_SIZE(blk) < 10000 || !PySet_CheckExact(boxes) || !PySet_CheckExact(seen)
        || !get_i64(args[4], &r) || !get_i64(args[5], &step) || r < -1000000 || r > 1000000
        || step < -1000000 || step > 1000000) goto slow;
    {   /* q: exactly a collections.deque */
        PyObject *coll = PyImport_ImportModule("collections");
        if (!coll) goto error;
        deque_type = PyObject_GetAttrString(coll, "deque");
        Py_DECREF(coll);
        if (!deque_type) goto error;
        if ((PyObject *)Py_TYPE(q) != deque_type) goto slow;
        PyObject *ml = PyObject_GetAttrString(q, "maxlen");
        if (!ml) goto error;
        int unbounded = ml == Py_None;
        Py_DECREF(ml);
        if (!unbounded) goto slow;
    }
    /* blocked tiles, as prefix counts along each column (pcol) and row (prow) */
    static int64_t pcol[100 * 101], prow[100 * 101];
    unsigned char bl[10000];
    for (int i = 0; i < 10000; i++) {
        PyObject *o = PyList_GET_ITEM(blk, i);
        if (o == Py_True) bl[i] = 1;
        else if (o == Py_False) bl[i] = 0;
        else { int64_t v; if (!get_i64(o, &v)) goto slow; bl[i] = v != 0; }
    }
    for (int e = 0; e < 100; e++) {
        int64_t a = 0, b = 0, o = e * 101;
        pcol[o] = prow[o] = 0;
        for (int t = 0; t < 100; t++) {
            if (bl[t * 100 + e]) a++;
            if (bl[e * 100 + t]) b++;
            pcol[o + t + 1] = a; prow[o + t + 1] = b;
        }
    }
    size_t nbytes = (size_t)FL_SPAN * FL_SPAN / 8;
    if (!(sbm = PyMem_Calloc(nbytes, 1)) || !(bbm = PyMem_Calloc(nbytes, 1))) { PyErr_NoMemory(); goto error; }
    int m1 = fl_mark(seen, sbm), m2 = m1 == 1 ? fl_mark(boxes, bbm) : m1;
    if (m1 < 0 || m2 < 0) goto error;
    if (!m1 || !m2) goto slow;
    Py_ssize_t nq = PyObject_Size(q);
    if (nq < 0) goto error;
    size_t cap = (size_t)nq + 1024, head = 0, tail = 0;
    if (!(qu = PyMem_Malloc(cap * 2 * sizeof *qu))) { PyErr_NoMemory(); goto error; }
    {
        PyObject *it = PyObject_GetIter(q), *o;
        if (!it) goto error;
        while ((o = PyIter_Next(it))) {
            int64_t x, z;
            int ok = fl_pt(o, &x, &z);
            Py_DECREF(o);
            if (!ok || tail >= cap) { Py_DECREF(it); goto slow; }
            qu[2 * tail] = x; qu[2 * tail + 1] = z; tail++;
        }
        Py_DECREF(it);
        if (PyErr_Occurred()) goto error;
    }
    /* from here on q and seen change: no more hand-backs */
    if (!(tmp = PyObject_CallMethod(q, "clear", NULL))) goto error;
    Py_CLEAR(tmp);
    int64_t h = fl_fdiv2(r);
    static const int moves[4][2] = {{1, 0}, {-1, 0}, {0, 1}, {0, -1}};
    while (head < tail) {
        int64_t x = qu[2 * head], z = qu[2 * head + 1];
        head++;
        int64_t xi[4] = {fl_col(x + r), fl_col(x - r), fl_col(x - h), fl_col(x + h)};
        int64_t zi[4] = {fl_row(z + r), fl_row(z - r), fl_row(z + h), fl_row(z - h)};
        for (int k = 0; k < 4; k++) {
            int dx = moves[k][0], dz = moves[k][1];
            int64_t nx = x + dx * step, nz = z + dz * step;
            if (!fl_in(nx, nz)) continue;
            size_t bit = fl_bit(nx, nz);
            if (FL_GET(sbm, bit) || FL_GET(bbm, bit)) continue;
            int64_t e, a, b;
            const int64_t *pre;
            if (dx) { e = dx > 0 ? xi[0] : xi[1]; a = zi[2]; b = zi[3]; pre = pcol; }
            else { e = dz > 0 ? zi[0] : zi[1]; a = xi[2]; b = xi[3]; pre = prow; }
            if (a <= b && (!(0 <= e && e < 100) || a < 0 || b > 99 || pre[e * 101 + b + 1] != pre[e * 101 + a])) continue;
            FL_SET(sbm, bit);
            PyObject *n = PyTuple_New(2), *ox = PyLong_FromLongLong(nx), *oz = PyLong_FromLongLong(nz);
            if (!n || !ox || !oz) { Py_XDECREF(n); Py_XDECREF(ox); Py_XDECREF(oz); goto error; }
            PyTuple_SET_ITEM(n, 0, ox); PyTuple_SET_ITEM(n, 1, oz);
            int rr = PySet_Add(seen, n);
            Py_DECREF(n);
            if (rr < 0) goto error;
            if (tail >= cap) {
                size_t nc = cap * 2;
                int64_t *g = PyMem_Realloc(qu, nc * 2 * sizeof *qu);
                if (!g) { PyErr_NoMemory(); goto error; }
                qu = g; cap = nc;
            }
            qu[2 * tail] = nx; qu[2 * tail + 1] = nz; tail++;
        }
    }
    PyMem_Free(sbm); PyMem_Free(bbm); PyMem_Free(qu); Py_XDECREF(deque_type);
    Py_RETURN_NONE;
slow:
    PyMem_Free(sbm); PyMem_Free(bbm); PyMem_Free(qu); Py_XDECREF(deque_type);
    PyErr_Clear();
    Py_RETURN_NOTIMPLEMENTED;
error:
    PyMem_Free(sbm); PyMem_Free(bbm); PyMem_Free(qu); Py_XDECREF(deque_type);
    return NULL;
}

/* ------------------------------------------------------------------ mmd.bone_matrices */

typedef struct { Num m[16]; int state; } BoneM;      /* state 0 unseen, 1 in progress, 2 done */

/* get(b) of bone_matrices: 1 done, 0 hand to Python, -1 error */
static int
bm_get(Trig *t, PyObject *skel, PyObject *pose, BoneM *out, Py_ssize_t nb, Py_ssize_t b, int depth)
{
    if (out[b].state == 2) return 1;
    if (out[b].state == 1 || depth > 900) return 0;           /* a cycle: RecursionError in Python */
    out[b].state = 1;
    if (b >= PyList_GET_SIZE(pose)) return 0;
    PyObject *v = PyList_GET_ITEM(pose, b);
    if (!(PyList_CheckExact(v) || PyTuple_CheckExact(v)) || PySequence_Fast_GET_SIZE(v) < 9) return 0;
    PyObject **vv = PySequence_Fast_ITEMS(v);
    Num n[9];
    for (int k = 0; k < 9; k++) if (!get_num(vv[k], &n[k])) return 0;
    PyObject *sk = PyList_GET_ITEM(skel, b);
    if (!PyTuple_CheckExact(sk) || PyTuple_GET_SIZE(sk) < 2) return 0;
    int64_t par;
    if (!get_i64(PyTuple_GET_ITEM(sk, 1), &par) || par >= nb) return 0;
    double R[9];
    if (rot3(t, dbl(n[3]), dbl(n[4]), dbl(n[5]), R) < 0) return -1;
    Num L[16];
    for (int i = 0; i < 3; i++) {
        for (int j = 0; j < 3; j++) L[i * 4 + j] = fnum(R[i * 3 + j] * dbl(n[j]) / 4096.0);
        L[i * 4 + 3] = n[6 + i];
    }
    for (int j = 0; j < 4; j++) { L[12 + j].is_int = 1; L[12 + j].i = j == 3; L[12 + j].d = j == 3; }
    if (par >= 0) {
        int r = bm_get(t, skel, pose, out, nb, (Py_ssize_t)par, depth + 1);
        if (r <= 0) return r;
        const Num *a = out[par].m;
        Num p[4];
        for (int i = 0; i < 4; i++)
            for (int j = 0; j < 4; j++) {
                for (int k = 0; k < 4; k++) if (!num_mul(a[i * 4 + k], L[k * 4 + j], &p[k])) return 0;
                if (!py_sum(p, 4, &out[b].m[i * 4 + j])) return 0;
            }
    } else memcpy(out[b].m, L, sizeof L);
    out[b].state = 2;
    return 1;
}

/* bone_matrices(skel, pose): mmd.bone_matrices' list of 4x4 matrices, or None for the Python one */
static PyObject *
py_bone_matrices(PyObject *self, PyObject *const *args, Py_ssize_t nargs)
{
    if (nargs != 2 || !PyList_CheckExact(args[0]) || !PyList_CheckExact(args[1])) Py_RETURN_NONE;
    PyObject *skel = args[0], *pose = args[1];
    Py_ssize_t nb = PyList_GET_SIZE(skel);
    Trig t;
    if (trig_now(&t, 0) < 0) return NULL;
    BoneM *out = PyMem_Calloc(nb ? nb : 1, sizeof *out);
    if (!out) return PyErr_NoMemory();
    PyObject *res = NULL;
    for (Py_ssize_t b = 0; b < nb; b++) {
        int r = bm_get(&t, skel, pose, out, nb, b, 0);
        if (r < 0) goto done;
        if (r == 0) { PyErr_Clear(); res = Py_None; Py_INCREF(res); goto done; }
    }
    if (!(res = PyList_New(nb))) goto done;
    for (Py_ssize_t b = 0; b < nb; b++) {
        PyObject *m = matrix_obj(out[b].m, 4, 4);
        if (!m) { Py_CLEAR(res); goto done; }
        PyList_SET_ITEM(res, b, m);
    }
done:
    PyMem_Free(out);
    return res;
}

/* ------------------------------------------------------------------ mmd._tick_momentum */

static int ptr_cmp(const void *a, const void *b)
{
    uintptr_t x = *(const uintptr_t *)a, y = *(const uintptr_t *)b;
    return x < y ? -1 : x > y;
}

#define TM_LIM ((int64_t)1 << 58)

/* tick_momentum(P, M, nb): mmd._tick_momentum in place, or NotImplemented with nothing touched (anything but distinct
   lists of ints within +-2**58) */
static PyObject *
py_tick_momentum(PyObject *self, PyObject *const *args, Py_ssize_t nargs)
{
    int64_t nb, v;
    uintptr_t *ids = NULL;
    if (nargs != 3 || !PyList_CheckExact(args[0]) || !PyList_CheckExact(args[1]) || !get_i64(args[2], &nb)) goto slow;
    PyObject *P = args[0], *M = args[1];
    if (nb < 0) nb = 0;
    if (nb > PyList_GET_SIZE(P) || nb > PyList_GET_SIZE(M)) goto slow;
    if (!(ids = PyMem_Malloc(sizeof *ids * (size_t)(nb * 10 + 1)))) return PyErr_NoMemory();
    Py_ssize_t nid = 0;
    for (int64_t b = 0; b < nb; b++) {              /* check everything first */
        PyObject *Pb = PyList_GET_ITEM(P, b), *Mb = PyList_GET_ITEM(M, b);
        if (!PyList_CheckExact(Pb) || PyList_GET_SIZE(Pb) != 9 || !PyList_CheckExact(Mb) || PyList_GET_SIZE(Mb) != 9)
            goto slow;
        ids[nid++] = (uintptr_t)Pb;
        for (int j = 0; j < 9; j++) {
            PyObject *m = PyList_GET_ITEM(Mb, j);
            if (!get_i64(PyList_GET_ITEM(Pb, j), &v) || v < -TM_LIM || v > TM_LIM) goto slow;
            if (!PyList_CheckExact(m) || PyList_GET_SIZE(m) != 5) goto slow;
            ids[nid++] = (uintptr_t)m;
            for (int k = 0; k < 5; k++)
                if (!get_i64(PyList_GET_ITEM(m, k), &v) || v < -TM_LIM || v > TM_LIM) goto slow;
        }
    }
    qsort(ids, (size_t)nid, sizeof *ids, ptr_cmp);  /* a list met twice would see its own update: Python's */
    for (Py_ssize_t i = 1; i < nid; i++) if (ids[i] == ids[i - 1]) goto slow;
    PyMem_Free(ids); ids = NULL;
    for (int64_t b = 0; b < nb; b++) {
        PyObject *Pb = PyList_GET_ITEM(P, b), *Mb = PyList_GET_ITEM(M, b);
        for (int j = 0; j < 9; j++) {
            PyObject *m = PyList_GET_ITEM(Mb, j);
            int64_t m0 = 0, m1 = 0, m2 = 0, m3 = 0, m4 = 0, p = 0;
            get_i64(PyList_GET_ITEM(m, 0), &m0); get_i64(PyList_GET_ITEM(m, 1), &m1);
            if (m0 == 0 && m1 == 0) continue;
            if (b == 0 && j >= 6) break;
            get_i64(PyList_GET_ITEM(Pb, j), &p);
            v = p + m0;
            if (m1) {
                get_i64(PyList_GET_ITEM(m, 2), &m2); get_i64(PyList_GET_ITEM(m, 3), &m3); get_i64(PyList_GET_ITEM(m, 4), &m4);
                m3 -= m1;
                if (m3 <= 0) { m3 += m2; v += m4; }
                PyObject *o = PyLong_FromLongLong(m3);
                if (!o) return NULL;
                PyList_SetItem(m, 3, o);
            }
            if (3 <= j && j < 6) v = s16i(v);
            PyObject *o = PyLong_FromLongLong(v);
            if (!o) return NULL;
            PyList_SetItem(Pb, j, o);
        }
    }
    Py_RETURN_NONE;
slow:
    PyMem_Free(ids);
    PyErr_Clear();
    Py_RETURN_NOTIMPLEMENTED;
}

/* ------------------------------------------------------------------ mediancut.quantize */

typedef struct { int r, g, b; int64_t n; } McEnt;
typedef struct {
    int *cols; Py_ssize_t ncols; int64_t count, volume;
    int l, r, has_rg; int rg[3][2];
} McBox;
typedef struct { McBox *box; int nbox, cap; McEnt *te; int *tmp; } Mc;

static uint32_t mc_hash(int64_t r, int64_t g, int64_t b)
{
    return (uint32_t)(((r * 463) ^ ((g << 8) * 10069) ^ ((b << 16) * 64997)) & 0xFFFFFFFF);
}

static int mc_new(Mc *m, int *cols, Py_ssize_t ncols, int64_t count)
{
    if (m->nbox == m->cap) {
        int nc = m->cap ? m->cap * 2 : 64;
        McBox *g = PyMem_Realloc(m->box, sizeof *g * nc);
        if (!g) return -1;
        m->box = g; m->cap = nc;
    }
    McBox *b = &m->box[m->nbox];
    memset(b, 0, sizeof *b);
    b->cols = cols; b->ncols = ncols; b->count = count; b->volume = -1; b->l = b->r = -1;
    return m->nbox++;
}

static void mc_bounds(Mc *m, McBox *b)
{
    if (b->has_rg) return;
    for (int a = 0; a < 3; a++) { b->rg[a][0] = -1; b->rg[a][1] = 256; }
    for (Py_ssize_t k = 0; k < b->ncols; k++) {
        McEnt *e = &m->te[b->cols[k]];
        int v[3] = {e->r, e->g, e->b};
        for (int a = 0; a < 3; a++) {
            if (v[a] > b->rg[a][0]) b->rg[a][0] = v[a];
            if (v[a] < b->rg[a][1]) b->rg[a][1] = v[a];
        }
    }
    b->has_rg = 1;
}

static int64_t mc_volume(Mc *m, McBox *b)
{
    if (b->volume < 0) {
        if (!b->ncols) b->volume = 0;
        else {
            mc_bounds(m, b);
            int64_t v = 1;
            for (int a = 0; a < 3; a++) v *= b->rg[a][0] - b->rg[a][1] + 1;
            b->volume = v;
        }
    }
    return b->volume;
}

static int mc_val(McEnt *e, int a) { return a == 0 ? e->r : a == 1 ? e->g : e->b; }

/* _split: 1 done, 0 where Python raises (a box with no colours) */
static int mc_split(Mc *m, int bi)
{
    McBox *node = &m->box[bi];
    Py_ssize_t nc = node->ncols;
    if (!nc) return 0;
    mc_bounds(m, node);
    static const int w[3] = {77, 150, 29};
    int64_t f[3];
    for (int a = 0; a < 3; a++) f[a] = (int64_t)(node->rg[a][0] - node->rg[a][1]) * w[a];
    int axis = 0;
    for (int i = 1; i < 3; i++) if (f[axis] < f[i]) axis = i;
    /* sorted(cols, key=axis, reverse=True): stable, by value high to low (a counting sort) */
    Py_ssize_t start[257] = {0};
    for (Py_ssize_t k = 0; k < nc; k++) start[255 - mc_val(&m->te[node->cols[k]], axis) + 1]++;
    for (int v = 0; v < 256; v++) start[v + 1] += start[v];
    for (Py_ssize_t k = 0; k < nc; k++) { int c = node->cols[k]; m->tmp[start[255 - mc_val(&m->te[c], axis)]++] = c; }
    int *cols = node->cols;                          /* the box's own slice, sorted in place */
    memcpy(cols, m->tmp, sizeof *cols * nc);
    int64_t left = 0, n0 = 0;
    Py_ssize_t i = 0;
    while (i < nc) {
        left += m->te[cols[i]].n; n0 += m->te[cols[i]].n; i++;
        if (left * 2 > node->count) break;
    }
    if (i < nc) {
        int v = mc_val(&m->te[cols[i - 1]], axis);
        while (i < nc && mc_val(&m->te[cols[i]], axis) == v) { n0 += m->te[cols[i]].n; i++; }
    }
    Py_ssize_t cut = i;
    if (cut == nc) {
        int v = mc_val(&m->te[cols[nc - 1]], axis);
        Py_ssize_t j = nc;
        while (j > 0 && mc_val(&m->te[cols[j - 1]], axis) == v) j--;
        cut = j; n0 = 0;
        for (Py_ssize_t k = 0; k < j; k++) n0 += m->te[cols[k]].n;
    }
    int64_t count = node->count;
    int l = mc_new(m, cols, cut, n0);
    if (l < 0) return -1;
    int r = mc_new(m, cols + cut, nc - cut, count - n0);
    if (r < 0) return -1;
    node = &m->box[bi];
    node->l = l; node->r = r; node->cols = NULL; node->ncols = 0;
    return 1;
}

/* QuantHeap.c on box indices, [1..n], cf = count difference */
typedef struct { int *h; int n, cap; } McHeap;
static int mh_add(McHeap *hp, Mc *m, int v)
{
    if (hp->n + 2 > hp->cap) {
        int nc = hp->cap ? hp->cap * 2 : 64;
        int *g = PyMem_Realloc(hp->h, sizeof *g * nc);
        if (!g) return -1;
        hp->h = g; hp->cap = nc;
    }
    int *h = hp->h, k = ++hp->n;
    while (k != 1) {
        if (m->box[v].count - m->box[h[k / 2]].count <= 0) break;
        h[k] = h[k / 2];
        k >>= 1;
    }
    h[k] = v;
    return 0;
}
static int mh_remove(McHeap *hp, Mc *m)
{
    int *h = hp->h, n = hp->n;
    if (!n) return -1;
    int top = h[1], v = h[n];
    n--; hp->n = n;
    int k = 1;
    while (k * 2 <= n) {
        int l = k * 2;
        if (l < n && m->box[h[l]].count - m->box[h[l + 1]].count < 0) l++;
        if (m->box[v].count - m->box[h[l]].count > 0) break;
        h[k] = h[l];
        k = l;
    }
    if (n) h[k] = v;
    return top;
}

/* colour -> slot, open addressing on rgb24 */
typedef struct { int32_t *key; int32_t *val; size_t mask; } McMap;
static int mm_init(McMap *mp, size_t n)
{
    size_t cap = 64;
    while (cap < n * 2) cap <<= 1;
    mp->mask = cap - 1;
    mp->key = PyMem_Malloc(sizeof *mp->key * cap);
    mp->val = PyMem_Malloc(sizeof *mp->val * cap);
    if (!mp->key || !mp->val) return -1;
    memset(mp->key, 0xFF, sizeof *mp->key * cap);
    return 0;
}
static int32_t *mm_slot(McMap *mp, int32_t key, int *found)
{
    size_t i = ((uint32_t)key * 2654435761u) & mp->mask;
    while (mp->key[i] != -1 && mp->key[i] != key) i = (i + 1) & mp->mask;
    *found = mp->key[i] == key;
    mp->key[i] = key;
    return &mp->val[i];
}

typedef struct { int64_t d; int i; } McOrd;
static int mo_cmp(const void *a, const void *b)
{
    const McOrd *x = a, *y = b;
    return x->d < y->d ? -1 : x->d > y->d ? 1 : x->i - y->i;
}

static int mc_annotate(Mc *m, int bi, int *box_of, int *entries)
{
    McBox *b = &m->box[bi];
    if (b->l >= 0) {
        int l = b->l, r = b->r;
        if (mc_annotate(m, l, box_of, entries) < 0) return -1;
        return mc_annotate(m, r, box_of, entries);
    }
    for (Py_ssize_t k = 0; k < b->ncols; k++) box_of[b->cols[k]] = *entries;
    if (b->ncols) (*entries)++;
    return 0;
}

/* mediancut_quantize(pixels, colors): mediancut.quantize's (palette, indices), or None for the Python one */
static PyObject *
py_mediancut(PyObject *self, PyObject *const *args, Py_ssize_t nargs)
{
    int64_t colors;
    if (nargs != 2 || !(PyList_CheckExact(args[0]) || PyTuple_CheckExact(args[0])) || !get_i64(args[1], &colors)
        || colors < 1 || colors > 900)              /* (annotate recurses as deep as the splits: Python's limit) */
        Py_RETURN_NONE;
    PyObject *pixels = args[0];
    Py_ssize_t npx = PySequence_Fast_GET_SIZE(pixels);
    PyObject **pv = PySequence_Fast_ITEMS(pixels);
    if (!npx) Py_RETURN_NONE;
    PyObject *res = NULL;
    int ok = 0;
    int32_t *pix_c = PyMem_Malloc(sizeof *pix_c * npx);    /* each pixel's distinct colour */
    int32_t *dc_rgb = PyMem_Malloc(sizeof *dc_rgb * npx);  /* distinct colours, first seen first */
    int64_t *dc_n = PyMem_Malloc(sizeof *dc_n * npx);
    int32_t *dc_t = PyMem_Malloc(sizeof *dc_t * npx);      /* its table entry */
    int32_t *dc_v = PyMem_Malloc(sizeof *dc_v * npx);      /* its palette index */
    McEnt *te = PyMem_Malloc(sizeof *te * npx);
    int *cols = PyMem_Malloc(sizeof *cols * npx), *tmp = PyMem_Malloc(sizeof *tmp * npx), *box_of = PyMem_Malloc(sizeof *box_of * npx);
    McMap cmap = {0}, tmap = {0};
    Mc m = {0};
    McHeap hp = {0};
    int64_t (*sums)[4] = NULL;
    int (*pal)[3] = NULL;
    int64_t *dist = NULL;
    int *order = NULL;
    McOrd *ord = NULL;
    if (!pix_c || !dc_rgb || !dc_n || !dc_t || !dc_v || !te || !cols || !tmp || !box_of
        || mm_init(&cmap, npx) < 0 || mm_init(&tmap, npx) < 0) { PyErr_NoMemory(); goto done; }
    Py_ssize_t nd = 0;
    for (Py_ssize_t k = 0; k < npx; k++) {
        PyObject *p = pv[k];
        if (!(PyTuple_CheckExact(p) || PyList_CheckExact(p)) || PySequence_Fast_GET_SIZE(p) != 3) { ok = 1; goto done; }
        PyObject **it = PySequence_Fast_ITEMS(p);
        int64_t c[3];
        for (int a = 0; a < 3; a++)
            if (!get_i64(it[a], &c[a]) || c[a] < 0 || c[a] > 255) { ok = 1; goto done; }
        int32_t key = (int32_t)(c[0] << 16 | c[1] << 8 | c[2]), found;
        int32_t *slot = mm_slot(&cmap, key, &found);
        if (!found) { *slot = (int32_t)nd; dc_rgb[nd] = key; dc_n[nd] = 0; nd++; }
        dc_n[*slot]++;
        pix_c[k] = *slot;
    }
    Py_ssize_t nt = 0;                                       /* the hash table: first colour of each hash */
    for (Py_ssize_t d = 0; d < nd; d++) {
        int r = dc_rgb[d] >> 16, g = (dc_rgb[d] >> 8) & 255, b = dc_rgb[d] & 255;
        uint32_t h = mc_hash(r, g, b);
        int32_t found, *slot;
        /* (the map takes int32 keys != -1: hash 0xFFFFFFFF goes to Python) */
        if (h == 0xFFFFFFFFu) { ok = 1; goto done; }
        slot = mm_slot(&tmap, (int32_t)h, &found);
        if (!found) { *slot = (int32_t)nt; te[nt].r = r; te[nt].g = g; te[nt].b = b; te[nt].n = 0; nt++; }
        te[*slot].n += dc_n[d];
        dc_t[d] = *slot;
    }
    if (nt > 65536) { ok = 1; goto done; }                    /* Python raises */
    for (Py_ssize_t k = 0; k < nt; k++) cols[k] = (int)k;
    m.te = te; m.tmp = tmp;
    int root = mc_new(&m, cols, nt, npx);
    if (root < 0 || mh_add(&hp, &m, root) < 0) { PyErr_NoMemory(); goto done; }
    int64_t n = colors;
    for (;;) {
        n--;
        if (!n) break;
        int b;
        for (;;) {
            b = mh_remove(&hp, &m);
            if (b < 0) break;
            if (mc_volume(&m, &m.box[b]) != 1) break;
        }
        if (b < 0) break;
        int r = mc_split(&m, b);
        if (r < 0) { PyErr_NoMemory(); goto done; }
        if (!r) { ok = 1; goto done; }
        if (mh_add(&hp, &m, m.box[b].l) < 0 || mh_add(&hp, &m, m.box[b].r) < 0) { PyErr_NoMemory(); goto done; }
    }
    int npal = 0;
    if (mc_annotate(&m, root, box_of, &npal) < 0) goto done;
    if (!(sums = PyMem_Calloc(npal ? npal : 1, sizeof *sums)) || !(pal = PyMem_Malloc(sizeof *pal * (npal ? npal : 1)))
        || !(dist = PyMem_Malloc(sizeof *dist * (size_t)(npal ? npal : 1) * (npal ? npal : 1)))
        || !(order = PyMem_Malloc(sizeof *order * (size_t)(npal ? npal : 1) * (npal ? npal : 1)))
        || !(ord = PyMem_Malloc(sizeof *ord * (npal ? npal : 1)))) { PyErr_NoMemory(); goto done; }
    for (Py_ssize_t d = 0; d < nd; d++) {
        int64_t *s = sums[box_of[dc_t[d]]];
        s[0] += (int64_t)(dc_rgb[d] >> 16) * dc_n[d]; s[1] += (int64_t)((dc_rgb[d] >> 8) & 255) * dc_n[d];
        s[2] += (int64_t)(dc_rgb[d] & 255) * dc_n[d]; s[3] += dc_n[d];
    }
    for (int e = 0; e < npal; e++)
        for (int a = 0; a < 3; a++) pal[e][a] = (int)(0.5 + (double)sums[e][a] / (double)sums[e][3]);
    for (int a = 0; a < npal; a++) {
        for (int b = 0; b < npal; b++) {
            int64_t x = pal[a][0] - pal[b][0], y = pal[a][1] - pal[b][1], z = pal[a][2] - pal[b][2];
            dist[(size_t)a * npal + b] = x * x + y * y + z * z;
            ord[b].d = dist[(size_t)a * npal + b]; ord[b].i = b;
        }
        qsort(ord, npal, sizeof *ord, mo_cmp);
        for (int b = 0; b < npal; b++) order[(size_t)a * npal + b] = ord[b].i;
    }
    for (Py_ssize_t d = 0; d < nd; d++) {
        int pr = dc_rgb[d] >> 16, pg = (dc_rgb[d] >> 8) & 255, pb = dc_rgb[d] & 255;
        int box = box_of[dc_t[d]];
        int64_t x = pal[box][0] - pr, y = pal[box][1] - pg, z = pal[box][2] - pb;
        int64_t best = x * x + y * y + z * z, limit = best << 2;
        int v = box;
        const int64_t *row = dist + (size_t)box * npal;
        const int *o = order + (size_t)box * npal;
        for (int k = 0; k < npal; k++) {
            int j = o[k];
            if (row[j] > limit) break;
            x = pal[j][0] - pr; y = pal[j][1] - pg; z = pal[j][2] - pb;
            int64_t dd = x * x + y * y + z * z;
            if (dd < best) { best = dd; v = j; }
        }
        dc_v[d] = v;
    }
    PyObject *pl = PyList_New(npal), *idx = NULL;
    if (!pl) goto done;
    for (int e = 0; e < npal; e++) {
        PyObject *t = Py_BuildValue("(iii)", pal[e][0], pal[e][1], pal[e][2]);
        if (!t) { Py_DECREF(pl); goto done; }
        PyList_SET_ITEM(pl, e, t);
    }
    if (!(idx = PyList_New(npx))) { Py_DECREF(pl); goto done; }
    PyObject **small = PyMem_Malloc(sizeof *small * (npal ? npal : 1));
    if (!small) { Py_DECREF(pl); Py_DECREF(idx); PyErr_NoMemory(); goto done; }
    for (int e = 0; e < npal; e++) small[e] = NULL;
    for (Py_ssize_t k = 0; k < npx; k++) {
        int v = dc_v[pix_c[k]];
        if (!small[v] && !(small[v] = PyLong_FromLong(v))) break;
        Py_INCREF(small[v]);
        PyList_SET_ITEM(idx, k, small[v]);
    }
    int failed = PyErr_Occurred() != NULL;
    for (int e = 0; e < npal; e++) Py_XDECREF(small[e]);
    PyMem_Free(small);
    if (failed) { Py_DECREF(pl); Py_DECREF(idx); goto done; }
    res = PyTuple_Pack(2, pl, idx);
    Py_DECREF(pl); Py_DECREF(idx);
done:
    PyMem_Free(pix_c); PyMem_Free(dc_rgb); PyMem_Free(dc_n); PyMem_Free(dc_t); PyMem_Free(dc_v); PyMem_Free(te);
    PyMem_Free(cols); PyMem_Free(tmp); PyMem_Free(box_of); PyMem_Free(cmap.key); PyMem_Free(cmap.val);
    PyMem_Free(tmap.key); PyMem_Free(tmap.val); PyMem_Free(m.box); PyMem_Free(hp.h); PyMem_Free(sums); PyMem_Free(pal);
    PyMem_Free(dist); PyMem_Free(order); PyMem_Free(ord);
    if (ok) { PyErr_Clear(); Py_RETURN_NONE; }
    return res;
}

/* ------------------------------------------------------------------ dwmap._png_unfilter */

/* png_unfilter(raw, h, stride, bpp): dwmap._png_unfilter's rows, or None for the Python one (short data, odd arguments) */
static PyObject *
py_png_unfilter(PyObject *self, PyObject *const *args, Py_ssize_t nargs)
{
    int64_t h, stride, bpp;
    if (nargs != 4 || !get_i64(args[1], &h) || !get_i64(args[2], &stride) || !get_i64(args[3], &bpp)
        || h < 0 || stride < 0 || bpp < 1 || h > ((int64_t)1 << 24) || stride > ((int64_t)1 << 28)) Py_RETURN_NONE;
    Py_buffer view;
    if (PyObject_GetBuffer(args[0], &view, PyBUF_SIMPLE) < 0) { PyErr_Clear(); Py_RETURN_NONE; }
    const unsigned char *raw = view.buf;
    if ((int64_t)view.len < h * (stride + 1)) { PyBuffer_Release(&view); Py_RETURN_NONE; }
    PyObject *rows = PyList_New(h);
    unsigned char *zero = PyMem_Calloc(stride ? stride : 1, 1);
    if (!rows || !zero) { Py_XDECREF(rows); PyMem_Free(zero); PyBuffer_Release(&view); return PyErr_NoMemory(); }
    const unsigned char *prev = zero;
    int64_t o = 0, nb = bpp < stride ? bpp : stride;
    for (int64_t y = 0; y < h; y++) {
        int f = raw[o];
        PyObject *ba = PyByteArray_FromStringAndSize((const char *)raw + o + 1, stride);
        if (!ba) { Py_DECREF(rows); PyMem_Free(zero); PyBuffer_Release(&view); return NULL; }
        unsigned char *cur = (unsigned char *)PyByteArray_AS_STRING(ba);
        o += 1 + stride;
        if (f == 1) {
            for (int64_t x = nb; x < stride; x++) cur[x] = (unsigned char)(cur[x] + cur[x - bpp]);
        } else if (f == 2) {
            for (int64_t x = 0; x < stride; x++) cur[x] = (unsigned char)(cur[x] + prev[x]);
        } else if (f == 3) {
            for (int64_t x = 0; x < stride; x++) {
                int a = x >= bpp ? cur[x - bpp] : 0;
                cur[x] = (unsigned char)(cur[x] + (a + prev[x]) / 2);
            }
        } else if (f == 4) {
            for (int64_t x = 0; x < stride; x++) {
                int a = x >= bpp ? cur[x - bpp] : 0, b = prev[x], c = x >= bpp ? prev[x - bpp] : 0;
                int pa = b - c, pb = a - c, pc = pa + pb;
                if (pa < 0) pa = -pa;
                if (pb < 0) pb = -pb;
                if (pc < 0) pc = -pc;
                cur[x] = (unsigned char)(cur[x] + (pa <= pb && pa <= pc ? a : pb <= pc ? b : c));
            }
        }
        PyList_SET_ITEM(rows, y, ba);
        prev = cur;
    }
    PyMem_Free(zero);
    PyBuffer_Release(&view);
    return rows;
}

/* ------------------------------------------------------------------ mmd._motion_ids, _repeat_runs, _moving */

#define EN_LIM ((int64_t)1 << 62)

static int en_int(PyObject *o, int64_t *v) { return get_i64(o, v) && *v > -EN_LIM && *v < EN_LIM; }

/* motion_ids(samples, n): mmd._motion_ids, or None */
static PyObject *
py_motion_ids(PyObject *self, PyObject *const *args, Py_ssize_t nargs)
{
    int64_t n;
    if (nargs != 2 || !PyList_CheckExact(args[0]) || !get_i64(args[1], &n) || n < 0 || n >= PyList_GET_SIZE(args[0]))
        Py_RETURN_NONE;
    PyObject *samples = args[0];
    /* every sample: a list of lists of ints; flattened with each bone's offset */
    Py_ssize_t ns = n + 1;
    int64_t **flat = PyMem_Calloc(ns, sizeof *flat);
    Py_ssize_t **boff = PyMem_Calloc(ns, sizeof *boff), *nbone = PyMem_Calloc(ns, sizeof *nbone);
    int64_t *keys = NULL;                 /* each id's key: its length then its values, at kpos[id] */
    Py_ssize_t *kpos = NULL, *table = NULL, nkeys = 0, kcap = 0, klen = 0, kposcap = 0;
    PyObject *res = NULL;
    int fallback = 0;
    if (!flat || !boff || !nbone) { PyErr_NoMemory(); goto done; }
    for (Py_ssize_t i = 0; i < ns; i++) {
        PyObject *s = PyList_GET_ITEM(samples, i);
        if (!PyList_CheckExact(s)) { fallback = 1; goto done; }
        Py_ssize_t nb = PyList_GET_SIZE(s), tot = 0;
        if (!(boff[i] = PyMem_Malloc(sizeof **boff * (nb + 1)))) { PyErr_NoMemory(); goto done; }
        nbone[i] = nb;
        for (Py_ssize_t b = 0; b < nb; b++) {
            PyObject *bl = PyList_GET_ITEM(s, b);
            if (!PyList_CheckExact(bl)) { fallback = 1; goto done; }
            boff[i][b] = tot; tot += PyList_GET_SIZE(bl);
        }
        boff[i][nb] = tot;
        if (!(flat[i] = PyMem_Malloc(sizeof **flat * (tot ? tot : 1)))) { PyErr_NoMemory(); goto done; }
        for (Py_ssize_t b = 0; b < nb; b++) {
            PyObject *bl = PyList_GET_ITEM(s, b);
            for (Py_ssize_t j = 0; j < PyList_GET_SIZE(bl); j++)
                if (!en_int(PyList_GET_ITEM(bl, j), &flat[i][boff[i][b] + j])) { fallback = 1; goto done; }
        }
    }
    size_t tcap = 64;
    while (tcap < (size_t)ns * 2) tcap <<= 1;
    if (!(table = PyMem_Malloc(sizeof *table * tcap))) { PyErr_NoMemory(); goto done; }
    for (size_t k = 0; k < tcap; k++) table[k] = -1;
    if (!(res = PyList_New(ns))) goto done;
    Py_INCREF(Py_None); PyList_SET_ITEM(res, 0, Py_None);
    int64_t *d = NULL;
    Py_ssize_t dcap = 0;
    for (Py_ssize_t i = 1; i < ns; i++) {
        Py_ssize_t nb = nbone[i] < nbone[i - 1] ? nbone[i] : nbone[i - 1], len = 0;
        Py_ssize_t need = boff[i][nbone[i]];
        if (need + 1 > dcap) {
            int64_t *g = PyMem_Realloc(d, sizeof *d * (need + 1));
            if (!g) { PyMem_Free(d); Py_CLEAR(res); PyErr_NoMemory(); goto done; }
            d = g; dcap = need + 1;
        }
        uint64_t h = 1469598103934665603ULL;
        for (Py_ssize_t b = 0; b < nb; b++) {
            Py_ssize_t l0 = boff[i][b + 1] - boff[i][b], l1 = boff[i - 1][b + 1] - boff[i - 1][b], l = l0 < l1 ? l0 : l1;
            for (Py_ssize_t j = 0; j < l; j++) {
                int64_t v = flat[i][boff[i][b] + j] - flat[i - 1][boff[i - 1][b] + j];
                d[len++] = v;
                h = (h ^ (uint64_t)v) * 1099511628211ULL;
            }
        }
        h = (h ^ (uint64_t)len) * 1099511628211ULL;
        size_t k = (size_t)(h ^ (h >> 29)) & (tcap - 1);
        Py_ssize_t id = -1;
        while (table[k] >= 0) {
            const int64_t *key = keys + kpos[table[k]];
            if (key[0] == len && !memcmp(key + 1, d, sizeof *d * len)) { id = table[k]; break; }
            k = (k + 1) & (tcap - 1);
        }
        if (id < 0) {
            if (klen + len + 1 > kcap) {
                Py_ssize_t nc = (kcap + len + 1) * 2;
                int64_t *g = PyMem_Realloc(keys, sizeof *g * nc);
                if (!g) { PyMem_Free(d); Py_CLEAR(res); PyErr_NoMemory(); goto done; }
                keys = g; kcap = nc;
            }
            if (nkeys + 1 > kposcap) {
                Py_ssize_t nc = kposcap ? kposcap * 2 : 64;
                Py_ssize_t *g = PyMem_Realloc(kpos, sizeof *g * nc);
                if (!g) { PyMem_Free(d); Py_CLEAR(res); PyErr_NoMemory(); goto done; }
                kpos = g; kposcap = nc;
            }
            kpos[nkeys] = klen;
            keys[klen] = len; memcpy(keys + klen + 1, d, sizeof *d * len); klen += len + 1;
            id = nkeys++;
            table[k] = id;
        }
        PyObject *o = PyLong_FromSsize_t(id);
        if (!o) { PyMem_Free(d); Py_CLEAR(res); goto done; }
        PyList_SET_ITEM(res, i, o);
    }
    PyMem_Free(d);
done:
    if (flat) for (Py_ssize_t i = 0; i < ns; i++) PyMem_Free(flat[i]);
    if (boff) for (Py_ssize_t i = 0; i < ns; i++) PyMem_Free(boff[i]);
    PyMem_Free(flat); PyMem_Free(boff); PyMem_Free(nbone); PyMem_Free(keys); PyMem_Free(kpos); PyMem_Free(table);
    if (fallback) { Py_XDECREF(res); PyErr_Clear(); Py_RETURN_NONE; }
    return res;
}

/* repeat_runs(timeline, n, max_period): mmd._repeat_runs, or None */
static PyObject *
py_repeat_runs(PyObject *self, PyObject *const *args, Py_ssize_t nargs)
{
    int64_t n, maxp;
    if (nargs != 3 || !PyList_CheckExact(args[0]) || !get_i64(args[1], &n) || !get_i64(args[2], &maxp)) Py_RETURN_NONE;
    PyObject *tl = args[0];
    Py_ssize_t L = PyList_GET_SIZE(tl);
    int64_t *t = PyMem_Malloc(sizeof *t * (L ? L : 1));
    if (!t) return PyErr_NoMemory();
    for (Py_ssize_t i = 0; i < L; i++)
        if (!get_i64(PyList_GET_ITEM(tl, i), &t[i])) { PyMem_Free(t); Py_RETURN_NONE; }
    int64_t half = n >= 0 ? n / 2 : -((-n + 1) / 2), top = maxp < half ? maxp : half;
    PyObject *runs = PyList_New(0);
    if (!runs) { PyMem_Free(t); return NULL; }
#define RUN(a, b) do { if ((b) - (a) >= p) { PyObject *x = Py_BuildValue("(LLL)", (long long)p, (long long)(a), (long long)((b) - (a))); \
        if (!x || PyList_Append(runs, x) < 0) { Py_XDECREF(x); Py_DECREF(runs); PyMem_Free(t); return NULL; } Py_DECREF(x); } } while (0)
    for (int64_t p = 1; p <= top; p++) {
        int64_t m = L - p, start = -1;
        for (int64_t i = 0; i < m; i++) {
            if (t[i] == t[i + p]) { if (start < 0) start = i; }
            else if (start >= 0) { RUN(start, i); start = -1; }
        }
        if (start >= 0) RUN(start, n - p);
    }
#undef RUN
    PyMem_Free(t);
    return runs;
}

/* moving(samples, b, n): mmd._moving's (chans, Vs), or None */
static PyObject *
py_moving(PyObject *self, PyObject *const *args, Py_ssize_t nargs)
{
    int64_t b, n;
    if (nargs != 3 || !(PyList_CheckExact(args[0]) || PyTuple_CheckExact(args[0])) || !get_i64(args[1], &b)
        || !get_i64(args[2], &n) || b < 0 || n < 0 || n >= PySequence_Fast_GET_SIZE(args[0])) Py_RETURN_NONE;
    PyObject **sv = PySequence_Fast_ITEMS(args[0]);
    Py_ssize_t ns = n + 1;
    PyObject **bl = PyMem_Malloc(sizeof *bl * ns);
    if (!bl) return PyErr_NoMemory();
    for (Py_ssize_t i = 0; i < ns; i++) {
        PyObject *s = sv[i];
        if (!(PyList_CheckExact(s) || PyTuple_CheckExact(s)) || b >= PySequence_Fast_GET_SIZE(s)) goto slow;
        PyObject *x = PySequence_Fast_ITEMS(s)[b];
        if (!(PyList_CheckExact(x) || PyTuple_CheckExact(x)) || PySequence_Fast_GET_SIZE(x) < 9) goto slow;
        int64_t v;
        for (int j = 0; j < 9; j++) if (!get_i64(PySequence_Fast_ITEMS(x)[j], &v)) goto slow;
        bl[i] = x;
    }
    PyObject *chans = PyList_New(0), *Vs = PyList_New(0);
    if (!chans || !Vs) goto error;
    for (int j = 0; j < 9; j++) {
        int64_t v0 = 0, v = 0;
        get_i64(PySequence_Fast_ITEMS(bl[0])[j], &v0);
        int moves = 0;
        for (Py_ssize_t i = 1; i < ns && !moves; i++) { get_i64(PySequence_Fast_ITEMS(bl[i])[j], &v); moves = v != v0; }
        if (!moves) continue;
        PyObject *V = PyList_New(ns), *J = PyLong_FromLong(j);
        if (!V || !J) { Py_XDECREF(V); Py_XDECREF(J); goto error; }
        for (Py_ssize_t i = 0; i < ns; i++) {
            PyObject *o = PySequence_Fast_ITEMS(bl[i])[j];
            Py_INCREF(o);
            PyList_SET_ITEM(V, i, o);
        }
        int r = PyList_Append(chans, J) < 0 || PyList_Append(Vs, V) < 0;
        Py_DECREF(J); Py_DECREF(V);
        if (r) goto error;
    }
    PyMem_Free(bl);
    PyObject *res = PyTuple_Pack(2, chans, Vs);
    Py_DECREF(chans); Py_DECREF(Vs);
    return res;
error:
    Py_XDECREF(chans); Py_XDECREF(Vs);
    PyMem_Free(bl);
    return NULL;
slow:
    PyMem_Free(bl);
    PyErr_Clear();
    Py_RETURN_NONE;
}

/* ------------------------------------------------------------------ dwmap._import_rows */

/* a list or tuple of 3 ints in 0..255 -> 0xRRGGBB, or -1 */
static long ir_rgb(PyObject *c)
{
    if (!PyTuple_CheckExact(c) && !PyList_CheckExact(c)) return -1;
    if (PySequence_Fast_GET_SIZE(c) != 3) return -1;
    long v = 0;
    for (int k = 0; k < 3; k++) {
        int64_t x;
        if (!get_i64(PySequence_Fast_ITEMS(c)[k], &x) || x < 0 || x > 255) return -1;
        v = v << 8 | x;
    }
    return v;
}

typedef struct { int32_t *key; uint16_t *val; size_t cap, n; } IrCache;

static int ir_nearest(IrCache *ch, const long *tg, Py_ssize_t nt, long rgb)
{
    size_t k = ((uint32_t)rgb * 2654435761u) & (ch->cap - 1);
    while (ch->key[k] >= 0) {
        if (ch->key[k] == rgb) return ch->val[k];
        k = (k + 1) & (ch->cap - 1);
    }
    int r = rgb >> 16, g = rgb >> 8 & 255, b = rgb & 255, v = 0;
    long best = LONG_MAX;
    for (Py_ssize_t i = 0; i < nt; i++) {
        int dr = (int)(tg[i] >> 16) - r, dg = (int)(tg[i] >> 8 & 255) - g, db = (int)(tg[i] & 255) - b;
        long dd = (long)dr * dr * 3 + (long)dg * dg * 4 + (long)db * db * 2;
        if (dd < best) { best = dd; v = (int)i; }
    }
    if (ch->n * 2 >= ch->cap) {                     /* grow */
        size_t nc = ch->cap * 2;
        int32_t *nk = PyMem_Malloc(sizeof *nk * nc);
        uint16_t *nv = PyMem_Malloc(sizeof *nv * nc);
        if (!nk || !nv) { PyMem_Free(nk); PyMem_Free(nv); return -2; }
        for (size_t j = 0; j < nc; j++) nk[j] = -1;
        for (size_t j = 0; j < ch->cap; j++) if (ch->key[j] >= 0) {
            size_t q = ((uint32_t)ch->key[j] * 2654435761u) & (nc - 1);
            while (nk[q] >= 0) q = (q + 1) & (nc - 1);
            nk[q] = ch->key[j]; nv[q] = ch->val[j];
        }
        PyMem_Free(ch->key); PyMem_Free(ch->val);
        ch->key = nk; ch->val = nv; ch->cap = nc;
        k = ((uint32_t)rgb * 2654435761u) & (nc - 1);
        while (ch->key[k] >= 0) k = (k + 1) & (nc - 1);
    }
    ch->key[k] = (int32_t)rgb; ch->val[k] = (uint16_t)v; ch->n++;
    return v;
}

/* a row of small ints (bytes, bytearray, list or tuple of ints) -> its values in buf[0..len); 0 if not one */
static int ir_ints(PyObject *o, Py_ssize_t *len, int64_t **buf, Py_ssize_t *cap)
{
    if (PyBytes_CheckExact(o) || PyByteArray_CheckExact(o)) {
        Py_ssize_t n = PyBytes_CheckExact(o) ? PyBytes_GET_SIZE(o) : PyByteArray_GET_SIZE(o);
        const unsigned char *p = (const unsigned char *)(PyBytes_CheckExact(o) ? PyBytes_AS_STRING(o) : PyByteArray_AS_STRING(o));
        if (n > *cap) { int64_t *g = PyMem_Realloc(*buf, sizeof *g * n); if (!g) return -1; *buf = g; *cap = n; }
        for (Py_ssize_t i = 0; i < n; i++) (*buf)[i] = p[i];
        *len = n;
        return 1;
    }
    if (!PyList_CheckExact(o) && !PyTuple_CheckExact(o)) return 0;
    Py_ssize_t n = PySequence_Fast_GET_SIZE(o);
    if (n > *cap) { int64_t *g = PyMem_Realloc(*buf, sizeof *g * n); if (!g) return -1; *buf = g; *cap = n; }
    for (Py_ssize_t i = 0; i < n; i++)
        if (!get_i64(PySequence_Fast_ITEMS(o)[i], &(*buf)[i])) return 0;
    *len = n;
    return 1;
}

/* import_rows(rows, mode, pal, W, H, pref, target): dwmap._import_rows, or None for Python to do it */
static PyObject *
py_import_rows(PyObject *self, PyObject *const *args, Py_ssize_t nargs)
{
    if (nargs != 7) Py_RETURN_NONE;
    PyObject *rows = args[0], *mode = args[1], *pal = args[2], *pref = args[5], *target = args[6];
    int64_t W, H;
    if (!PyList_CheckExact(rows) || !PyUnicode_CheckExact(mode) || !get_i64(args[3], &W) || !get_i64(args[4], &H)
        || W < 0 || H < 0 || H > PyList_GET_SIZE(rows) || !PyList_CheckExact(target)) Py_RETURN_NONE;
    int isP = PyUnicode_CompareWithASCIIString(mode, "P") == 0;
    if (!isP && PyUnicode_CompareWithASCIIString(mode, "RGB") != 0) Py_RETURN_NONE;
    if (pref != Py_None && (!PyList_CheckExact(pref) || PyList_GET_SIZE(pref) < H)) Py_RETURN_NONE;
    Py_ssize_t nt = PyList_GET_SIZE(target), np = 0;
    if (nt < 1 || nt > 256) Py_RETURN_NONE;
    long tg[256], pl[256 * 4];
    for (Py_ssize_t i = 0; i < nt; i++) if ((tg[i] = ir_rgb(PyList_GET_ITEM(target, i))) < 0) Py_RETURN_NONE;
    if (isP) {
        if (pal == Py_None) Py_RETURN_NONE;
        if (!PyList_CheckExact(pal) || (np = PyList_GET_SIZE(pal)) > 1024) Py_RETURN_NONE;
        for (Py_ssize_t i = 0; i < np; i++) if ((pl[i] = ir_rgb(PyList_GET_ITEM(pal, i))) < 0) Py_RETURN_NONE;
        /* same_pal: Python copies the rows */
        Py_ssize_t l1 = np < 256 ? np : 256, l2 = nt < np ? nt : np;
        int eq = l1 == l2;
        for (Py_ssize_t i = 0; eq && i < l1; i++) if (pl[i] != tg[i]) eq = 0;
        if (eq) Py_RETURN_NONE;
    }
    PyObject *out = NULL;
    int64_t *ob = NULL, *rbuf = NULL;
    long *px = NULL;
    Py_ssize_t ocap = 0, rcap = 0, olen = 0, rlen = 0;
    IrCache ch = {PyMem_Malloc(sizeof(int32_t) * 4096), PyMem_Malloc(sizeof(uint16_t) * 4096), 4096, 0};
    if (!ch.key || !ch.val || !(px = PyMem_Malloc(sizeof *px * (W ? W : 1)))) { PyErr_NoMemory(); goto fail; }
    for (size_t j = 0; j < ch.cap; j++) ch.key[j] = -1;
    /* check every row first: nothing is built on rows Python would refuse */
    for (Py_ssize_t y = 0; y < H; y++) {
        int k = ir_ints(PyList_GET_ITEM(rows, y), &rlen, &rbuf, &rcap);
        if (k < 0) { PyErr_NoMemory(); goto fail; }
        if (!k) goto slow;
        if (isP) {
            if (rlen < W) goto slow;
            for (Py_ssize_t x = 0; x < rlen; x++) if (rbuf[x] < 0 || rbuf[x] >= np) goto slow;
        } else {
            if (!PyBytes_CheckExact(PyList_GET_ITEM(rows, y)) && !PyByteArray_CheckExact(PyList_GET_ITEM(rows, y))) goto slow;
            if (rlen < 3 * W) goto slow;
        }
        if (pref != Py_None) {
            k = ir_ints(PyList_GET_ITEM(pref, y), &olen, &ob, &ocap);
            if (k < 0) { PyErr_NoMemory(); goto fail; }
            if (!k || olen != W) goto slow;
            for (Py_ssize_t x = 0; x < olen; x++) if (ob[x] < 0 || ob[x] >= nt) goto slow;
        }
    }
    if (!(out = PyList_New(H))) goto fail;
    for (Py_ssize_t y = 0; y < H; y++) {
        ir_ints(PyList_GET_ITEM(rows, y), &rlen, &rbuf, &rcap);
        for (Py_ssize_t x = 0; x < W; x++)
            px[x] = isP ? pl[rbuf[x]] : (long)(rbuf[3 * x] << 16 | rbuf[3 * x + 1] << 8 | rbuf[3 * x + 2]);
        if (pref != Py_None) ir_ints(PyList_GET_ITEM(pref, y), &olen, &ob, &ocap);
        PyObject *line = PyByteArray_FromStringAndSize(NULL, W);
        if (!line) goto fail;
        PyList_SET_ITEM(out, y, line);
        unsigned char *lp = (unsigned char *)PyByteArray_AS_STRING(line);
        for (Py_ssize_t x = 0; x < W; x++) {
            if (pref != Py_None && px[x] == tg[ob[x]]) { lp[x] = (unsigned char)ob[x]; continue; }
            int v = ir_nearest(&ch, tg, nt, px[x]);
            if (v == -2) { PyErr_NoMemory(); goto fail; }
            lp[x] = (unsigned char)v;
        }
    }
    goto done;
slow:
    Py_CLEAR(out);
    PyMem_Free(ch.key); PyMem_Free(ch.val); PyMem_Free(px); PyMem_Free(ob); PyMem_Free(rbuf);
    Py_RETURN_NONE;
fail:
    Py_CLEAR(out);
done:
    PyMem_Free(ch.key); PyMem_Free(ch.val); PyMem_Free(px); PyMem_Free(ob); PyMem_Free(rbuf);
    return out;
}

/* ------------------------------------------------------------------ sound._adpcm_block */

static inline int64_t asr64(int64_t a, int s) { return a >= 0 ? a >> s : -((-a - 1) >> s) - 1; }

/* adpcm_block(blk, s1, s2, filters): sound._adpcm_block, or None */
static PyObject *
py_adpcm_block(PyObject *self, PyObject *const *args, Py_ssize_t nargs)
{
    enum { LIM = 1 << 24 };
    int64_t x[64], s1, s2, F[16][2];
    if (nargs != 4 || !PyList_CheckExact(args[0]) || !PyList_CheckExact(args[3])) Py_RETURN_NONE;
    Py_ssize_t L = PyList_GET_SIZE(args[0]), nf = PyList_GET_SIZE(args[3]);
    if (L > 64 || nf < 1 || nf > 16 || !get_i64(args[1], &s1) || !get_i64(args[2], &s2)
        || s1 <= -LIM || s1 >= LIM || s2 <= -LIM || s2 >= LIM) Py_RETURN_NONE;
    for (Py_ssize_t i = 0; i < L; i++)
        if (!get_i64(PyList_GET_ITEM(args[0], i), &x[i]) || x[i] <= -LIM || x[i] >= LIM) Py_RETURN_NONE;
    for (Py_ssize_t f = 0; f < nf; f++) {
        PyObject *t = PyList_GET_ITEM(args[3], f);
        if (!PyTuple_CheckExact(t) || PyTuple_GET_SIZE(t) != 2) Py_RETURN_NONE;
        for (int k = 0; k < 2; k++)
            if (!get_i64(PyTuple_GET_ITEM(t, k), &F[f][k]) || F[f][k] < -1024 || F[f][k] > 1024) Py_RETURN_NONE;
    }
    int have = 0, bfi = 0, bsh = 0;
    int64_t berr = 0, bp1 = 0, bp2 = 0, nibs[64], bnibs[64];
    for (Py_ssize_t fi = 0; fi < nf; fi++) {
        int64_t f0 = F[fi][0], f1 = F[fi][1], p1 = s1, p2 = s2, mx = 0;
        for (Py_ssize_t i = 0; i < L; i++) {
            int64_t r = x[i] - asr64(p1 * f0 + p2 * f1 + 32, 6);
            if (r < 0) r = -r;
            if (r > mx) mx = r;
            p2 = p1; p1 = x[i];
        }
        int sh0 = 12;
        while (sh0 > 0 && (mx >> (12 - sh0)) > 7) sh0--;
        /* {sh0-1, sh0, sh0+1} as a set of small ints iterates by value & 7 */
        int c[3], nc = 0, cand[3] = {sh0 > 0 ? sh0 - 1 : 0, sh0, sh0 < 12 ? sh0 + 1 : 12};
        for (int k = 0; k < 3; k++) {
            int dup = 0;
            for (int j = 0; j < nc; j++) dup |= c[j] == cand[k];
            if (!dup) c[nc++] = cand[k];
        }
        for (int a = 0; a < nc; a++) for (int b = a + 1; b < nc; b++)
            if ((c[b] & 7) < (c[a] & 7)) { int t = c[a]; c[a] = c[b]; c[b] = t; }
        for (int k = 0; k < nc; k++) {
            int sh = c[k];
            int64_t err = 0;
            p1 = s1; p2 = s2;
            for (Py_ssize_t i = 0; i < L; i++) {
                int64_t pred = asr64(p1 * f0 + p2 * f1 + 32, 6), r = x[i] - pred;
                double q = rint((double)(r * ((int64_t)1 << sh)) / 4096.0);
                int64_t qi = q < -8 ? -8 : q > 7 ? 7 : (int64_t)q;
                int64_t v = asr64(qi * 4096, sh) + pred;
                v = v < -32768 ? -32768 : v > 32767 ? 32767 : v;
                err += (x[i] - v) * (x[i] - v);
                nibs[i] = qi & 0xF; p2 = p1; p1 = v;
            }
            if (!have || err < berr) {
                have = 1; berr = err; bfi = (int)fi; bsh = sh; bp1 = p1; bp2 = p2;
                memcpy(bnibs, nibs, sizeof nibs[0] * L);
            }
            if (err == 0) break;
        }
    }
    PyObject *nl = PyList_New(L);
    if (!nl) return NULL;
    for (Py_ssize_t i = 0; i < L; i++) {
        PyObject *o = PyLong_FromLongLong(bnibs[i]);
        if (!o) { Py_DECREF(nl); return NULL; }
        PyList_SET_ITEM(nl, i, o);
    }
    return Py_BuildValue("(iiNLL)", bfi, bsh, nl, (long long)bp1, (long long)bp2);
}

/* ------------------------------------------------------------------ texel._footprint, chibi._lows */

/* footprint(uvs): texel._footprint's (x0, y0, width, height, mask), or None. Coordinates are exact ints or finite
   floats under 2**20: every int the Python makes is then under 2**53, so doubles give its very values. */
static PyObject *
py_footprint(PyObject *self, PyObject *const *args, Py_ssize_t nargs)
{
    if (nargs != 1 || (!PyTuple_CheckExact(args[0]) && !PyList_CheckExact(args[0]))) Py_RETURN_NONE;
    PyObject *uvs = args[0];
    Py_ssize_t n = PySequence_Fast_GET_SIZE(uvs);
    if (n < 3) Py_RETURN_NONE;
    double P[2][64], *U, *V;
    double *heap = NULL;
    if (n <= 64) { U = P[0]; V = P[1]; }
    else {
        if (!(heap = PyMem_Malloc(sizeof *heap * 2 * n))) return PyErr_NoMemory();
        U = heap; V = heap + n;
    }
    for (Py_ssize_t i = 0; i < n; i++) {
        PyObject *p = PySequence_Fast_ITEMS(uvs)[i];
        if ((!PyTuple_CheckExact(p) && !PyList_CheckExact(p)) || PySequence_Fast_GET_SIZE(p) < 2) goto slow;
        for (int k = 0; k < 2; k++) {
            Num v;
            if (!get_num(PySequence_Fast_ITEMS(p)[k], &v) || !isfinite(dbl(v)) || fabs(dbl(v)) >= 1048576.0) goto slow;
            (k ? V : U)[i] = dbl(v);
        }
    }
    double mnx = U[0], mxx = U[0], mny = V[0], mxy = V[0];
    for (Py_ssize_t i = 1; i < n; i++) {
        if (U[i] < mnx) mnx = U[i];
        if (U[i] > mxx) mxx = U[i];
        if (V[i] < mny) mny = V[i];
        if (V[i] > mxy) mxy = V[i];
    }
    int64_t x0 = (int64_t)floor(mnx), y0 = (int64_t)floor(mny), x1 = (int64_t)floor(mxx), y1 = (int64_t)floor(mxy);
    int64_t width = x1 - x0 + 1, height = y1 - y0 + 1;
    if (width * height > ((int64_t)1 << 26)) goto slow;
    PyObject *mask = PyBytes_FromStringAndSize(NULL, width * height);
    if (!mask) { PyMem_Free(heap); return NULL; }
    unsigned char *out = (unsigned char *)PyBytes_AS_STRING(mask);
    memset(out, 0, width * height);
    static const int TRI[2][3] = {{0, 1, 2}, {1, 3, 2}};
    for (int t = 0; t < (n == 3 ? 1 : 2); t++) {
        double tu[3], tv[3];
        for (int k = 0; k < 3; k++) { tu[k] = U[TRI[t][k]]; tv[k] = V[TRI[t][k]]; }
        double left = tu[0], right = tu[0], top = tv[0], bottom = tv[0];
        for (int k = 1; k < 3; k++) {
            if (tu[k] < left) left = tu[k];
            if (tu[k] > right) right = tu[k];
            if (tv[k] < top) top = tv[k];
            if (tv[k] > bottom) bottom = tv[k];
        }
        double ax[3][4];
        int na = 0;
        for (int i = 0; i < 3; i++) {
            int j = (i + 1) % 3;
            double nx = tv[j] - tv[i], ny = tu[i] - tu[j];
            if (nx == 0 && ny == 0) continue;
            double lo = 0, hi = 0;
            for (int k = 0; k < 3; k++) {
                double pr = tu[k] * nx + tv[k] * ny;
                if (k == 0 || pr < lo) lo = pr;
                if (k == 0 || pr > hi) hi = pr;
            }
            ax[na][0] = nx; ax[na][1] = ny; ax[na][2] = lo - 1e-9; ax[na][3] = hi + 1e-9; na++;
        }
        for (int64_t y = y0; y <= y1; y++) {
            if ((double)y + .999 < top || (double)y > bottom) continue;
            double yy = (double)y + .999, yn[3], yyn[3];
            for (int a = 0; a < na; a++) { yn[a] = (double)y * ax[a][1]; yyn[a] = yy * ax[a][1]; }
            unsigned char *row = out + (y - y0) * width - x0;
            for (int64_t x = x0; x <= x1; x++) {
                if (row[x] || (double)x + .999 < left || (double)x > right) continue;
                double xx = (double)x + .999;
                int a;
                for (a = 0; a < na; a++) {
                    double A = (double)x * ax[a][0], B = xx * ax[a][0];
                    double p0 = A + yn[a], p1 = B + yn[a], p2 = A + yyn[a], p3 = B + yyn[a];
                    double mx = p0, mn = p0;
                    if (p1 > mx) mx = p1;
                    if (p2 > mx) mx = p2;
                    if (p3 > mx) mx = p3;
                    if (p1 < mn) mn = p1;
                    if (p2 < mn) mn = p2;
                    if (p3 < mn) mn = p3;
                    if (mx < ax[a][2] || mn > ax[a][3]) break;
                }
                if (a == na) row[x] = 1;
            }
        }
    }
    PyMem_Free(heap);
    return Py_BuildValue("(LLLLN)", (long long)x0, (long long)y0, (long long)width, (long long)height, mask);
slow:
    PyMem_Free(heap);
    Py_RETURN_NONE;
}

/* a + b as Python adds two numbers; 0 when an int would pass 2**53 */
static int
num_add(Num a, Num b, Num *r)
{
    if (a.is_int && b.is_int) {
        int64_t v = a.i + b.i;
        if (v > ((int64_t)1 << 53) || v < -((int64_t)1 << 53)) return 0;
        r->is_int = 1; r->i = v; r->d = (double)v; return 1;
    }
    r->is_int = 0; r->i = 0; r->d = dbl(a) + dbl(b); return 1;
}

/* lows(mats, verts): chibi._lows's {bone: max(p*x + q*y + r*z + d)}, or None */
static PyObject *
py_lows(PyObject *self, PyObject *const *args, Py_ssize_t nargs)
{
    if (nargs != 2 || (!PyList_CheckExact(args[0]) && !PyTuple_CheckExact(args[0])) || !PyDict_CheckExact(args[1]))
        Py_RETURN_NONE;
    PyObject *mats = args[0], *verts = args[1], *key, *vs, *out = PyDict_New();
    Py_ssize_t pos = 0, nm = PySequence_Fast_GET_SIZE(mats);
    if (!out) return NULL;
    while (PyDict_Next(verts, &pos, &key, &vs)) {
        int64_t b;
        if (!get_i64(key, &b) || b < 0 || b >= nm || (!PyList_CheckExact(vs) && !PyTuple_CheckExact(vs))) goto slow;
        PyObject *mb = PySequence_Fast_ITEMS(mats)[b];
        if ((!PyList_CheckExact(mb) && !PyTuple_CheckExact(mb)) || PySequence_Fast_GET_SIZE(mb) < 2) goto slow;
        PyObject *M = PySequence_Fast_ITEMS(mb)[1];
        if ((!PyList_CheckExact(M) && !PyTuple_CheckExact(M)) || PySequence_Fast_GET_SIZE(M) < 4) goto slow;
        Num c[4], best = {0};
        for (int k = 0; k < 4; k++) if (!get_num(PySequence_Fast_ITEMS(M)[k], &c[k])) goto slow;
        Py_ssize_t nv = PySequence_Fast_GET_SIZE(vs);
        if (!nv) goto slow;
        for (Py_ssize_t i = 0; i < nv; i++) {
            PyObject *v = PySequence_Fast_ITEMS(vs)[i];
            if ((!PyList_CheckExact(v) && !PyTuple_CheckExact(v)) || PySequence_Fast_GET_SIZE(v) != 3) goto slow;
            Num x[3], t[3], s;
            for (int k = 0; k < 3; k++)
                if (!get_num(PySequence_Fast_ITEMS(v)[k], &x[k]) || !num_mul(c[k], x[k], &t[k])) goto slow;
            if (!num_add(t[0], t[1], &s) || !num_add(s, t[2], &s) || !num_add(s, c[3], &s)) goto slow;
            if (i == 0 || dbl(s) > dbl(best)) best = s;
        }
        PyObject *o = num_obj(best);
        if (!o || PyDict_SetItem(out, key, o) < 0) { Py_XDECREF(o); Py_DECREF(out); return NULL; }
        Py_DECREF(o);
    }
    return out;
slow:
    Py_DECREF(out);
    Py_RETURN_NONE;
}

/* ------------------------------------------------------------------ setup */
static PyObject *
py_setup(PyObject *self, PyObject *args)
{
    PyObject *libs, *fb;
    if (!PyArg_ParseTuple(args, "O!O!", &PyDict_Type, &libs, &PyDict_Type, &fb)) return NULL;
    PyObject *v;
#define TAKE(var, key) do { v = PyDict_GetItemString(libs, key); if (!v) { \
        PyErr_SetString(PyExc_KeyError, key); return NULL; } Py_XSETREF(var, Py_NewRef(v)); } while (0)
    TAKE(lib_sin, "sin"); TAKE(lib_cos, "cos"); TAKE(lib_atan2, "atan2"); TAKE(lib_atan, "atan");
#undef TAKE
    if (fallback) PyDict_Update(fallback, fb); else fallback = Py_NewRef(fb);
    Py_RETURN_NONE;
}

static PyObject *
py_register(PyObject *self, PyObject *args)
{
    const char *name;
    PyObject *f;
    if (!PyArg_ParseTuple(args, "sO", &name, &f)) return NULL;
    if (!fallback && !(fallback = PyDict_New())) return NULL;
    if (PyDict_SetItemString(fallback, name, f) < 0) return NULL;
    Py_RETURN_NONE;
}

static PyObject *
py_fallbacks(PyObject *self, PyObject *noargs) { return PyLong_FromLong(n_fallback); }

static PyMethodDef methods[] = {
    {"sin", (PyCFunction)py_sin, METH_O, "crmath.sin"},
    {"cos", (PyCFunction)py_cos, METH_O, "crmath.cos"},
    {"atan2", (PyCFunction)(void (*)(void))py_atan2, METH_FASTCALL, "crmath.atan2"},
    {"atan", (PyCFunction)py_atan, METH_O, "crmath.atan"},
    {"rot_matrix", (PyCFunction)(void (*)(void))py_rot_matrix, METH_FASTCALL, "mmd.rot_matrix"},
    {"m3mul", (PyCFunction)(void (*)(void))py_m3mul, METH_FASTCALL, "retarget.m3mul"},
    {"mat_mul", (PyCFunction)(void (*)(void))py_mat_mul, METH_FASTCALL, "mmd.mat_mul"},
    {"matrix_euler", (PyCFunction)(void (*)(void))py_matrix_euler, METH_FASTCALL | METH_KEYWORDS, "mmd.matrix_euler"},
    {"fit_segments", (PyCFunction)(void (*)(void))py_fit_segments, METH_FASTCALL | METH_KEYWORDS, "mmd.fit_segments"},
    {"play", (PyCFunction)(void (*)(void))py_play, METH_FASTCALL | METH_KEYWORDS, "retarget.play"},
    {"anim_parse", (PyCFunction)(void (*)(void))py_anim_parse, METH_FASTCALL, "mmd.Anim._parse's fields, or None"},
    {"anim_build", (PyCFunction)py_anim_build, METH_O, "mmd.Anim.build"},
    {"requant", (PyCFunction)(void (*)(void))py_requant, METH_FASTCALL, "dwmap.Requant's search, or NotImplemented"},
    {"requant_times", (PyCFunction)(void (*)(void))py_requant_times, METH_FASTCALL,
     "dwmap.RequantTimes' search, or NotImplemented"},
    {"flood", (PyCFunction)(void (*)(void))py_flood, METH_FASTCALL, "maps/reach.py _flood, or NotImplemented"},
    {"bone_matrices", (PyCFunction)(void (*)(void))py_bone_matrices, METH_FASTCALL, "mmd.bone_matrices(skel, pose), or None"},
    {"tick_momentum", (PyCFunction)(void (*)(void))py_tick_momentum, METH_FASTCALL, "mmd._tick_momentum, or NotImplemented"},
    {"mediancut", (PyCFunction)(void (*)(void))py_mediancut, METH_FASTCALL, "mediancut.quantize, or None"},
    {"png_unfilter", (PyCFunction)(void (*)(void))py_png_unfilter, METH_FASTCALL, "dwmap._png_unfilter, or None"},
    {"motion_ids", (PyCFunction)(void (*)(void))py_motion_ids, METH_FASTCALL, "mmd._motion_ids, or None"},
    {"repeat_runs", (PyCFunction)(void (*)(void))py_repeat_runs, METH_FASTCALL, "mmd._repeat_runs, or None"},
    {"moving", (PyCFunction)(void (*)(void))py_moving, METH_FASTCALL, "mmd._moving, or None"},
    {"import_rows", (PyCFunction)(void (*)(void))py_import_rows, METH_FASTCALL, "dwmap._import_rows, or None"},
    {"adpcm_block", (PyCFunction)(void (*)(void))py_adpcm_block, METH_FASTCALL, "sound._adpcm_block, or None"},
    {"footprint", (PyCFunction)(void (*)(void))py_footprint, METH_FASTCALL, "texel._footprint, or None"},
    {"lows", (PyCFunction)(void (*)(void))py_lows, METH_FASTCALL, "chibi._lows, or None"},
    {"setup", py_setup, METH_VARARGS, "setup({sin, cos, atan2, atan: the C library's}, {name: Python fallback})"},
    {"register", py_register, METH_VARARGS, "register(name, python_function): the fallback of one function"},
    {"fallbacks", py_fallbacks, METH_NOARGS, "calls handed to the Python functions so far"},
    {NULL, NULL, 0, NULL}
};

static struct PyModuleDef moddef = {PyModuleDef_HEAD_INIT, "dwnative", NULL, -1, methods};

PyMODINIT_FUNC
PyInit_dwnative(void)
{
    PyObject *m = PyModule_Create(&moddef);
    if (!m) return NULL;
    if (!(math_mod = PyImport_ImportModule("math"))) return NULL;
    if (!(math_hypot = PyObject_GetAttrString(math_mod, "hypot"))) return NULL;
    lib_sin = PyObject_GetAttrString(math_mod, "sin"); lib_cos = PyObject_GetAttrString(math_mod, "cos");
    lib_atan2 = PyObject_GetAttrString(math_mod, "atan2"); lib_atan = PyObject_GetAttrString(math_mod, "atan");
    my_sin = PyObject_GetAttrString(m, "sin"); my_cos = PyObject_GetAttrString(m, "cos");
    my_atan2 = PyObject_GetAttrString(m, "atan2");
    s_sin = PyUnicode_InternFromString("sin"); s_cos = PyUnicode_InternFromString("cos");
    s_atan2 = PyUnicode_InternFromString("atan2");
    if (!lib_sin || !lib_cos || !lib_atan2 || !lib_atan || !my_sin || !my_cos || !my_atan2) return NULL;
#define S(var, text) if (!(var = PyUnicode_InternFromString(text))) return NULL
    S(s_op, "op"); S(s_frame, "frame"); S(s_count, "count"); S(s_raw, "raw"); S(s_jump, "jump"); S(s_bones, "bones");
    S(s_bone, "bone"); S(s_div, "div"); S(s_vals, "vals"); S(s_instrs, "instrs"); S(s_pose, "pose");
    S(s_has_scale, "has_scale"); S(s_frame_count, "frame_count"); S(s_tex_quirk, "tex_quirk"); S(s_tex, "tex");
    S(s_sound, "sound");
    S(s_end, "end"); S(s_key, "key"); S(s_loop_start, "loop_start"); S(s_loop_end, "loop_end"); S(s_src, "src");
    S(s_size, "size"); S(s_dst, "dst"); S(s_bank, "bank"); S(s_note, "note"); S(s_tail, "tail");
    {
        static const char *ch[9] = {"sx", "sy", "sz", "rx", "ry", "rz", "tx", "ty", "tz"};
        for (int i = 0; i < 9; i++) S(s_ch[i], ch[i]);
    }
#undef S
#ifdef DW_SOURCE_HASH
    PyModule_AddStringConstant(m, "SOURCE_HASH", DW_SOURCE_HASH);   /* tools/derive/crmath.py source_hash() at build */
#endif
    PyModule_AddIntConstant(m, "SUM_VERSION", DW_SUM_VERSION);
    return m;
}
