"""Technique clips and care-slot hover of the imported species (tools/models/audit_technique_clips.py).

Set TECHNIQUE_BUILD to a build (build/NAME): every species outside KNOWN_OPEN must have technique clips that are not
a handful of shared ones, none that hold the stand pose, and care slots that hover where the idle does.
"""
import sys as _sys, pathlib as _pl; _sys.path.insert(0, str(_pl.Path(__file__).resolve().parent))  # tools/ modules resolve under `python -m unittest tools.<name>`
import os
import unittest

from tools.models import audit_technique_clips as audit


class TechniqueClipList(unittest.TestCase):
    def test_fixed_species_are_not_listed_as_open(self):
        # authored, or passing once the audit reads the final model (215 field_hover, 310, 479/480 twins); listing them again would hide a regression.
        self.assertFalse({193, 188, 197, 199, 245, 223, 217, 251, 312, 315, 316, 213, 215, 302, 303, 310, 479, 480} & audit.KNOWN_OPEN)


@unittest.skipUnless(os.environ.get('TECHNIQUE_BUILD'), 'set TECHNIQUE_BUILD to a build (build/NAME)')
class TechniqueClips(unittest.TestCase):
    def test_no_new_shared_static_or_grounded_clips(self):
        rows = audit.audit(os.environ['TECHNIQUE_BUILD'])
        bad = audit.failing(rows)
        self.assertEqual([], [(r['id'], r['clips'], r['static'], r['hover']) for r in bad])

    def test_musyamon_blade_techniques_swing_the_sword(self):
        # Musyamon (325) kicked for Cross Cutter and Armor Break and punched for Quick Slash (aliases of Dynamite Kick, a shared slot).
        build = os.environ['TECHNIQUE_BUILD']
        model = audit.mmd.MMD.load(os.path.join(build, 'imported-species-models', '325-care-idles.MMD'), 325)
        nb = audit.mmd.exe().bone_count[325]

        def clip(slot):
            return audit.animsheet.slot_frames(model, nb, slot)[0]
        blades = [0x34, 0x38, 0x39, 0x3A, 0x3B, 0x3D]   # Wind Cutter, Death Claw, Quick Slash, Blade Throw, Armor Break, Cross Cutter
        strikes = [clip(s) for s in (0x2E, 0x2F, 0x33, 0x35)]   # Sonic Jab, Dynamite Kick and its aliases
        for slot in blades:
            self.assertNotIn(clip(slot), strikes, hex(slot))
        self.assertGreaterEqual(len({repr(clip(s)) for s in blades}), 3)


if __name__ == '__main__':
    unittest.main()
