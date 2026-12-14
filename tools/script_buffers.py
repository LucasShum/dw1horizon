#!/usr/bin/env python3
"""Audit of the script buffers on finished output: no DG.SCN entry may exceed the executable's MAP_SCRIPT_BUFFER and no
MAPHEAD.SCN the MAPHEAD_SCRIPT_BUFFER. getScript reads a whole entry into the buffer with no check and SCRIPT_OFFSET_TABLE
follows it, so an oversize script overwrites the offset table and the next screen change hangs (v0.0.13, Spanish CLASSIC).

Usage: script_buffers.py [--map-script-max N] [--maphead-max N] PATH...
PATH is a disc image (.bin, 2352-byte sectors), a DG.SCN / MAPHEAD.SCN file or a folder (searched for *.bin and, up to four
levels down, DG.SCN and MAPHEAD.SCN). Standard library only (plus tools/isolist.py, the ISO 9660 reader)."""
import glob
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import isolist

MAP_SCRIPT_MAX = 0x3800       # tools/test_map_script_max.py pins this to the patched executable's value
MAPHEAD_SCRIPT_MAX = 0x6800   # tools/build-full.sh default; the build's derived/exe-facts.json has the real one
NAMES = ('DG.SCN', 'MAPHEAD.SCN')
# Every *.SCN on a disc is a script container: a DG copy (DG.SCN, DGORIG.SCN, LE000/LE003.SCN per language and font,
# _E000.SCN the original story) is far bigger than DG_MIN, a MAPHEAD copy (MAPHEAD.SCN, MHORIG.SCN, LE001, _E001) is not.
DG_MIN = 0x20000


def largest_entry(d):
    """Size of the largest DG.SCN entry (offset table of 512 u32 at 0; entry i is o[i]..o[i+1], entries 1..510)."""
    o = struct.unpack_from('<512I', d, 0)
    return max((o[i + 1] - o[i] for i in range(1, 511) if 0 < o[i + 1] - o[i] <= 0x10000 and o[i + 1] <= len(d)), default=0)


def check(name, data, map_script_max=MAP_SCRIPT_MAX, maphead_max=MAPHEAD_SCRIPT_MAX):
    """Problems (strings) of one file; [] when it fits."""
    base = os.path.basename(name.replace(':', '/')).upper()
    if base == 'DG.SCN' or (base.endswith('.SCN') and len(data) > DG_MIN):
        big = largest_entry(data)
        if big > map_script_max:
            return [f'{name}: a script of {big:#x} bytes, the executable\'s MAP_SCRIPT_BUFFER holds {map_script_max:#x}']
    elif base.endswith('.SCN') and len(data) > maphead_max:
        return [f'{name}: {len(data)} bytes, the executable\'s MAPHEAD_SCRIPT_BUFFER holds {maphead_max:#x}']
    return []


def disc_files(image):
    """(label, bytes) of every DG.SCN and MAPHEAD.SCN on a disc image."""
    img = isolist.Img(image)
    root = img.data(16)[156:190]
    extent, = struct.unpack_from('<I', root, 2)
    length, = struct.unpack_from('<I', root, 10)
    found = []
    isolist.walk(img, extent, length, '', found)
    try:
        for f in found:
            if f['path'].upper().endswith('.SCN'):
                data = b''.join(img.data(f['lba'] + k) for k in range(f['sectors']))
                yield f'{os.path.basename(image)}:{f["path"]}', data[:f['size']]
    finally:
        img.f.close()


def collect(path):
    if os.path.isdir(path):
        for f in sorted(glob.glob(os.path.join(path, '*.bin'))):
            yield from disc_files(f)
        for n in range(4):
            for name in NAMES:
                for f in sorted(glob.glob(os.path.join(path, *['*'] * n, name))):
                    if 'with-new-screens' in f.split(os.sep):
                        continue    # the build's intermediate MAPHEAD (every new screen, before the disc's is made), never on a disc
                    with open(f, 'rb') as fh:
                        yield f, fh.read()
    elif path.lower().endswith('.bin'):
        yield from disc_files(path)
    else:
        with open(path, 'rb') as fh:
            yield path, fh.read()


def audit(paths, map_script_max=MAP_SCRIPT_MAX, maphead_max=MAPHEAD_SCRIPT_MAX):
    """(files seen, problems). Seeing nothing is itself a problem: an audit that looked at nothing proves nothing."""
    seen, problems = 0, []
    for p in paths:
        for name, data in collect(p):
            seen += 1
            problems += check(name, data, map_script_max, maphead_max)
    if not seen:
        problems.append('no DG.SCN or MAPHEAD.SCN found in ' + ', '.join(paths))
    return seen, problems


def main(argv):
    limits, paths = {}, []
    it = iter(argv)
    for a in it:
        if a in ('--map-script-max', '--maphead-max'):
            limits[a] = int(next(it), 0)
        else:
            paths.append(a)
    if not paths:
        sys.exit(__doc__)
    seen, problems = audit(paths, limits.get('--map-script-max', MAP_SCRIPT_MAX), limits.get('--maphead-max', MAPHEAD_SCRIPT_MAX))
    for p in problems:
        print(p, file=sys.stderr)
    print(f'script buffers: {seen} files audited, {len(problems)} problems')
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
