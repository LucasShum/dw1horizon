"""Starmon's sleep (slot 9) settles once and holds (field_animations/starmon_sleep.py). The retarget had wrapped round
the donor's 20-tick clip, so at tick 21 the pose snapped back to the start and the settle played again. Needs the model:

    python3 tools/models/edit.py get 243      (writes build/imported-model-edit/edit/243-Starmon.MMD)"""
import hashlib
import json
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import animsheet
import mmd
from tools.models.field_animations import starmon_sleep as sleep

MODEL = Path(os.environ.get('STARMON_MODEL', 'build/imported-model-edit/edit/243-Starmon.MMD'))
RIG = Path(__file__).resolve().parents[1] / 'content/species/243-starmon.json'
BEFORE = '928508905609b36602ce0bf4903782259cd7545d73a3973a91881e111e3011e8'
AFTER = '0d3898d4101a4d1295fc4dde7dfadc4f060c0eb80e91fc7d2db0dcf7324e2c21'


class StarmonSleep(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not MODEL.exists() or not Path(mmd.EXTRACTED).exists():
            raise unittest.SkipTest('reconstruct with tools/models/edit.py get 243')
        cls.skeleton = json.loads(RIG.read_text())['model']['skeleton']
        data = MODEL.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if digest == BEFORE:
            data, _ = sleep.build(data, cls.skeleton)
        elif digest != AFTER:
            raise unittest.SkipTest('the model is neither the one before nor the one after this change')
        mmd.exe().skeleton[243] = cls.skeleton
        mmd.exe().bone_count[243] = len(cls.skeleton)
        cls.model = mmd.MMD.parse(data, len(cls.skeleton))
        cls.model.type = 243

    def test_the_settle_plays_once_and_is_held(self):
        frames, loop, _ = animsheet.slot_frames(self.model, len(self.skeleton), sleep.SLOT)
        self.assertIsNone(loop)
        self.assertEqual(len(frames), 41)
        # no pose after the settle differs from its last pose: it never restarts
        for k in range(sleep.FALL, len(frames)):
            self.assertEqual(frames[k], frames[sleep.FALL - 1], k)
        # and the settle itself has no one-tick turn of the body past half a turn
        for k in range(1, len(frames)):
            steps = [abs(a - b) for x, y in zip(frames[k], frames[k - 1]) for a, b in zip(x[3:6], y[3:6])]
            self.assertLess(max(steps), 2048, k)


if __name__ == '__main__':
    unittest.main()
