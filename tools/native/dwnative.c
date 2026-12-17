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
