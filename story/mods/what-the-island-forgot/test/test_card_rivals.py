"""Every card rival of tools/card_duel.py RIVALS has its offer in the mod: its trigger constant on its bit, a talk that
plays its deck while that trigger is clear, and the farm seat's deck swap in the library's section 53."""
import ast
import re
import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[4]
MOD = ROOT / 'story/mods/what-the-island-forgot'
sys.path.insert(0, str(ROOT))
from tools import card_duel  # noqa: E402

VIA_LIBRARY = {'palmon', 'vegiemon', 'andromon'}   # File City's top map: their talks jump to script 219 section 53


def constants():
    tree = ast.parse((MOD / 'state.py').read_text())
    names = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name) and node.targets[0].id.startswith('CARD_RIVAL_'):
            value = node.value
            names[node.targets[0].id] = names[value.id] if isinstance(value, ast.Name) else value.value
    return names


def offers():
    """(deck, constant, file) for each talk, or `if` in one, that sets pstat 138 and is guarded by
    `not trigger(CARD_RIVAL_*)`."""
    found = []
    for path in MOD.rglob('*.py'):
        if 'test' in path.parts:
            continue
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.FunctionDef):
                guard = ' '.join(ast.unparse(d) for d in node.decorator_list)
            elif isinstance(node, ast.If):
                guard = ast.unparse(node.test)
            else:
                continue
            consts = re.findall(r'not trigger\((CARD_RIVAL_\w+)\)', guard)
            decks = re.findall(r'pstat\(138\)\.set\((\d+)\)', ast.unparse(node))
            found += [(int(deck), const, path.name) for deck in decks for const in consts]
    return found


class CardRivals(unittest.TestCase):
    def test_each_rival_has_its_constant_on_its_bit(self):
        names = constants()
        for row in card_duel.RIVALS:
            with self.subTest(row['key']):
                self.assertEqual(names.get('CARD_RIVAL_' + row['key'].upper()), card_duel.CARD_RIVAL_TRIGGER + row['bit'])

    def test_each_rival_offers_its_own_deck_until_beaten(self):
        found = offers()
        for n, row in enumerate(card_duel.RIVALS):
            const = 'CARD_RIVAL_' + row['key'].upper()
            with self.subTest(row['key']):
                if row['key'] in VIA_LIBRARY:
                    continue
                deck = card_duel.rival_deck(n)
                self.assertEqual([f for f in found if f[0] == deck], [(deck, const, f[2]) for f in found if f[0] == deck])
                self.assertTrue(any(f[0] == deck for f in found), f'no talk plays deck {deck}')

    def test_the_farm_seat_swaps_in_vegiemons_deck(self):
        keys = [row['key'] for row in card_duel.RIVALS]
        palmon, vegiemon = (card_duel.rival_deck(keys.index(k)) for k in ('palmon', 'vegiemon'))
        offer = (MOD / 'city/card-duel-offer.py').read_text()
        self.assertIn(f'if pstat(138) == {palmon} and recruited(Species.Vegiemon):', offer)
        self.assertIn(f'pstat(138).set({vegiemon})', offer)
        farm = (MOD / 'city/file-city-services.py').read_text()
        self.assertIn('(recruited(Species.Palmon) or recruited(Species.Vegiemon))', farm)


if __name__ == '__main__':
    unittest.main()
