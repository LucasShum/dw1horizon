"""Reviewed Raijinmon battle casts and unchanged field programs, and the reach of its Megaton Punch."""
import json
from pathlib import Path
import unittest

from tools.battle_technique_testcase import BattleTechniqueCase

ROOT = Path(__file__).resolve().parents[1]
# Raijinmon borrows effects type 40 (Andromon): Megaton Punch starts at bone 7 + (190, 0, 0), Power Crane at
# bone 7 + (220, 0, 0) (tools/efe-origins.py --species 333).
MEGATON_PUNCH = (7, 190, 0, 0)
POWER_CRANE = (7, 220, 0, 0)


class RaijinmonTechniques(BattleTechniqueCase):
    sid = 333
    changed_slots = (52, 54)


def resolve(rows, borrowed):
    """getSpeciesEffectOrigin (efe.c): the first row whose bone matches and whose offset is "any" or the same."""
    for row in rows:
        if row[0] == borrowed[0] and (row[1] == 'any' or tuple(row[1:4]) == tuple(borrowed[1:])):
            return row[4:]
    return list(borrowed)


class RaijinmonMegatonPunchReach(unittest.TestCase):
    """Megaton Punch hits with BTL_applyLineAttackHit on effect ticks 11-14: the segment from the attacker's position
    to the effect point must reach the target's square, which starts the attacker's own radius ahead at melee
    contact. The borrowed hand row put the point on bone 10, which the source clip (slot 56) swings over and behind
    the head in those ticks, so the punch hit nothing in front of it."""

    def setUp(self):
        self.record = json.loads((ROOT / 'content/species/333-raijinmon.json').read_text())
        bindings = json.loads((ROOT / 'content/models/imports/native-bindings.json').read_text())
        self.bound = bindings['333']['species_patch']['effect_origins']

    def test_megaton_punch_slot(self):
        self.assertEqual(self.record['techniques'].index('Megaton Punch'), 56 - 0x2E)

    def test_the_punch_starts_ahead_of_the_entity(self):
        radius = self.record['model']['radius']
        for name, rows in (('species', self.record['effect_origins']), ('binding', self.bound)):
            with self.subTest(rows=name):
                bone, x, y, z = resolve(rows, MEGATON_PUNCH)
                self.assertEqual(bone, 0, 'entity-relative: it follows the heading, not the somersaulting hand')
                self.assertLess(z, -2 * radius)          # -z is forward: past the near side of any target's square
                self.assertLessEqual(abs(x), radius // 2)
                self.assertTrue(-300 <= y <= -100, y)    # a fist's height, under short targets' heads

    def test_power_crane_keeps_its_hand(self):
        self.assertEqual(resolve(self.record['effect_origins'], POWER_CRANE)[0], 10)
        self.assertEqual(resolve(self.bound, POWER_CRANE)[0], 10)


if __name__ == '__main__':
    unittest.main()
