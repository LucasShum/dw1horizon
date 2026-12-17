#!/usr/bin/env python3
"""Builds the optional C module dwnative (tools/native/dwnative.c + CORE-MATH's sin, cos, atan2) next to tools/mmd.py.

  python3 tools/native/build.py [--cc CC] [--include DIR ...] [--out DIR]

Linux: gcc. macOS: clang, both architectures when this Python is universal2. Windows: clang (LLVM, its MSVC target:
CORE-MATH needs 128-bit integers and GCC builtins that MSVC's cl lacks), linked against this Python's libs/.

The module is optional: without it every function runs in Python (the reference). With it, the functions it covers
give the same bits (tools/native/test_equivalence.py). Floating point: -O2 -ffp-contract=off and nothing that lets
the compiler reorder or fuse float operations. Python's headers: sysconfig's include folder, or --include (a CPython
source tree's Include/ and the folder of its configured pyconfig.h) when the system has none. Standard library only.
"""
import argparse
import os
import shutil
import subprocess
import sys
import sysconfig
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
SOURCES = ['dwnative.c', 'coremath/sin.c', 'coremath/cos.c', 'coremath/atan2.c']
FLAGS = ['-O2', '-shared', '-ffp-contract=off', '-fno-fast-math', '-fno-strict-aliasing', '-Wall',
         '-Wno-unknown-pragmas', '-Wno-unused-function']


def platform_flags():
    """(flags before the sources, flags after them) for this system's compiler and this Python."""
    if sys.platform == 'win32':
        return ['-D_CRT_SECURE_NO_WARNINGS'], ['-L' + os.path.join(sys.base_prefix, 'libs')]
    if sys.platform == 'darwin':
        arch = ['-arch', 'arm64', '-arch', 'x86_64'] if sysconfig.get_platform().endswith('universal2') else []
        least = sysconfig.get_config_var('MACOSX_DEPLOYMENT_TARGET')     # (the oldest macOS this Python runs on)
        arch += ['-mmacosx-version-min=' + least] if least else []
        return ['-fPIC', *arch], ['-undefined', 'dynamic_lookup', '-lm']
    return ['-fPIC'], ['-lm']


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cc', default=os.environ.get('CC', 'gcc' if sys.platform.startswith('linux') else 'clang'))
    ap.add_argument('--include', action='append', default=[])
    ap.add_argument('--out', default=TOOLS)
    ap.add_argument('--extra', action='append', default=[], help='one more compiler flag (e.g. -mfma)')
    a = ap.parse_args()
    inc = a.include or [sysconfig.get_paths()['include']]
    name = 'dwnative' + sysconfig.get_config_var('EXT_SUFFIX')
    out = os.path.join(a.out, name)
    sys.path.insert(0, TOOLS)
    from derive.crmath import source_hash
    pre, post = platform_flags()
    with tempfile.TemporaryDirectory() as tmp:       # (Windows' linker writes an import library and .exp beside it)
        cmd = [a.cc, *FLAGS, *pre, '-DDW_SOURCE_HASH="%s"' % source_hash(TOOLS), *a.extra, *('-I' + i for i in inc),
               *(os.path.join(HERE, s) for s in SOURCES), '-o', os.path.join(tmp, name), *post]
        print(' '.join(cmd))
        subprocess.check_call(cmd)
        os.makedirs(a.out, exist_ok=True)
        shutil.copyfile(os.path.join(tmp, name), out)
    print(out)


if __name__ == '__main__':
    sys.exit(main())
