"""Mushroomon and Pumpkinmon give one gift a game day each, and the weather visitors one stat item a day between them:
the roll tables, the shared day number and the full bag."""
import ast
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

ROOT = Path(__file__).resolve().parents[4]
MOD = ROOT / 'story/mods/what-the-island-forgot'
FILES = {'mushroomon': MOD / 'city/centar-clinic.py', 'pumpkinmon': MOD / 'district/scrap-office.py',
         'weather': MOD / 'arcs/weather/jungle-rain.py'}
# roll -> (item, count): the agreed tables, as cumulative thresholds out of 100
TABLES = {
    'mushroomon': [(40, ('Digimushrm', 3)), (70, ('Digimushrm', 5)), (85, ('Happymushrm', 2)), (95, ('IceMushrm', 2)),
                   (100, ('Deluxmushrm', 1))],
    'pumpkinmon': [(16, ('MuscleYam', 1)), (32, ('CalmBerry', 1)), (48, ('PowerFruit', 1)), (64, ('PowerIce', 1)),
                   (80, ('SpeedLeaf', 1)), (96, ('SageFruit', 1)), (100, ('Deluxmushrm', 1))],
    'weather': [(15, ('PowerFruit', 1))],       # Crabmon's; the other visitors differ only in the item; rolls 15-99 give nothing
}
MARKS = {'mushroomon': 1, 'pumpkinmon': 2, 'weather': 4}


class Var:
    def __init__(self, v=0): self.v = v
    def set(self, x): self.v = x.v if isinstance(x, Var) else x
    def add(self, x): self.v += x
    def sub(self, x): self.v -= x
    def _n(self, o): return o.v if isinstance(o, Var) else o
    def __eq__(self, o): return self.v == self._n(o)
    def __ge__(self, o): return self.v >= self._n(o)
    def __lt__(self, o): return self.v < self._n(o)
    __hash__ = None


def visit(who, roll, day, saved, fits=True):
    """Talk once; returns (given items, said lines, daily_gifts afterwards: (day + 1) * 8 + the givers' marks)."""
    tree = ast.parse(FILES[who].read_text())
    funcs = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
    for f in funcs: f.decorator_list = []
    talk = [f for f in funcs if f.name in ('talk', 'visitor_fight')][-1]
    scratch, given, spoken = {}, [], []
    saved_var = Var(saved)
    item = NS(**{n: n for names in TABLES.values() for _, (n, _) in names})
    env = dict(pstat=lambda n: scratch.setdefault(n, Var()), clock=NS(day=day), random=NS(roll=lambda _: roll, chance=lambda p: roll < p),
               give=lambda what, n=1: given.append((what, n)), fight=lambda *a, **k: 'won', rain_crabmon=None, say=spoken.append, narrator=NS(say=spoken.append),
               engine=NS(item_did_not_fit=not fits), Item=item, daily_gifts=saved_var)
    # Scrap Office has Datamon's `talk` first: the gift is the last one
    helpers = [f for f in funcs if f.name in ('gift_was_today', 'mark_given')]
    consts = [n for n in tree.body if isinstance(n, ast.Assign) and isinstance(n.value, ast.Constant)]
    body = ast.Module(body=consts + helpers + [talk], type_ignores=[])
    exec(compile(body, str(FILES[who]), 'exec'), env)
    env[talk.name]()
    return given, spoken, saved_var.v


class DailyGifts(unittest.TestCase):
    def test_tables(self):
        for who, table in TABLES.items():
            low = 0
            for top, gift in table:
                for roll in (low, top - 1):
                    self.assertEqual(visit(who, roll, 7, 0)[0], [gift], (who, roll))
                low = top

    def test_probabilities(self):
        for who, table in TABLES.items():
            counts = {}
            for roll in range(100):
                if not visit(who, roll, 7, 0)[0]:
                    continue
                gift = visit(who, roll, 7, 0)[0][0]
                counts[gift] = counts.get(gift, 0) + 1
            expected = {}
            low = 0
            for top, gift in table:
                expected[gift] = expected.get(gift, 0) + top - low
                low = top
            self.assertEqual(counts, expected, who)

    def test_weather_miss_leaves_the_day_open(self):
        for roll in (15, 50, 99):
            given, _, saved = visit('weather', roll, 7, 0)
            self.assertEqual((given, saved), ([], 0), roll)             # no item, day not marked
        _, _, saved = visit('weather', 0, 7, 0)                         # a later roll the same day can still win
        self.assertEqual(saved, 8 * 8 + 4)
        self.assertEqual(visit('weather', 0, 7, saved)[0], [])          # given: no more that day

    def test_once_per_day_and_saved_day(self):
        for who, me in MARKS.items():
            first = TABLES[who][0][1]
            given, _, saved = visit(who, 0, 7, 0)
            self.assertEqual(saved, 8 * 8 + me)                     # (day + 1) * 8 + its mark
            self.assertEqual(visit(who, 0, 7, saved)[0], [])        # same day: nothing
            self.assertEqual(visit(who, 0, 8, saved), ([first], visit(who, 0, 8, saved)[1], 9 * 8 + me))  # next day
            self.assertEqual(visit(who, 0, 20, saved)[0], [first])  # missed days do not stack
            self.assertEqual(visit(who, 0, 29, 30 * 8 + me)[0], [])  # day 29 given, 29 again
            self.assertEqual(len(visit(who, 0, 0, 30 * 8 + me)[0]), 1)  # the month turned
            self.assertEqual(visit(who, 0, 0, 8 + me)[0], [])       # day 0 given, day 0 again
            self.assertEqual(visit(who, 0, 0, 8 + 7)[0], [])        # all three gave today

    def test_each_gives_once_whatever_the_others_did(self):
        saved = 0
        for who in ('mushroomon', 'pumpkinmon', 'weather'):
            given, _, saved = visit(who, 0, 12, saved)
            self.assertEqual(given, [TABLES[who][0][1]], who)
        self.assertEqual(saved, 13 * 8 + 7)
        for who in TABLES:
            self.assertEqual(visit(who, 0, 12, saved)[0], [], who)
        _, _, saved = visit('weather', 0, 13, saved)                    # a new day starts from the weather mark only
        self.assertEqual(saved, 14 * 8 + 4)
        self.assertEqual(len(visit('mushroomon', 0, 13, saved)[0]), 1)
        for old in range(1, 249):                                       # any saved number: never more than one each
            for day in range(0, 30, 3):
                for who in TABLES:
                    given, _, after = visit(who, 0, day, old)
                    self.assertEqual(visit(who, 0, day, after)[0], [], (who, old, day))

    def test_full_bag_keeps_the_day(self):
        for who in TABLES:
            given, spoken, saved = visit(who, 0, 7, 0, fits=False)
            self.assertEqual((saved, spoken[-1]), (0, 'Your bag is full. Make some room first.'))


if __name__ == '__main__':
    unittest.main()
