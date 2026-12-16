"""The Record Keeper's clues (arcs/residents/record-keeper.py): the false "all gathered" line and a clue for each new resident."""
import ast
import json
from pathlib import Path
from types import SimpleNamespace
import unittest

from test_story import Counter

ROOT = Path(__file__).resolve().parents[4]
MOD = ROOT / 'story/mods/what-the-island-forgot'
SOURCE = MOD / 'arcs/residents/record-keeper.py'
SOURCES = (SOURCE, MOD / 'arcs/residents/record-keeper-new.py')      # section 60 of library 204, then of 216
LANGUAGES = ('en', 'ca', 'de', 'es', 'fr', 'id', 'it', 'ja', 'pt-br', 'zh-hans', 'zh-hant')
# City residents (content/tables/city-residents.json, not hidden) the new clues are for; the game's own Record Keeper has none
# for them (Myotismon has the game's clue u47, "Myotismon is missing", and no new one).
NEW = ('WaruMonzaemon', 'Hawkmon', 'Armadillomon', 'Digmon', 'Phantomon', 'Candlemon', 'Wizardmon', 'Starmon', 'Solarmon',
       'Triceramon', 'Mushroomon', 'Mammothmon', 'Floramon', 'Pumpkinmon', 'Kiwimon', 'Tapirmon', 'Clockmon', 'Datamon',
       'Knightmon', 'Kotemon', 'Bearmon')
GAME_FLAGS = ('canyon_bandits_beaten', 'new_ogre_fortress_cleared', 'leomon_stone_taken', 'myotismon_joined_city',
              'record_keeper_intro_seen', 'news_hawkmon', 'myotismon_freed', 'ogre_fortress_cleared')


def species_names():
    species = {s['id']: s['name'] for p in (ROOT / 'content/species').glob('*.json') for s in [json.loads(p.read_text())]}
    return [(species[r['id']], r['hidden']) for r in json.loads((ROOT / 'content/tables/city-residents.json').read_text())]


class Lines(SimpleNamespace):
    def __getattr__(self, name): return f'{self._prefix}.{name}'


def run(recruited=(), flags=(), game_beaten=False, key_chains=0):
    said = []
    env = {name: Counter(1 if name in flags else 0) for name in GAME_FLAGS}
    env.update(hints_told=Counter(), hint_index=Counter(), key_chains=Counter(key_chains),
               canyon_cave_in=SimpleNamespace(collapsed='canyon_cave_in' in flags),
               engine=SimpleNamespace(game_beaten=game_beaten), recruited=set(recruited).__contains__,
               Species=SimpleNamespace(**{n: n for n, _ in species_names()}), say=said.append,
               t=lambda n: 't:' + n, k8=Lines(_prefix='k8'))
    env.update(text=SimpleNamespace(s211=SimpleNamespace(sec8=Lines(_prefix='k8'))), script=lambda n: SimpleNamespace(section=lambda *a, **k: (lambda fn: fn)), entity=lambda n: SimpleNamespace(say=said.append),
               jump_to_script=lambda script, section: env['new_clues']())      # section 60 of 204 ends in a jump to 216's
    for source in SOURCES:
        for node in ast.parse(source.read_text()).body:
            if isinstance(node, (ast.FunctionDef, ast.Assign)):
                if isinstance(node, ast.FunctionDef):
                    node.decorator_list = []
                exec(compile(ast.Module(body=[node], type_ignores=[]), str(source), 'exec'), env)
    env['clues']()
    return said, env


EVERYONE = [n for n, hidden in species_names() if not hidden]
ALL_FLAGS = ('canyon_cave_in', 'canyon_bandits_beaten', 'new_ogre_fortress_cleared', 'leomon_stone_taken', 'myotismon_joined_city',
             'news_hawkmon', 'myotismon_freed', 'ogre_fortress_cleared')


