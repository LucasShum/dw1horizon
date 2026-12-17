#!/usr/bin/env python3
"""Builds the optional C module dwnative (tools/native/dwnative.c + CORE-MATH's sin, cos, atan2) next to tools/mmd.py.

  python3 tools/native/build.py [--cc gcc] [--include DIR ...]

The module is optional: without it every function runs in Python (the reference). With it, the functions it covers
give the same bits (tools/native/test_equivalence.py). Floating point: -O2 -ffp-contract=off and nothing that lets
the compiler reorder or fuse float operations. Python's headers: sysconfig's include folder, or --include (a CPython
source tree's Include/ and the folder of its configured pyconfig.h) when the system has none. Standard library only.
"""
import argparse
import os
import subprocess
import sys
import sysconfig

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
SOURCES = ['dwnative.c', 'coremath/sin.c', 'coremath/cos.c', 'coremath/atan2.c']
FLAGS = ['-O2', '-fPIC', '-shared', '-ffp-contract=off', '-fno-fast-math', '-fno-strict-aliasing', '-Wall',
         '-Wno-unknown-pragmas', '-Wno-unused-function']


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.environ.get('CC', 'gcc'))
    ap.add_argument('--include', action='append', default=[])
    ap.add_argument('--out', default=TOOLS)
    ap.add_argument('--extra', action='append', default=[], help='one more compiler flag (e.g. -mfma)')
    a = ap.parse_args()
    inc = a.include or [sysconfig.get_paths()['include']]
    out = os.path.join(a.out, 'dwnative' + sysconfig.get_config_var('EXT_SUFFIX'))
    sys.path.insert(0, TOOLS)
    from derive.crmath import source_hash
    cmd = [a.cc, *FLAGS, '-DDW_SOURCE_HASH="%s"' % source_hash(TOOLS), *a.extra, *('-I' + i for i in inc), *(os.path.join(HERE, s) for s in SOURCES), '-o', out, '-lm']
    print(' '.join(cmd))
    subprocess.check_call(cmd)
    print(out)


if __name__ == '__main__':
    sys.exit(main())
