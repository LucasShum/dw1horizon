"""The arrival audit: engine rule on synthetic maps, authored screens clean, original candidates pinned."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import check_entry_overlap as audit


class Flat:
    """An open 100x100 map: nothing blocks."""
    collision = [0] * 10000
    warps = []


class Rule(unittest.TestCase):
    def test_start_inside_a_body_cannot_move(self):
        # Tamer 100 + NPC 150: a start 60 units from the centre is deeper than one 50-unit step can leave.
        self.assertTrue(audit.stuck_at(Flat, 60, 0, [(0, 0, 150)]))

    def test_start_at_the_edge_can_step_out(self):
        self.assertFalse(audit.stuck_at(Flat, 240, 0, [(0, 0, 150)]))   # touching (inclusive) but a step leaves
        self.assertTrue(audit.inside(240, 0, 0, 0, 150))

    def test_no_body_no_block(self):
        self.assertFalse(audit.stuck_at(Flat, 0, 0, []))

    def test_check_start_reports_stuck(self):
        errors, _ = audit.check_start(Flat, 0, 0, [(0, 0, 150)], 'T')
        self.assertEqual(len(errors), 1)

    def test_walled_in_by_the_map(self):
        m = type('W', (), {'collision': [0x80] * 10000, 'warps': []})
        self.assertTrue(audit.stuck_at(m, 0, 0, []))


class Data(unittest.TestCase):
    def test_authored_screens_clean(self):
        errors, _, count = audit.audit(include_original=False)
        self.assertEqual(errors, [])
        self.assertGreater(count, 100)

    @unittest.skipUnless((ROOT / 'extracted/MAP/MAP6/KODA00.MAP').exists(), 'needs USA extraction')
    def test_original_candidates_are_exactly_the_pinned_ones(self):
        errors, _, _ = audit.audit(include_authored=False)
        found = {int(e.split(':')[0]) for e in errors}
        self.assertEqual(found, set(audit.CANDIDATES), 'fix a candidate and drop it from CANDIDATES, or review the new one')


if __name__ == '__main__':
    unittest.main()