class RecordKeeper(unittest.TestCase):
    def test_the_speaker_is_the_game_s_own(self):
        # The library's speaker is the NPC of its slot 1, entity 5 + 1 (Angemon in Jijimon's house, the keeper in the Vault).
        base = (ROOT / 'story/base/zones/libraries/s211/script.py').read_text()
        self.assertIn('slot1 = lib.npc(None, slot=1)', base)
        for source in SOURCES:
            self.assertIn('speaker = entity(6)', source.read_text())

    def test_every_visible_resident_is_the_game_s_or_new_here(self):
        # A resident added to or taken from the roster needs its clue (or its removal) here, and in all 11 text files.
        original = set(EVERYONE) - set(NEW)         # the game's 47 and Myotismon, told by the game's clue u47
        self.assertEqual(len(original), 48)
        self.assertIn('Myotismon', original)
        self.assertEqual(set(NEW) - {n for n in EVERYONE}, set(), 'a new resident left the roster: drop its record.* lines')

    def test_every_new_resident_has_a_clue_in_all_languages(self):
        keys = {'record.' + n.lower() for n in NEW}
        for language in LANGUAGES:
            bank = json.loads((MOD / 'text' / f'{language}.json').read_text())
            self.assertEqual({k for k in bank if k.startswith('record.')}, keys, language)
            for key in keys:
                self.assertTrue(bank[key].strip(), (language, key))
        used = {n.value for source in SOURCES for n in ast.walk(ast.parse(source.read_text())) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
        self.assertTrue(keys <= used)

    def test_clues_name_no_digimon(self):
        # "A place or a habit, never a name": no clue says a resident's species.
        english = json.loads((MOD / 'text/en.json').read_text())
        for n in NEW:
            self.assertNotIn(n.lower(), english['record.' + n.lower()].lower(), n)

    def test_all_gathered_needs_the_whole_roster(self):
        said, env = run(recruited=EVERYONE, flags=ALL_FLAGS)
        self.assertEqual(said, ['k8.u4'])
        for missing in EVERYONE:
            said, _ = run(recruited=[n for n in EVERYONE if n != missing], flags=ALL_FLAGS, game_beaten=True)
            self.assertNotIn('k8.u4', said, missing)

    def test_prosperity_100_is_not_enough(self):
        # The false line of the game: 100 points reached with residents missing says nothing about gathering.
        said, _ = run(recruited=EVERYONE[:-1], flags=ALL_FLAGS)
        self.assertEqual(said[0], 'k8.u5')

    def test_a_clue_waits_for_the_game_s_own_ones_and_stops_at_three(self):
        # Every game clue is spent (all species of its list, the story flags up, the game beaten): the first new clues.
        spent = [n for n in EVERYONE if n not in NEW]
        said, env = run(recruited=spent, flags=ALL_FLAGS, game_beaten=True, key_chains=2)
        self.assertEqual(said, ['k8.u5', 't:record.warumonzaemon', 'k8.u6', 't:record.hawkmon',
                                'k8.u7', 't:record.armadillomon'])
        self.assertEqual(env['hints_told'], 0)

    def test_game_clues_come_first_in_the_game_s_rhythm(self):
        said, _ = run(game_beaten=False)
        self.assertEqual(said, ['k8.u5', 'k8.u8', 'k8.u6', 'k8.u9', 'k8.u7', 'k8.u10'])

    def test_the_last_ones_are_all_that_is_left(self):
        said, env = run(recruited=[n for n in EVERYONE if n != 'Bearmon'], flags=ALL_FLAGS, game_beaten=True, key_chains=2)
        # like the game's own last clue, the first one still says "And then..." before the chain runs out
        self.assertEqual(said, ['k8.u5', 't:record.bearmon', 'k8.u6'])
        self.assertEqual(env['hints_told'], 0)

    def test_a_gated_clue_waits_for_its_gate(self):
        spent = [n for n in EVERYONE if n not in ('Kiwimon', 'Kotemon', 'Hawkmon')]
        said, _ = run(recruited=spent, flags=('canyon_cave_in', 'canyon_bandits_beaten', 'new_ogre_fortress_cleared',
                                              'leomon_stone_taken', 'myotismon_joined_city'), game_beaten=True, key_chains=2)
        self.assertEqual(said, ['k8.u5'])
        said, _ = run(recruited=spent, flags=('canyon_cave_in', 'canyon_bandits_beaten', 'new_ogre_fortress_cleared',
                                              'leomon_stone_taken', 'myotismon_joined_city', 'myotismon_freed'), game_beaten=True, key_chains=2)
        self.assertEqual(said, ['k8.u5', 't:record.kiwimon', 'k8.u6'])


if __name__ == '__main__':
    unittest.main()
