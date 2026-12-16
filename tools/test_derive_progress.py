"""Recorded package logs must still advance the player's progress display."""
import unittest

from tools.patcher import dwpatch


class Progress(unittest.TestCase):
    def test_completed_step_preserves_its_name_and_duration(self):
        for line in ('derive models (recorded): 11 files, 1.25 s', 'derive models: 11 files, 1.25 s'):
            match = dwpatch.STEP_DONE.match(line)
            self.assertIsNotNone(match)
            self.assertEqual(match.groups(), ('models', '1.25'))
        for line in ('derive: 1.25 s, manifest.json', 'derive: step models failed: bad input',
                     'unit models (1.25 s)', 'derive models: missing output'):
            self.assertIsNone(dwpatch.STEP_DONE.match(line))


class Lines(unittest.TestCase):
    """tools/derive/progress.py: the build's news, and what the patcher's screen keeps of it."""
    def setUp(self):
        from tools.derive import progress
        self.p = progress
        self.saved = progress._on, progress._sink, list(progress._context), progress._last, progress._held
        self.got = []
        progress._on = True
        progress.set_sink(self.got.append, ['cards 1/16'])

    def tearDown(self):
        p = self.p
        p._on, p._sink, p._context[:], p._last, p._held = self.saved

    def test_sections_and_items_name_where_the_build_is(self):
        p = self.p
        for card in p.items(['agumon', 'gabumon'], 'card', name=str.title):
            p._last = 0.0
            p.say('encoding the TIM')
        self.assertEqual(self.got[:2], ['cards 1/16 \u203a card 1/2 Agumon', 'cards 1/16 \u203a card 1/2 Agumon \u203a encoding the TIM'])
        self.assertIn('cards 1/16 \u203a card 2/2 Gabumon \u203a encoding the TIM', self.got)
        self.assertEqual(p._context, ['cards 1/16'])

    def test_a_line_said_too_soon_waits_and_still_goes_out(self):
        import time
        p = self.p
        p.say('first')
        p.say('second'); p.say('third')          # (within INTERVAL: held, the newest replaces the older)
        self.assertEqual(self.got, ['cards 1/16 \u203a first'])
        time.sleep(p.INTERVAL * 3)
        self.assertEqual(self.got, ['cards 1/16 \u203a first', 'cards 1/16 \u203a third'])

    def test_detach_drops_what_waits(self):
        import time
        p = self.p
        p.say('first'); p.say('late')
        p.detach()
        time.sleep(p.INTERVAL * 3)
        self.assertEqual(self.got, ['cards 1/16 \u203a first'])

    def test_off_says_nothing(self):
        p = self.p
        p._on = False
        with p.section('x'):
            p.say('y')
        self.assertEqual(list(p.items([1, 2], 'z')), [1, 2])
        self.assertEqual(self.got, [])


class Screen(unittest.TestCase):
    def test_the_latest_detail_and_how_long_ago_any_news_came(self):
        import os, tempfile, io
        with tempfile.TemporaryDirectory() as d:
            sc = dwpatch.Screen([('step:cards', 'building (cards)', 1)], os.path.join(d, 'log'), out=io.StringIO())
            sc.start('step:cards')
            sc.say('cards \u203a card 3/240 \u203a encoding the TIM')
            st = sc.state()
            self.assertEqual(st['detail'], 'cards \u203a card 3/240 \u203a encoding the TIM')
            self.assertLess(st['quiet'], 5)
            self.assertIn('  - cards ? card', sc.line()[0])   # (StringIO: no encoding, ASCII)
            sc.done(); sc.logf.close()


if __name__ == '__main__':
    unittest.main()
