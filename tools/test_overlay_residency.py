"""tools/overlay_residency_check.py: a training overlay that reaches into another overlay fails (v0.0.13 froze at the
end of a training after loading a save), one that stays in itself and the executable passes; an executable root that
reaches into BTL before it is read fails."""
import pathlib
import sys
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tools')]
import overlay_residency_check as orc  # noqa: E402

SIZE = {('.main', 'handleBattleStart'): 4, ('.main', 'modCapGain'): 4, ('.TRN', 'TRN_createPostTrainingStatsBox'): 4,
        ('.TRN2', 'TRN2_createPostTrainingStatsBox'): 4, ('.BTL', 'modCapStatsGains'): 4}
BOX = ('.TRN', 'TRN_createPostTrainingStatsBox')
FOREIGN = '8007fc7c BTL:modCapStatsGains|MOV:MOV_RUN_LEVEL_BUFFER_0'


def run(edges, cross):
    def graph(path, out=None):
        if out is not None:
            out.extend(cross)
        return SIZE, {}, edges
    with mock.patch.object(orc, 'graph', graph), mock.patch('builtins.print'):
        return orc.check('x.elf')


class TrainingOverlays(unittest.TestCase):
    def test_call_into_btl_fails(self):
        errors = run({}, [(BOX, 'call', FOREIGN)])
        self.assertEqual(len(errors), 1)
        self.assertIn('TRN:TRN_createPostTrainingStatsBox -> 8007fc7c BTL:modCapStatsGains', errors[0])

    def test_resident_call_passes(self):
        self.assertEqual(run({('.main', 'modCapGain'): {(BOX, 'call')}}, []), [])

    def test_other_overlays_are_not_isolated(self):
        self.assertEqual(run({}, [(('.MENU', 'renderMainMenu'), 'call', '8006a9d0 EVL:renderOptionsMenu')]), [])

    def test_executable_root_into_btl_fails(self):
        errors = run({('.BTL', 'BTL_hasAnimation'): {(('.main', 'handleBattleStart'), 'call')}}, [])
        self.assertEqual(len(errors), 1)
        self.assertIn('handleBattleStart -> BTL:BTL_hasAnimation', errors[0])


if __name__ == '__main__':
    unittest.main()
