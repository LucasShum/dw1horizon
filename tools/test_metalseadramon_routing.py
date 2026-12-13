"""Replay the native aquatic event routing with the local pre-edit import."""
import sys as _sys, pathlib as _pl; _sys.path.insert(0, str(_pl.Path(__file__).resolve().parent))  # tools/ modules resolve under `python -m unittest tools.<name>`
import hashlib
import json
import os
from pathlib import Path
import unittest

import mmd
from tools.models.field_animations import metal_seadramon_care, sea_serpent_audio


class MetalSeadramonRouting(unittest.TestCase):
    def test_identity_and_effect_origins(self):
        own = json.loads(Path('content/species/211-metalseadramon.json').read_text())
        family = json.loads(Path('content/species/61-megaseadramon.json').read_text())
        self.assertEqual((own['level'],own['specialties']),('mega',['water','mech','ice']))
        self.assertEqual(own['effects_like'],61)
        rows = {json.loads(p.read_text())['name'] for p in Path('content/techniques').glob('*.json')
                if json.loads(p.read_text())['id'] >= 122}
        finisher = lambda s: [t for t in s['techniques'] if t not in rows][-1]   # the new rows' techniques follow it
        self.assertEqual(finisher(own),finisher(family))
        # its own cries since 2df157879 (every import has its own voice); the partner voice stays the family's
        self.assertEqual((own['voice'],own['partner']['voice']),(108,family['partner']['voice']))
        self.assertEqual({r[0] for r in own['effect_origins']},{1,3})
        self.assertEqual(own['effect_origin_fallback'][0],6)

    def test_replay_preserves_performance(self):
        folder = os.environ.get('DW_SPECIES_REPAIR_FIXTURES')
        if not folder:
            self.skipTest('set DW_SPECIES_REPAIR_FIXTURES to the pre-edit model directory')
        source = (Path(folder)/'211-MetalSeadramon.MMD').read_bytes()
        own = json.loads(Path('content/species/211-metalseadramon.json').read_text())
        family = json.loads(Path('content/species/61-megaseadramon.json').read_text())
        donor = mmd.MMD.load('extracted/CHDAT/MMD2/MGSD.MMD',61)
        result,_ = sea_serpent_audio.repair(source,own['model']['skeleton'],donor,own['techniques'],family['techniques'])
        result,_ = metal_seadramon_care.build(result,own['model']['skeleton'])   # then the sleep, techniques and training
        manifest = json.loads(Path('content/modeldelta/models.json').read_text())
        expected = next(r for r in manifest['models'] if r['id']==211)['mmd']['sha256']
        self.assertEqual(hashlib.sha256(result).hexdigest(),expected)
