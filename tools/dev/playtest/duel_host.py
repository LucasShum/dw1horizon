#!/usr/bin/env python3
"""Card duels on the host: the rule tests, and computer-against-computer games to balance cards and decks.

Run: python3 tools/dev/playtest/duel_host.py build/decomp-int [--games 400] [--skills A B]
     python3 tools/dev/playtest/duel_host.py build/decomp-int --rivals [--games 1000]

Compiles src/duel/duel_rules.c with the sanitizers, runs the rule tests, then plays every deck of
content/cards/duel-decks.json against every other and prints who wins, how long duels last and
what gets used. `--rivals` instead plays the starter deck and the five normal decks, with no habits, at skills 1 and
2 against each named rival (card_duel.RIVALS, its own skill and habits) and prints the player's share of wins: the
rivals' order on the dispenser follows it.
"""
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tools'))
import card_duel


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('tree', type=Path)
    parser.add_argument('--games', type=int, default=400, help='games per pair of decks')
    parser.add_argument('--skills', type=int, nargs=2, help='play every deck at these two skills, mirrors included')
    parser.add_argument('--rivals', action='store_true', help="the player's wins against each named rival")
    args = parser.parse_args()
    tree = args.tree.resolve()
    rows = card_duel.load()
    decks = json.loads(card_duel.DECKS.read_text())['decks']
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        exe = tmp / 'duel_host'
        subprocess.check_call(['gcc', '-std=c99', '-O1', '-g', '-Wall', '-Wextra', '-Werror',
                               '-fsanitize=address,undefined', '-fno-sanitize-recover=all',
                               '-I', str(tree / 'include'), str(Path(__file__).with_suffix('.c')),
                               str(tree / 'src/duel/duel_rules.c'), '-o', str(exe)])
        subprocess.check_call([str(exe), 'test'])
        (tmp / 'table.bin').write_bytes(card_duel.encode(rows))
        (tmp / 'decks.txt').write_text(''.join(
            f'{deck["skill"]} {card_duel.quirk_byte(deck.get("quirk"))} '
            + ' '.join(map(str, card_duel.deck_numbers(deck['cards'], rows))) + '\n' for deck in decks))
        if args.rivals:
            return rival_table(exe, tmp, decks, args.games)
        command = [str(exe), str(tmp / 'table.bin'), str(tmp / 'decks.txt'), str(args.games)]
        if args.skills:
            command += [str(skill) for skill in args.skills]
        out = subprocess.check_output(command, text=True)
    for line in out.splitlines():
        words = line.split()
        if words[0] == 'deck':
            index, wins, played = map(int, words[1:])
            print(f'{decks[index]["key"]:16} skill {decks[index]["skill"]}  wins {100 * wins / played:5.1f} %')
        elif words[0] != 'pair':
            print(line)
    return 0


def rival_table(exe, tmp, decks, games):
    """The player's wins against each rival: the starter deck, and the mean of the five normal decks."""
    first = card_duel.FIRST_RIVAL
    mids = [at for at, deck in enumerate(decks) if deck['key'].endswith('-normal')]
    wins = {}
    for skill in (1, 2):
        for me in [0] + mids:
            out = subprocess.check_output([str(exe), str(tmp / 'table.bin'), str(tmp / 'decks.txt'), str(games), 'vs',
                                           str(me), str(skill)], text=True)
            for line in out.splitlines():
                _, j, w, n = line.split()
                wins[skill, me, int(j)] = int(w) / int(n)
    print(f'{"rival":12} {"skill":>5} {"habits":>6}   starter s1  starter s2   normal s1   normal s2')
    for at in range(first, first + len(card_duel.RIVALS)):
        deck = decks[at]
        cells = []
        for me_set in ([0], mids):
            for skill in (1, 2):
                cells.append(100 * sum(wins[skill, me, at] for me in me_set) / len(me_set))
        print(f'{deck["key"][6:]:12} {deck["skill"]:5} {card_duel.quirk_byte(deck.get("quirk")):#6x}   '
              + '  '.join(f'{c:9.1f}%' for c in (cells[0], cells[1], cells[2], cells[3])))
    lesson = first + len(card_duel.RIVALS)
    print(f'{"lesson":12} {decks[lesson]["skill"]:5}          ' + '  '.join(
        f'{100 * wins[s, 0, lesson]:9.1f}%' for s in (1, 2)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
