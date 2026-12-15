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
        # LadyDevimon and Digmon were authored (Magnadramon 215 is in KNOWN_OPEN only for the raw-import hover audit); listing them again would hide a regression.
        self.assertFalse({193, 188, 197, 199, 245, 223, 217, 251, 312, 315, 316} & audit.KNOWN_OPEN)


@unittest.skipUnless(os.environ.get('TECHNIQUE_BUILD'), 'set TECHNIQUE_BUILD to a build (build/NAME)')
class TechniqueClips(unittest.TestCase):
    def test_no_new_shared_static_or_grounded_clips(self):
        rows = audit.audit(os.environ['TECHNIQUE_BUILD'])
        bad = audit.failing(rows)
        self.assertEqual([], [(r['id'], r['clips'], r['static'], r['hover']) for r in bad])


if __name__ == '__main__':
    unittest.main()
