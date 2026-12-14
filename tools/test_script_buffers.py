"""tools/script_buffers.py: a DG.SCN entry past MAP_SCRIPT_MAX (or a MAPHEAD past its buffer) fails, one that fits passes,
on loose files, folders and inside a disc image."""
import pathlib
import struct
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
import script_buffers as sb
from dws import bytecode

S = 0x800


def dg_scn(entry_size):
    """A DG.SCN whose entries 1..510 are one sector smaller than entry_size, except entry 1 which is entry_size."""
    sectors = -(-entry_size // S)
    offs = [S, S] + [S + sectors * S + (i - 2) * S for i in range(2, 512)]
    return struct.pack('<512I', *offs).ljust(offs[511] + S, b'\0')


def image(path, files):
    """A minimal raw (2352-byte sectors) ISO 9660 image: root directory at LBA 20, the files after it."""
    sectors = {}

    def put(lba, data):
        for k in range(0, max(len(data), 1), 2048):
            sectors[lba + k // 2048] = data[k:k + 2048].ljust(2048, b'\0')

    def rec(name, lba, size, flags):
        n = name.encode()
        r = bytes([0, 0]) + struct.pack('<I', lba) + struct.pack('>I', lba) + struct.pack('<I', size) + struct.pack('>I', size) \
            + bytes(7) + bytes([flags, 0, 0]) + bytes(4) + bytes([len(n)]) + n
        r += b'\0' * (len(r) % 2)
        return bytes([len(r)]) + r[1:]
    lba, root = 21, b''
    for name, data in files:
        put(lba, data)
        root += rec(name + ';1', lba, len(data), 0)
        lba += -(-len(data) // 2048)
    put(20, root)
    pvd = bytearray(2048)
    pvd[0:6] = b'\1CD001'
    pvd[156:190] = rec('\0', 20, len(root), 2)[:34]
    sectors[16] = bytes(pvd)
    with open(path, 'wb') as f:
        for n in range(max(sectors) + 1):
            f.write(bytes(24) + sectors.get(n, bytes(2048)) + bytes(2352 - 24 - 2048))


class ScriptBuffers(unittest.TestCase):
    def test_limit_is_the_tools_limit(self):
        self.assertEqual(sb.MAP_SCRIPT_MAX, bytecode.MAP_SCRIPT_MAX)

    def test_loose_dg_scn(self):
        fits, over = dg_scn(sb.MAP_SCRIPT_MAX), dg_scn(sb.MAP_SCRIPT_MAX + S)
        self.assertEqual(sb.largest_entry(fits), sb.MAP_SCRIPT_MAX)
        self.assertEqual(sb.check('DG.SCN', fits), [])
        self.assertEqual(len(sb.check('es/DG.SCN', over)), 1)

    def test_maphead_size(self):
        self.assertEqual(sb.check('MAPHEAD.SCN', bytes(sb.MAPHEAD_SCRIPT_MAX)), [])
        self.assertEqual(len(sb.check('MAPHEAD.SCN', bytes(sb.MAPHEAD_SCRIPT_MAX + 1))), 1)

    def test_folder_and_image(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            (tmp / 'es').mkdir()
            (tmp / 'es' / 'DG.SCN').write_bytes(dg_scn(sb.MAP_SCRIPT_MAX))
            self.assertEqual(sb.audit([str(tmp)]), (1, []))
            (tmp / 'es' / 'orig').mkdir()
            (tmp / 'es' / 'orig' / 'DG.SCN').write_bytes(dg_scn(sb.MAP_SCRIPT_MAX + S))
            seen, problems = sb.audit([str(tmp)])
            self.assertEqual((seen, len(problems)), (2, 1))
            self.assertIn('orig', problems[0])
        with tempfile.TemporaryDirectory() as tmp:
            good, bad = pathlib.Path(tmp) / 'good.bin', pathlib.Path(tmp) / 'bad.bin'
            image(good, [('DG.SCN', dg_scn(sb.MAP_SCRIPT_MAX)), ('MAPHEAD.SCN', bytes(5000))])
            image(bad, [('DG.SCN', dg_scn(sb.MAP_SCRIPT_MAX + S))])
            self.assertEqual(sb.audit([str(good)]), (2, []))
            seen, problems = sb.audit([str(bad)])
            self.assertEqual((seen, len(problems)), (1, 1))
            self.assertEqual(sb.main([str(good)]), 0)
            self.assertEqual(sb.main([str(bad)]), 1)

    def test_other_script_copies_on_a_disc_are_audited(self):
        """v0.0.13: the oversize entry was in LE003.SCN (Spanish CLASSIC copy), not in DG.SCN; a MAPHEAD copy is audited too."""
        with tempfile.TemporaryDirectory() as tmp:
            good, bad, bad_mh = (pathlib.Path(tmp) / n for n in ('good.bin', 'bad.bin', 'badmh.bin'))
            fits = dg_scn(sb.MAP_SCRIPT_MAX)
            image(good, [('DG.SCN', fits), ('LE000.SCN', fits), ('LE001.SCN', bytes(5000)), ('LE003.SCN', fits)])
            image(bad, [('DG.SCN', fits), ('LE003.SCN', dg_scn(sb.MAP_SCRIPT_MAX + S))])
            image(bad_mh, [('DG.SCN', fits), ('LE004.SCN', bytes(sb.MAPHEAD_SCRIPT_MAX + 1))])
            self.assertEqual(sb.audit([str(good)]), (4, []))
            for img, name in ((bad, 'LE003.SCN'), (bad_mh, 'LE004.SCN')):
                seen, problems = sb.audit([str(img)])
                self.assertEqual((seen, len(problems)), (2, 1))
                self.assertIn(name, problems[0])

    def test_build_intermediate_is_not_audited(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            (tmp / 'es' / 'with-new-screens').mkdir(parents=True)
            (tmp / 'es' / 'MAPHEAD.SCN').write_bytes(bytes(5000))
            (tmp / 'es' / 'with-new-screens' / 'MAPHEAD.SCN').write_bytes(bytes(sb.MAPHEAD_SCRIPT_MAX + 4096))
            self.assertEqual(sb.audit([str(tmp)]), (1, []))

    def test_nothing_found_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            seen, problems = sb.audit([tmp])
            self.assertEqual((seen, len(problems)), (0, 1))


if __name__ == '__main__':
    unittest.main()
