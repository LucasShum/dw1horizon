"""IceDevimon's sleep (slot 9) rests on the floor (field_animations/icedevimon_sleep.py): at no tick does the body float."""
from pathlib import Path
import json
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import animsheet  # noqa: E402
import mmd  # noqa: E402
from tools import recordoriginals  # noqa: E402
from tools.models.field_animations import icedevimon_sleep as sleep  # noqa: E402


class IceDevimonSleep(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        mmd.exe()
        cls.spec = json.loads((ROOT / 'content/species/100-icedevimon.json').read_text())
        if not (ROOT / 'extracted/CHDAT').exists():
            raise unittest.SkipTest('needs the extracted disc')
        record = next(r for r in recordoriginals.records() if r['id'] == sleep.SPECIES)
        data = recordoriginals.decode(record['mmd'])
        cls.skeleton = cls.spec['model']['skeleton']
        cls.model = mmd.MMD.parse(data, len(cls.skeleton))
        cls.model.type = sleep.SPECIES

    def test_sleep_rests_on_the_floor(self):
        frames, _, _ = animsheet.slot_frames(self.model, len(self.skeleton), sleep.SLOT)
        for k, f in enumerate(frames):
            self.assertLessEqual(sleep.low_point(self.model, self.skeleton, f), 10, k)


if __name__ == '__main__':
    unittest.main()
