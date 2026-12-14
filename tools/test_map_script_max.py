"""MAP_SCRIPT_BUFFER: the build tools' limit for one DG.SCN entry is the executable's. getScript reads an entry's whole
sectors into MAP_SCRIPT_BUFFER with no check, and SCRIPT_OFFSET_TABLE follows it: an entry of eight sectors in a 0x3800
buffer overwrites the offset table and the next screen's script is read at offset 0, forever (v0.0.13, the Spanish
CLASSIC copy of script 162)."""
import pathlib
import re
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from dws import bytecode
import membudget


def patched_map_script_max():
    """MAP_SCRIPT_MAX of include/dw/memmap.h after the whole patch series (the last patch that sets it)."""
    value = None
    for name in (ROOT / 'mods' / 'patches' / 'series').read_text().split():
        if name.startswith('#'):
            continue
        for line in (ROOT / 'mods' / 'patches' / name).read_text(errors='replace').splitlines():
            m = re.match(r'\+#define\s+MAP_SCRIPT_MAX\s+(0x[0-9A-Fa-f]+)', line)
            if m:
                value = int(m.group(1), 16)
    return value


class MapScriptMax(unittest.TestCase):
    def test_tools_use_the_executables_limit(self):
        exe = patched_map_script_max()
        self.assertIsNotNone(exe, 'no patch defines MAP_SCRIPT_MAX')
        self.assertEqual(bytecode.MAP_SCRIPT_MAX, exe)
        self.assertEqual(membudget.CAP['MAP_SCRIPT_BUFFER'], exe)
        self.assertEqual(exe % bytecode.SECTOR, 0, 'getScript reads whole sectors')

    def test_container_refuses_an_entry_past_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            header = pathlib.Path(tmp) / 'header.bin'
            header.write_bytes(bytes(bytecode.SECTOR))
            meta = {'cabecera_path': str(header), 'size': 1 << 20}
            fits = [(b'\0' * 16, b'', 1, 'entry 0'), (b'\1' * bytecode.MAP_SCRIPT_MAX, b'', 7, 'script 1')]
            out = bytecode.build_container(meta, fits, {}, log=lambda *a: None)
            self.assertEqual(len(out), bytecode.SECTOR * 9)
            over = [fits[0], (b'\1' * (bytecode.MAP_SCRIPT_MAX + 7), b'', 7, 'script 1')]
            with self.assertRaisesRegex(bytecode.BytecodeError, 'SCRIPT_OFFSET_TABLE'):
                bytecode.build_container(meta, over, {}, log=lambda *a: None)


if __name__ == '__main__':
    unittest.main()
