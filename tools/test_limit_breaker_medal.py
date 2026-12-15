"""Limit Breaker (medal 17) must stay earnable: its stat thresholds may not exceed the Mega ceiling of a raised partner."""
import json
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
MEGA_HP_MP, MEGA_OTHER = 12000, 1200   # docs/reference/partner.md "The partner's ceiling"


class LimitBreakerMedal(unittest.TestCase):
    def test_threshold_within_ceiling(self):
        rows = json.loads((ROOT / 'content/tables/medals.json').read_text())['medals']
        for r in rows:
            if r['when'][0] == 'stats':
                self.assertLessEqual(r['when'][1], MEGA_HP_MP, r)
                self.assertLessEqual(r['when'][2], MEGA_OTHER, r)
        row = next(r for r in rows if r['medal'] == 17)
        self.assertEqual(row['when'], ['stats', MEGA_HP_MP, MEGA_OTHER])

    def test_description_matches_every_language(self):
        for p in (ROOT / 'text').glob('*/names.json'):
            s = json.loads(p.read_text()).get('main.STR_MEDAL_DESCRIPTION_LIMIT_BREAKER_2')
            if s is not None:
                self.assertEqual(re.findall(r'\d+', s), ['12000', '1200'], p)


if __name__ == '__main__':
    unittest.main()
