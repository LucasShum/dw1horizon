#!/usr/bin/env python3
"""Card duels on the host: the rule tests, and computer-against-computer games to balance cards and decks.

Run: python3 tools/dev/playtest/duel_host.py build/decomp-int [--games 400] [--skills A B]

Compiles src/duel/duel_rules.c with the sanitizers, runs the rule tests, then plays every deck of
content/cards/duel-decks.json against every other and prints who wins, how long duels last and
what gets used.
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
            f'{deck["skill"]} ' + ' '.join(map(str, card_duel.deck_numbers(deck['cards'], rows))) + '\n'
            for deck in decks))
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


if __name__ == '__main__':
    sys.exit(main())
