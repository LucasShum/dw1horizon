"""File City's Shell News board: Horizon's issues 9 and 10 are pages of one reader with the eight original issues."""
from pathlib import Path
from types import SimpleNamespace
import re
import unittest

from test_factory import handler
from test_story import Counter

BOARD = 'story/mods/what-the-island-forgot/arcs/news/board.py'
ROOT = Path(__file__).resolve().parents[4]


class NewsBoard(unittest.TestCase):
    def read(self, residents=(), **flags):
        env = {n: Counter() for n in ('shellmon_newspaper_started', 'myotismon_freed', 'news_kiwimon', 'news_hawkmon')}
        for name, value in flags.items():
            env[name].set(value)
        env.update(dws=lambda s: None, recruited=set(residents).__contains__,
                   Species=SimpleNamespace(Kiwimon='k', Birdramon='b', Hawkmon='h'))
        handler(BOARD, 'board_news', env)()
        return env

    def test_lone_lookout_flag(self):
        self.assertTrue(self.read(residents={'b'})['news_hawkmon'])

    def test_kiwimon_flag_after_myotismon_is_freed(self):
        self.assertTrue(self.read(myotismon_freed=True)['news_kiwimon'])
        self.assertFalse(self.read()['news_kiwimon'])

    def test_no_flag_once_they_live_in_the_city(self):
        env = self.read(residents={'b', 'h', 'k'}, myotismon_freed=True)
        self.assertFalse(env['news_hawkmon'])
        self.assertFalse(env['news_kiwimon'])

    def test_every_page_and_label_of_the_reader_exists(self):
        src = (ROOT / BOARD).read_text()
        labels = set(re.findall(r'^(pg_\w+):', src, re.M))
        self.assertEqual(labels, {'pg_n10', 'pg_n9'} | {f'pg_u{i}' for i in range(8)})
        self.assertTrue(set(re.findall(r'goto (pg_\w+);', src)) <= labels)
        for i in range(8):
            self.assertIn(f'text("s208.sec82.u{i}")', src)


if __name__ == '__main__':
    unittest.main()
