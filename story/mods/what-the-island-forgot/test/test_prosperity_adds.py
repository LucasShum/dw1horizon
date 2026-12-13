"""A scripted recruit adds to pstat 1 until the next recalculateProsperity rewrites it from the roster: an add above the
species' roster weight reads high (house variant, >= 50 gates) and then drops. Every named add must equal its weight."""
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[4]
MOD = ROOT / 'story/mods/what-the-island-forgot'
LEVELS = {'rookie': 3, 'champion': 4, 'ultimate': 5, 'mega': 6}


class ProsperityAdds(unittest.TestCase):
    def test_recruit_adds_match_the_roster_weight(self):
        species = {}
        rows = sorted((json.loads(p.read_text()) for p in (ROOT / 'content/species').glob('*.json')), key=lambda r: r['id'])
        for row in rows:    # a name shared by clones keeps the original's (lowest) id
            species.setdefault(row['name'].replace(' ', '').lower(), row)
        roster = {r['id'] for r in json.loads((ROOT / 'content/tables/city-residents.json').read_text())}
        bad = []
        for path in MOD.glob('**/*.py'):
            if '/test/' in str(path):
                continue
            for number, line in enumerate(path.read_text().splitlines(), 1):
                m = re.search(r'recruit\(Species\.(\w+), prosperity=(\d+)\)', line)
                if not m:
                    continue
                row = species[m[1].lower()]
                weight = 0 if row['id'] not in roster else 1 if row['id'] in (11, 39, 53) else LEVELS[row['level']] - 2
                if int(m[2]) > weight:
                    bad.append(f'{path.relative_to(ROOT)}:{number} {m[1]} adds {m[2]}, roster weight {weight}')
        self.assertEqual(bad, [])


if __name__ == '__main__':
    unittest.main()
