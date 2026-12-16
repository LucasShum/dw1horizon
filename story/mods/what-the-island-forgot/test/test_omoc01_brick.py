"""Toy Town's blue brick (OMOC01) is solid: the tamer cannot stand on its top face; nothing else changes."""
import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[4]
MAPS = ROOT / 'story/mods/what-the-island-forgot/maps'
sys.path[:0] = [str(ROOT / 'tools'), str(MAPS)]
import dwmap


def recipe(name):
    spec = importlib.util.spec_from_file_location(name.replace('-', '_'), MAPS / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@unittest.skipUnless(list((ROOT / 'extracted/MAP').glob('*/OMOC01.MAP')), 'needs the player disc extraction')
class Omoc01Brick(unittest.TestCase):
    def test_only_free_floor_under_the_brick_is_walled(self):
        src = next((ROOT / 'extracted/MAP').glob('*/OMOC01.MAP'))
        old = dwmap.MapFile(src.read_bytes())
        brick = recipe('omoc01-brick')
        with tempfile.TemporaryDirectory() as tmp:
            brick.main(tmp)
            new = dwmap.MapFile((Path(tmp) / 'OMOC01.MAP').read_bytes())
        changes = [(i, a, b) for i, (a, b) in enumerate(zip(old.collision, new.collision)) if a != b]
        self.assertGreater(len(changes), 40)
        self.assertTrue(all(a == 0 and b == 0x80 for _, a, b in changes))
        # the first tile of every exit, step trigger and the arrivals are as they were
        self.assertEqual([v for v in old.collision if v and not v & 0x80], [v for v in new.collision if v and not v & 0x80])
        self.assertEqual(old.warps, new.warps)
        # the tile the report stood on (the brick between the pillars) is a wall now; the arch's passage is not
        wall = lambda tx, z: new.collision[(49 - z) * 100 + tx + 50] & 0x80
        for x, z in ((6, -34), (7, -34), (3, -36), (0, -33)):
            self.assertTrue(wall(x, z), (x, z))
        for x, z in ((0, -41), (2, -41), (3, -42)):
            self.assertFalse(wall(x, z), (x, z))


if __name__ == '__main__':
    unittest.main()
