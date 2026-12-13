"""tools/online/make_kits.py: its kit key is the referee's (referee.KitKey), and the header it writes reads back as
tools/player/online_arenas.h's arena bytes."""

from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/online'))
import make_kits  # noqa: E402


def header_arenas(text):
    return [bytes(int(x, 16) for x in re.findall(r'0x([0-9a-f]{2})', blk))
            for blk in re.findall(r'\{\n(.*?)\}\}', text, re.S)]


class MakeKits(unittest.TestCase):
    def test_kit_key_is_the_referees(self):
        arenas = header_arenas((ROOT / 'tools/player/online_arenas.h').read_text())
        self.assertGreaterEqual(len(arenas), 2)
        for a in arenas:
            self.assertEqual(len(a), make_kits.ARENA_LEN)
        # the first screen's kit name in a referee package made by online-server's own referee.KitKey (the screen only)
        self.assertEqual(make_kits.kit_key(arenas[0]), 0x117697cd)
        self.assertEqual(len({make_kits.kit_key(a) for a in arenas}), len(arenas))

    def test_header_round_trip(self):
        arenas = header_arenas((ROOT / 'tools/player/online_arenas.h').read_text())
        rows = [{'screen': a[0] << 8 | a[1], 'species': a[7], 'wild': a[47], 'arena_hex': a.hex()} for a in arenas]
        rows.append({'failed': 'no fight', 'arena_hex': '00' * make_kits.ARENA_LEN})
        self.assertEqual(header_arenas(make_kits.header(rows)), arenas)

    def test_manifest_lists_the_package(self):
        import hashlib
        import json
        import tempfile
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            pkg = Path(d)
            (pkg / 'b2p.wasm').write_bytes(b'module')
            (pkg / 'disc.sectors').write_bytes(b'sectors')
            (pkg / 'partners.json').write_text('[]')
            (pkg / 'kit-0000abcd.img').write_bytes(b'kit one')
            (pkg / 'kit-00001234.img').write_bytes(b'kit two')
            rows = [{'kit': 'kit-0000abcd.img', 'screen': 116, 'species': 3, 'wild': 37}, {'failed': 'no fight'}]
            with mock.patch.object(make_kits, 'module_stamp', return_value=77):
                make_kits.write_manifest(pkg, rows)
            m = json.loads((pkg / 'manifest.json').read_text())
            self.assertEqual((m['format'], m['stamp']), ('dw1horizon-referee-package/2', 77))
            self.assertEqual(m['module'], {'file': 'b2p.wasm', 'sha256': hashlib.sha256(b'module').hexdigest()})
            self.assertEqual([(k['file'], k['key'], k['screen']) for k in m['kits']],
                             [('kit-00001234.img', '00001234', -1), ('kit-0000abcd.img', '0000abcd', 116)])
            self.assertEqual(m['kits'][1]['sha256'], hashlib.sha256(b'kit one').hexdigest())


class MipsDivision(unittest.TestCase):
    def test_divisions_that_can_trap_call_the_r3000s(self):
        sys.path.insert(0, str(ROOT / 'tools/online/wasm_triage'))
        import mips_div
        text, n = mips_div.rewrite('\n'.join([
            '  %3 = sdiv i32 %1, %2',
            '  %4 = srem i32 %1, -1',
            '  %5 = udiv exact i32 %1, 8',
            '  %6 = urem i32 %1, 0',
            '  %7 = sdiv i64 %a, %b']))
        self.assertEqual(n, 3)
        self.assertIn('%3 = call i32 @__mips_sdiv(i32 %1, i32 %2)', text)
        self.assertIn('%4 = call i32 @__mips_srem(i32 %1, i32 -1)', text)
        self.assertIn('%5 = udiv exact i32 %1, 8', text)
        self.assertIn('%6 = call i32 @__mips_urem(i32 %1, i32 0)', text)
        self.assertIn('%7 = sdiv i64 %a, %b', text)
        self.assertIn('declare i32 @__mips_sdiv(i32, i32)', text)
        self.assertNotIn('__mips_udiv', text)


if __name__ == '__main__':
    unittest.main()
