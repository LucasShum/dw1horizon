"""The player's derive runs as many workers as the free memory allows, and a derive that dies silently says so."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent / 'patcher'))
import dwpatch as dw


class DeriveJobs(unittest.TestCase):
    def test_cpu_count_when_memory_is_plenty_or_unknown(self):
        with patch.object(dw.os, 'cpu_count', return_value=16):
            with patch.object(dw, 'available_memory_mib', return_value=64 * 1024):
                self.assertEqual(dw.derive_jobs(), 16)
            with patch.object(dw, 'available_memory_mib', return_value=None):
                self.assertEqual(dw.derive_jobs(), 16)

    def test_fewer_workers_on_a_small_computer(self):
        with patch.object(dw.os, 'cpu_count', return_value=16):
            with patch.object(dw, 'available_memory_mib', return_value=3 * 1024):
                self.assertEqual(dw.derive_jobs(), 4)
            with patch.object(dw, 'available_memory_mib', return_value=dw.DERIVE_WORKER_MIB * 6 + 100):
                self.assertEqual(dw.derive_jobs(), 6)
            with patch.object(dw, 'available_memory_mib', return_value=200):
                self.assertEqual(dw.derive_jobs(), 1)
            with patch.object(dw, 'available_memory_mib', return_value=64 * 1024):
                self.assertEqual(dw.derive_jobs(4), 4)


class SilentDeath(unittest.TestCase):
    def run_derive(self, script):
        real_popen = subprocess.Popen
        with tempfile.TemporaryDirectory() as td, patch.object(dw.sys, 'executable', sys.executable), \
                patch.object(dw.subprocess, 'Popen', lambda argv, **kw: real_popen([sys.executable, '-c', script], **kw)):
            recipes = Path(td) / 'tools/derive/recipes'
            recipes.mkdir(parents=True)
            (recipes / 'everything.json').write_text('{"environment": {"NAME": "everything"}}')
            with self.assertRaises(dw.PatchError) as cm:
                dw.derive_run(td, 'everything', str(Path(td) / 'facts.json'), jobs=1)
            return str(cm.exception)

    def test_exit_code_and_hint_when_nothing_explains_it(self):
        message = self.run_derive('print("derive retouch: 82 files, 9 s")\nraise SystemExit(1)')
        self.assertIn('exit code 1', message)
        self.assertIn('out of memory', message)

    def test_no_hint_when_derive_said_why(self):
        message = self.run_derive('print("derive: step story failed: boom")\nraise SystemExit(1)')
        self.assertIn('exit code 1', message)
        self.assertNotIn('out of memory', message)


if __name__ == '__main__':
    unittest.main()
