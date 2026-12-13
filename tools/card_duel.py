#!/usr/bin/env python3
"""Card duels: what each collectible card is worth in a duel, and the decks.

  python3 tools/card_duel.py generate   write content/cards/duel.json and duel-decks.json from the species
  python3 tools/card_duel.py check      the committed files cover every card and every deck is legal
  python3 tools/card_duel.py encode OUT write the table the game reads (CARD/DUELTAB.BIN)
  python3 tools/card_duel.py rivals     write the named rivals' and the lesson's decks (RIVALS) into duel-decks.json
  python3 tools/card_duel.py script     write the rivals' duel (script 219 section 52) from RIVALS

`generate` gives every card a first value from its species (level, specialties, wild stats, rarity).
The json files are then the source: edit a row there to tune a card, `generate` is only for new cards
(`--all` rewrites every row). Rules: docs/mods/card-duels.md, engine: src/duel/duel_rules.c.
"""
import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DUEL = ROOT / 'content/cards/duel.json'
DECKS = ROOT / 'content/cards/duel-decks.json'
DUEL_TABLE_BYTES = 3 * 2048   # OVL_DUEL_TABLE (include/dw/memmap.h) up to OVL_DUEL_CARDTAB

LEVELS = ['rookie', 'champion', 'ultimate', 'mega']
COLOURS = ['fire', 'ice', 'nature', 'dark', 'rare']
EFFECTS = ['none', 'counter-circle', 'counter-triangle', 'counter-cross', 'zero-circle', 'zero-triangle',
           'zero-cross', 'first', 'drain', 'crash', 'jam', 'triple-fire', 'triple-ice', 'triple-nature',
           'triple-dark', 'triple-rare']
SUPPORTS = ['none', 'power', 'power-circle', 'power-triangle', 'power-cross', 'weaken', 'heal', 'zero-circle',
            'zero-triangle', 'zero-cross', 'first', 'double-low', 'hand', 'silence', 'double-vs', 'underdog',
            'points', 'same-colour']
DECK_SIZE = 30
COPIES_MAX = 4
ROW = struct.Struct('<12B')

# cards the story keeps for later: no rival deck holds them and no duel gives them as its prize (flag bit 1)
KEPT = {'neocrimson', 'chaoslord'}

# The card rivals, easiest first. Rival n plays deck rival_deck(n): FIRST_RIVAL + n, skipping LESSON_DECK. Each is a
# Digimon met in the world with a deck of its colours (build_deck's strength 0..3, then its own cards), the computer's
# skill, its habits (the deck row's spare byte, DUEL_Q_* in include/dw/duel.h), the card the first win against it pays
# (`signature`), its `bit` in the saved record of the rivals beaten (trigger CARD_RIVAL_TRIGGER + bit: the saved wide
# registers w0-w1, TRIGGER_CARD_RIVAL_BASE in include/dw/ids.h; two rivals may share one, then beating either counts)
# and `lines`, the first of its three lines in the dispenser's library (s219.sec51.u<lines>: before the duel, after a
# win, after a loss). `script` writes the duel (script 219 section 52) from this table; the talk that offers it is the
# rival's own (story/mods/what-the-island-forgot/, docs/mods/card-duels.md). Adding a rival: a row here, `rivals`,
# its lines in text/*/dialogue/libraries.json, `script`, and its talk's offer.
FIRST_RIVAL = 16
LESSON_DECK = 24
CARD_RIVAL_TRIGGER = 0x9000
CARD_RIVAL_BITS = 32
RIVALS = [
    {'key': 'palmon', 'colours': ['nature'], 'strength': 0, 'skill': 0, 'own': {'palmon': 4},
     'quirk': {'supports': 'freely'}, 'signature': 'palmon',
     'bit': 0, 'lines': 78},
    {'key': 'penguinmon', 'colours': ['ice'], 'strength': 0, 'skill': 0, 'own': {'penguinmon': 4},
     'quirk': {'favourite': 'circle', 'fondness': 60}, 'signature': 'penguinmon',
     'bit': 1, 'lines': 81},
    {'key': 'meramon', 'colours': ['fire'], 'strength': 1, 'skill': 0, 'own': {'meramon': 3},
     'quirk': {'favourite': 'circle', 'fondness': 40, 'feeder': True}, 'signature': 'meramon',
     'bit': 2, 'lines': 84},
    {'key': 'bakemon', 'colours': ['dark'], 'strength': 1, 'skill': 1, 'own': {'bakemon': 3},
     'quirk': {'favourite': 'cross', 'fondness': 80}, 'signature': 'bakemon',
     'bit': 3, 'lines': 87},
    {'key': 'leomon', 'colours': ['rare'], 'strength': 1, 'skill': 1, 'own': {'leomon': 3},
     'quirk': {'favourite': 'circle', 'fondness': 60, 'supports': 'saved'}, 'signature': 'leomon',
     'bit': 4, 'lines': 90},
    {'key': 'myotismon', 'colours': ['dark'], 'strength': 2, 'skill': 1, 'own': {'myotismon': 2},
     'quirk': {'feeder': True}, 'signature': 'myotismon',
     'bit': 5, 'lines': 93},
    {'key': 'andromon', 'colours': ['rare'], 'strength': 2, 'skill': 2, 'own': {'andromon': 2},
     'quirk': {'feeder': True}, 'signature': 'andromon',
     'bit': 6, 'lines': 96},
    {'key': 'monzaemon', 'colours': ['nature'], 'strength': 3, 'skill': 2, 'own': {'monzaemon': 2},
     'quirk': {'feeder': True}, 'signature': 'monzaemon',
     'bit': 7, 'lines': 99},
    {'key': 'vegiemon', 'colours': ['nature'], 'strength': 1, 'skill': 1, 'own': {'vegiemon': 3},
     'quirk': {'supports': 'hoarded'}, 'signature': 'vegiemon',
     'bit': 0, 'lines': 105},
    {'key': 'botamon', 'colours': ['fire'], 'strength': 0, 'skill': 0, 'own': {'botamon': 4},
     'quirk': {'supports': 'freely'}, 'signature': 'botamon',
     'bit': 8, 'lines': 108},
    {'key': 'poyomon', 'colours': ['nature', 'ice'], 'strength': 1, 'skill': 1, 'own': {'poyomon': 4},
     'quirk': {'favourite': 'triangle', 'fondness': 60}, 'signature': 'poyomon',
     'bit': 9, 'lines': 111},
    {'key': 'punimon', 'colours': ['nature'], 'strength': 1, 'skill': 0, 'own': {'punimon': 4},
     'quirk': {'favourite': 'cross', 'fondness': 40}, 'signature': 'punimon',
     'bit': 10, 'lines': 114},
    {'key': 'koromon', 'colours': ['fire'], 'strength': 1, 'skill': 0, 'own': {'koromon': 4},
     'quirk': {'feeder': True}, 'signature': 'koromon',
     'bit': 11, 'lines': 117},
    {'key': 'tokomon', 'colours': ['rare'], 'strength': 1, 'skill': 0, 'own': {'tokomon': 4},
     'quirk': {'supports': 'saved'}, 'signature': 'tokomon',
     'bit': 12, 'lines': 120},
    {'key': 'demimeramon', 'colours': ['fire'], 'strength': 0, 'skill': 1, 'own': {'demimeramon': 4},
     'quirk': {'favourite': 'circle', 'fondness': 80}, 'signature': 'demimeramon',
     'bit': 13, 'lines': 123},
    {'key': 'sukamon', 'colours': ['dark'], 'strength': 0, 'skill': 1, 'own': {'sukamon': 3},
     'quirk': {'feeder': True, 'supports': 'freely'}, 'signature': 'sukamon',
     'bit': 14, 'lines': 126},
    {'key': 'gekomon', 'colours': ['ice'], 'strength': 1, 'skill': 1, 'own': {'gekomon': 3},
     'quirk': {'favourite': 'triangle', 'fondness': 60}, 'signature': 'gekomon',
     'bit': 15, 'lines': 129},
    {'key': 'drimogemon', 'colours': ['nature'], 'strength': 1, 'skill': 1, 'own': {'drimogemon': 3},
     'quirk': {'favourite': 'cross', 'fondness': 40, 'supports': 'freely'}, 'signature': 'drimogemon',
     'bit': 16, 'lines': 132},
    {'key': 'kabuterimon', 'colours': ['nature'], 'strength': 2, 'skill': 2, 'own': {'kabuterimon': 3},
     'quirk': {'feeder': True}, 'signature': 'kabuterimon',
     'bit': 17, 'lines': 135},
    {'key': 'kuwagamon', 'colours': ['dark'], 'strength': 2, 'skill': 2, 'own': {'kuwagamon': 3},
     'quirk': {'feeder': True, 'supports': 'freely'}, 'signature': 'kuwagamon',
     'bit': 18, 'lines': 138},
    {'key': 'monochromon', 'colours': ['nature'], 'strength': 3, 'skill': 2, 'own': {'monochromon': 2},
     'quirk': {'feeder': True, 'supports': 'freely'}, 'signature': 'monochromon',
     'bit': 19, 'lines': 141},
    {'key': 'saberdramon', 'colours': ['fire'], 'strength': 3, 'skill': 2, 'own': {'saberdramon': 2},
     'quirk': {'feeder': True, 'supports': 'freely'}, 'signature': 'saberdramon',
     'bit': 20, 'lines': 144},
]


def rival_deck(n):
    """The deck number rival n plays (pstat 138, card_duel_rival)."""
    deck = FIRST_RIVAL + n
    return deck + 1 if deck >= LESSON_DECK else deck


# the guided first duel's rival: weak Rookies and a few Champions, careless, no prize (DUEL_Q_LESSON)
LESSON = {'key': 'lesson', 'colours': ['ice'], 'strength': 0, 'skill': 0, 'own': {},
          'shape': {'rookie': 22, 'champion': 8, 'ultimate': 0, 'mega': 0}, 'quirk': {'lesson': True}}
BUTTONS = ['circle', 'triangle', 'cross']
SUPPORT_HABITS = ['reckoned', 'freely', 'saved', 'hoarded']


def quirk_byte(quirk):
    """A rival's habits as the deck row's spare byte (DUEL_Q_* in include/dw/duel.h)."""
    quirk = quirk or {}
    unknown = set(quirk) - {'favourite', 'fondness', 'supports', 'feeder', 'lesson'}
    if unknown:
        raise ValueError(f'unknown habits {sorted(unknown)}')
    value = 0
    if quirk.get('favourite'):
        fondness = quirk.get('fondness', 20)
        if fondness not in (20, 40, 60, 80):
            raise ValueError('fondness is 20, 40, 60 or 80')
        value |= BUTTONS.index(quirk['favourite']) + 1 | (fondness // 20 - 1) << 2
    value |= SUPPORT_HABITS.index(quirk.get('supports', 'reckoned')) << 4
    value |= 0x40 if quirk.get('feeder') else 0
    value |= 0x80 if quirk.get('lesson') else 0
    return value

# the duel colours a specialty can stand for; Battle is every fighter's, so it takes whichever is short of cards
COLOURS_OF = {
    'fire': ['fire'], 'battle': ['fire', 'dark', 'rare'],
    'ice': ['ice'], 'water': ['ice'],
    'nature': ['nature'], 'air': ['nature'], 'earth': ['nature'],
    'dark': ['dark'], 'filth': ['dark'],
    'mech': ['rare'], 'light': ['rare'], 'weapon': ['rare'],
}

# level band: HP low/high, circle low/high, evolution cost choices, points given when fed
BANDS = {
    'baby': (400, 550, 120, 200, (0,), (30,)),
    'rookie': (700, 950, 260, 360, (0,), (20,)),
    'champion': (1100, 1450, 400, 540, (10, 20, 20, 30), (10, 20)),
    'ultimate': (1600, 2000, 560, 720, (30, 30, 40), (20,)),
    'mega': (2100, 2500, 700, 860, (40, 50), (20,)),
}

# cross effects by colour, with their weight
CROSS = {
    'fire': [('counter-circle', 3), ('triple-nature', 2), ('crash', 2), ('first', 2), ('zero-triangle', 1),
             ('drain', 1), ('jam', 1)],
    'ice': [('zero-circle', 3), ('counter-triangle', 2), ('triple-fire', 2), ('jam', 2), ('first', 1),
            ('drain', 1), ('counter-cross', 1)],
    'nature': [('first', 3), ('drain', 2), ('triple-ice', 2), ('zero-cross', 2), ('counter-circle', 1),
               ('jam', 1), ('crash', 1)],
    'dark': [('drain', 3), ('jam', 3), ('crash', 2), ('triple-rare', 2), ('counter-cross', 1),
             ('zero-triangle', 1)],
    'rare': [('counter-triangle', 2), ('counter-cross', 2), ('zero-circle', 2), ('triple-dark', 2),
             ('first', 1), ('jam', 1), ('crash', 1)],
}
# the cross attack's own power, as a share of the circle's
CROSS_POWER = {'counter': 0, 'zero': 0.35, 'first': 0.5, 'drain': 0.45, 'crash': 0, 'jam': 0.5, 'triple': 0.4}

# support effects by level: (effect, amounts, weight); 'colour' = a colour for the amount
SUPPORT = {
    'baby': [('points', (20, 30), 3), ('heal', (300, 400), 2), ('power', (200, 300), 2), ('first', (0,), 1),
             ('zero-circle', (0,), 1)],
    'rookie': [('power', (100, 150, 200), 3), ('power-circle', (200, 300), 2), ('power-triangle', (300, 400), 2),
               ('heal', (200, 300), 2), ('weaken', (100, 200), 2), ('same-colour', (300,), 2),
               ('hand', (50, 100), 1), ('underdog', (0,), 1), ('points', (10, 20), 1)],
    'champion': [('power', (200,), 2), ('power-cross', (300, 400), 2), ('weaken', (200, 300), 2),
                 ('zero-triangle', (0,), 1), ('zero-cross', (0,), 1), ('double-vs', 'colour', 2),
                 ('double-low', (0,), 1), ('silence', (0,), 2), ('first', (0,), 1), ('same-colour', (400,), 2)],
    'ultimate': [('weaken', (300,), 2), ('zero-circle', (0,), 1), ('double-low', (0,), 2),
                 ('double-vs', 'colour', 2), ('silence', (0,), 2), ('power', (300,), 2), ('heal', (500,), 2)],
    'mega': [('zero-circle', (0,), 1), ('power', (400,), 2), ('heal', (600,), 2), ('silence', (0,), 2),
             ('double-vs', 'colour', 2), ('weaken', (400,), 2)],
}


def card_list():
    """Every collectible card: (number, key, species row, rarity)."""
    species = {}
    for path in (ROOT / 'content/species').glob('*.json'):
        row = json.loads(path.read_text())
        species[row['id']] = row
    cards = []
    originals = json.loads((ROOT / 'content/tables/cards.json').read_text())['cards']
    for number, row in enumerate(originals):
        if 1 <= number <= 64:
            cards.append((number, species[row['species']]['name'].lower(), species[row['species']], row['rarity']))
    for row in json.loads((ROOT / 'content/cards/new.json').read_text())['cards']:
        cards.append((row['number'], row['key'], species[row['species']], row['rarity']))
    return sorted(cards, key=lambda card: card[0])


class Dice:
    """Repeatable choices for one card: the same key always gives the same card."""

    def __init__(self, key):
        self.key = key
        self.count = 0

    def unit(self):
        digest = hashlib.sha256(f'{self.key}/{self.count}'.encode()).digest()
        self.count += 1
        return int.from_bytes(digest[:6], 'big') / 2 ** 48

    def pick(self, options):
        return options[int(self.unit() * len(options))]

    def weighted(self, options):
        total = sum(option[-1] for option in options)
        at = self.unit() * total
        for option in options:
            at -= option[-1]
            if at < 0:
                return option
        return options[-1]


def tens(value):
    return int(round(value / 10.0)) * 10


def make_card(number, key, species, rarity, colour):
    dice = Dice(key)
    baby = species['level'] in ('fresh', 'in-training')
    band = BANDS['baby' if baby else species['level']]
    # how much of the card is attack and how much is body
    lean = dice.unit()
    wild = species.get('wild')
    if wild and wild['off'] + wild['def'] > 0:
        lean = 0.5 * lean + 0.5 * min(1.0, max(0.0, 0.5 + 1.2 * (wild['off'] - wild['def']) / (wild['off'] + wild['def'])))
    budget = 0.3 + 0.4 * dice.unit() + 0.05 * (4 - rarity)
    body = min(1.0, max(0.0, budget + (0.5 - lean) * 0.6))
    attack = min(1.0, max(0.0, budget + (lean - 0.5) * 0.6))
    hp = tens(band[0] + (band[1] - band[0]) * body)
    circle = tens(band[2] + (band[3] - band[2]) * attack)
    triangle = tens(circle * (0.62 + 0.16 * dice.unit()))
    effect = dice.weighted(CROSS[colour])[0]
    cross = tens(circle * CROSS_POWER[effect.split('-')[0]])
    name, amounts, _ = dice.weighted(SUPPORT['baby' if baby else species['level']])
    amount = dice.pick([c for c in COLOURS if c != colour]) if amounts == 'colour' else dice.pick(amounts)
    return {
        'number': number, 'key': key, 'name': species['name'],
        'level': 'rookie' if baby else species['level'], 'colour': colour,
        'hp': hp, 'circle': circle, 'triangle': triangle, 'cross': cross, 'effect': effect,
        'cost': dice.pick(band[4]), 'plus': dice.pick(band[5]),
        'support': name, 'amount': amount,
    }


def duel_level(species):
    return 'rookie' if species['level'] in ('fresh', 'in-training') else species['level']


# cards whose colour is known from the card game and that their specialties would get wrong
COLOUR_PIN = {'gabumon': 'ice', 'weregarurumon': 'ice', 'agumon-lava': 'fire', 'armadillomon': 'nature'}

# the fewest cards a colour may have at each level, so that a deck of one colour can be built
COLOUR_MIN = {'rookie': 10, 'champion': 14, 'ultimate': 10, 'mega': 8}


def colour_choices(species):
    """The colours a card may take, best first: its specialties in order, then what Battle allows."""
    specialties = [s for s in species.get('specialties') or [] if s]
    choices = []
    for specialty in specialties:
        if specialty != 'battle':
            choices += [colour for colour in COLOURS_OF.get(specialty, []) if colour not in choices]
    own = len(choices)
    if 'battle' in specialties:
        choices += [colour for colour in COLOURS_OF['battle'] if colour not in choices]
    return (choices, own) if choices else (list(COLOURS), 0)


def assign_colours(cards, old):
    """Each card takes the colour of its first specialty; where a colour is left short of cards at a level,
    cards whose other specialties allow it move over from the fullest colours. Rows already written keep theirs.
    """
    colour = {}
    level = {}
    for number, key, species, _ in cards:
        level[key] = duel_level(species)
        colour[key] = old[key]['colour'] if key in old else COLOUR_PIN.get(key) or colour_choices(species)[0][0]
    species_of = {key: species for _, key, species, _ in cards}
    for wanted, least in COLOUR_MIN.items():
        while True:
            count = {c: 0 for c in COLOURS}
            for key in colour:
                if level[key] == wanted:
                    count[colour[key]] += 1
            short = min(COLOURS, key=lambda c: count[c])
            if count[short] >= least:
                break
            moves = []
            for key in colour:
                choices, own = colour_choices(species_of[key])
                if level[key] == wanted and key not in old and key not in COLOUR_PIN and colour[key] != short and short in choices \
                        and count[colour[key]] > least:
                    at = choices.index(short)
                    moves.append((at + (3 if at >= own else 0), -count[colour[key]], key))
            if not moves:
                raise ValueError(f'no {wanted} card can become {short}')
            colour[min(moves)[2]] = short
    return colour


def load():
    return json.loads(DUEL.read_text())['cards']


def dump(path, top, rows):
    lines = ',\n'.join('    ' + json.dumps(row, ensure_ascii=False) for row in rows)
    path.write_text('{\n  "%s": [\n%s\n  ]\n}\n' % (top, lines))


def encode(rows):
    """The table the game reads: one 12-byte row per card number, zeros where there is no card."""
    table = bytearray(ROW.size * (max(row['number'] for row in rows) + 1))
    for row in rows:
        amount = row['amount']
        arg = COLOURS.index(amount) if isinstance(amount, str) else amount // 10
        values = (LEVELS.index(row['level']), COLOURS.index(row['colour']), row['hp'] // 10, row['circle'] // 10,
                  row['triangle'] // 10, row['cross'] // 10, row['cost'] // 10, row['plus'] // 10,
                  EFFECTS.index(row['effect']), SUPPORTS.index(row['support']), arg,
                  3 if row['key'] in KEPT else 1)
        ROW.pack_into(table, ROW.size * row['number'], *values)
    return bytes(table)


def encode_disc(rows=None, decks=None):
    """CARD/DUELTAB.BIN as the duel's screen reads it: how many card rows and decks, the rows, then each deck (the
    computer's skill, a spare byte and its 30 card numbers). The first deck is the player's."""
    rows = load() if rows is None else rows
    decks = json.loads(DECKS.read_text())['decks'] if decks is None else decks
    table = encode(rows)
    out = bytearray(struct.pack('<HH', len(table) // ROW.size, len(decks)) + table)
    for deck in decks:
        numbers = deck_numbers(deck['cards'], rows)
        if len(numbers) != 30:
            raise SystemExit(f'deck {deck["key"]}: {len(numbers)} cards')
        out += struct.pack('<BB30H', deck['skill'], quirk_byte(deck.get('quirk')), *numbers)
    if len(out) > DUEL_TABLE_BYTES:   # the game reads it whole into OVL_DUEL_TABLE; CARDTAB.BIN follows
        raise SystemExit(f'DUELTAB.BIN is {len(out)} bytes, past its {DUEL_TABLE_BYTES} (three sectors): fewer decks')
    return bytes(out)


def build_deck(rows, colours, seed, strength, shape=None, own=None):
    """A playable deck of the given colours: a line to evolve along, and enough Rookies to always have a fighter.

    strength 0..3 picks from the weaker third, all, the stronger third or the strongest fifth of each level. `own`: cards that go in
    first, {key: copies}; they take places of their level.
    """
    dice = Dice(f'deck/{seed}')
    shape = dict(shape or {'rookie': 15, 'champion': 9, 'ultimate': 4, 'mega': 2})
    level_of = {row['key']: row['level'] for row in rows}
    deck = []
    for key, copies in (own or {}).items():
        shape[level_of[key]] -= copies
        deck.append({'card': key, 'copies': copies})
    for level, count in shape.items():
        every = [row for row in rows if row['level'] == level and row['colour'] in colours and row['key'] not in KEPT
                 and row['key'] not in (own or {})]
        every.sort(key=lambda row: row['hp'] + 2 * row['circle'])
        third = max(4, len(every) // 3)
        pool = (every[:third] if strength == 0 else every if strength == 1 else every[-third:] if strength == 2
                else every[-max(4, len(every) // 5):])
        if len(pool) * COPIES_MAX < count:
            pool = every
        if len(pool) * COPIES_MAX < count:
            raise ValueError(f'deck {seed}: not enough {level} cards')
        limit = min(COPIES_MAX, max(2, -(-count // len(pool))))
        copies = {}
        while count:
            row = dice.pick(pool)
            if copies.get(row['key'], 0) >= limit:
                continue
            copies[row['key']] = copies.get(row['key'], 0) + 1
            count -= 1
        deck += [{'card': key, 'copies': n} for key, n in sorted(copies.items())]
    return deck


def deck_numbers(deck, rows):
    number = {row['key']: row['number'] for row in rows}
    return [number[entry['card']] for entry in deck for _ in range(entry['copies'])]


def generate(rewrite):
    old = {row['key']: row for row in load()} if DUEL.exists() and not rewrite else {}
    cards = card_list()
    colour = assign_colours(cards, old)
    rows = [old.get(key) or make_card(number, key, species, rarity, colour[key])
            for number, key, species, rarity in cards]
    dump(DUEL, 'cards', rows)
    if rewrite or not DECKS.exists():
        decks = []
        for strength, tier in enumerate(('easy', 'normal', 'hard')):
            for colour in COLOURS:
                decks.append({'key': f'{colour}-{tier}', 'skill': strength,
                              'cards': build_deck(rows, [colour], f'{colour}-{tier}', strength)})
        decks.insert(0, {'key': 'starter', 'skill': 1, 'cards': build_deck(rows, ['fire'], 'starter', 0)})
        DECKS.write_text(json.dumps({'decks': decks}, indent=1, ensure_ascii=False) + '\n')
    print(f'{len(rows)} cards, {len(json.loads(DECKS.read_text())["decks"])} decks')


def rivals():
    """The rivals' and the lesson's decks, written from RIVALS and LESSON over places FIRST_RIVAL and on."""
    rows = load()
    decks = json.loads(DECKS.read_text())['decks'][:FIRST_RIVAL]
    order = RIVALS[:LESSON_DECK - FIRST_RIVAL] + [LESSON] + RIVALS[LESSON_DECK - FIRST_RIVAL:]
    for spec in order:
        deck = {'key': spec['key'] if spec is LESSON else f'rival-{spec["key"]}', 'skill': spec['skill'],
                'quirk': spec['quirk'],
                'cards': build_deck(rows, spec['colours'], f'rival/{spec["key"]}', spec['strength'],
                                    spec.get('shape'), spec['own'])}
        if spec.get('signature'):
            deck['signature'] = spec['signature']
        decks.append(deck)
    DECKS.write_text(json.dumps({'decks': decks}, indent=1, ensure_ascii=False) + '\n')
    print(f'{len(RIVALS)} rivals from deck {FIRST_RIVAL}, the lesson deck {LESSON_DECK}')


SCRIPT = ROOT / 'story/base/zones/libraries/s219/script.py'
SCRIPT_BEGIN = '        // the rivals (tools/card_duel.py RIVALS; `card_duel.py script` writes from here to the end mark)\n'
SCRIPT_END = '        // end of what card_duel.py writes\n'


def script_section():
    """The rivals' duel, section 52 of the dispenser's library: the rival's line, the duel, the result; a win's line,
    the first win's card and bit, and the medal Card Master once every bit is set; a loss's line."""
    number = {row['key']: row['number'] for row in load()}
    say = lambda n: f'say(narrator, text("s219.sec51.u{n}"));'
    out = [SCRIPT_BEGIN]
    for n, spec in enumerate(RIVALS):
        out.append(f'        if (card_duel_rival == {rival_deck(n)}) {{ {say(spec["lines"])} }}\n')
    out.append('        card_duel_result = 0;\n'
               '        call_digimon_routine(21);\n'
               '        await entity(213);    // until the duel ends (the routine returns at once)\n'
               '        if (card_duel_result == 1) {\n'
               '            say(tamer, text("s219.sec51.u71"));\n')
    for n, spec in enumerate(RIVALS):
        flag = CARD_RIVAL_TRIGGER + spec['bit']
        out.append(f'            if (card_duel_rival == {rival_deck(n)}) {{\n'
                   f'                {say(spec["lines"] + 1)}\n'
                   f'                if (!trigger({flag})) {{    // rival bit {spec["bit"]}: the first win\n'
                   f'                    set_trigger({flag});\n'
                   f'                    give_card({number[spec["signature"]]});    // {spec["signature"]}\n'
                   f'                    say(tamer, text("s219.sec51.u76"));\n'
                   f'                }}\n'
                   f'            }}\n')
    bits = sorted({spec['bit'] for spec in RIVALS})
    words = [sum(1 << (b - 16 * w) for b in bits if b // 16 == w) for w in range(CARD_RIVAL_BITS // 16)]
    every = ' && '.join(f'w{w} == {mask}' for w, mask in enumerate(words) if mask)
    out.append(f'            // every rival beaten (its bit in w0-w1): medal 29, Card Master, with the base\'s medal line\n'
               f'            if ({every} && !engine.medal_card_master) {{\n'
               '                engine.medal_card_master = true;\n'
               '                sound(0, 7);\n'
               '                say(narrator, text("s162.sec254.u3"));\n'
               '            }\n'
               '        } else if (card_duel_result == 2) {\n'
               '            say(tamer, text("s219.sec51.u72"));\n')
    for n, spec in enumerate(RIVALS):
        out.append(f'            if (card_duel_rival == {rival_deck(n)}) {{ {say(spec["lines"] + 2)} }}\n')
    out.append('        } else {\n'
               '            say(tamer, text("s219.sec51.u73"));\n'
               '        }\n' + SCRIPT_END)
    return ''.join(out)


def written_section():
    text = SCRIPT.read_text()
    if SCRIPT_BEGIN not in text or SCRIPT_END not in text:
        return None
    return SCRIPT_BEGIN + text.split(SCRIPT_BEGIN, 1)[1].split(SCRIPT_END, 1)[0] + SCRIPT_END


def write_script():
    old = written_section()
    if old is None:
        raise SystemExit(f'{SCRIPT}: no {SCRIPT_BEGIN.strip()!r} mark')
    SCRIPT.write_text(SCRIPT.read_text().replace(old, script_section()))
    print(f'{SCRIPT.relative_to(ROOT)}: {len(RIVALS)} rivals')


def hint_width_errors():
    """The practice duel's hints share the table's ribbon, one line of the text area: in either font a hint wider than
    252 pixels is drawn tight through the font's 176-pixel strip and loses its end, and a glyph starting at 244 or
    later is not drawn at all (font.c TEXT_DRAW_LIMIT)."""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from tools.fontgen import text_width
    from tools.localize.check import ui_width
    errors = []
    for names in sorted((ROOT / 'text').glob('*/names.json')):
        if names.parent.is_symlink() or names.is_symlink():
            continue
        for key, text in json.loads(names.read_text(encoding='utf-8')).items():
            if not key.startswith('duel.DUEL_STR_H_'):
                continue
            for face in ('a', 'b'):
                if text_width(text, face) > 252 or text_width(text.rstrip()[:-1], face) >= 240:
                    errors.append(f'{names.parent.name} {key}: too wide for the ribbon in font {face}')
            # the localization audit measures every literal UI string against 244 px in the original base font
            lang = 'en' if names.parent.name == 'ours' else names.parent.name
            if ui_width(text, 'original', lang) > 244:
                errors.append(f'{names.parent.name} {key}: over 244 px in the original font (localization audit)')
    return errors


def check():
    rows = load()
    wanted = {number: key for number, key, _, _ in card_list()}
    have = {row['number']: row['key'] for row in rows}
    errors = []
    if wanted != have:
        errors.append(f'cards differ from the album: {sorted(set(wanted.items()) ^ set(have.items()))[:6]}')
    for row in rows:
        for field in ('hp', 'circle', 'triangle', 'cross', 'cost', 'plus'):
            if row[field] % 10 or not 0 <= row[field] <= 2550:
                errors.append(f'{row["key"]}: {field} {row[field]} is not a multiple of 10 up to 2550')
        if row['level'] not in LEVELS or row['colour'] not in COLOURS or row['effect'] not in EFFECTS[1:] \
                or row['support'] not in SUPPORTS[1:]:
            errors.append(f'{row["key"]}: unknown level, colour, effect or support')
        if (row['cost'] == 0) != (row['level'] == 'rookie'):
            errors.append(f'{row["key"]}: only Rookies cost nothing')
    decks = json.loads(DECKS.read_text())['decks']
    keys = {row['key'] for row in rows}
    places = [(rival_deck(n), spec) for n, spec in enumerate(RIVALS)] + [(LESSON_DECK, LESSON)]
    for at, spec in places:
        want = spec['key'] if spec is LESSON else f'rival-{spec["key"]}'
        if len(decks) <= at or decks[at]['key'] != want:
            errors.append(f'deck {at} is not {want} (the dispenser\'s script counts on the order)')
    bits = [spec['bit'] for spec in RIVALS]
    if not all(0 <= bit < CARD_RIVAL_BITS for bit in bits) or sorted(set(bits)) != list(range(len(set(bits)))):
        errors.append(f'rival bits {bits}: each in 0..{CARD_RIVAL_BITS - 1}, together 0..n with no gap')
    if script_section() != written_section():
        errors.append(f'{SCRIPT.relative_to(ROOT)}: the rivals\' duel is not the one RIVALS gives (run `card_duel.py script`)')
        if spec.get('signature') and (spec['signature'] not in keys or spec['signature'] in KEPT):
            errors.append(f'{want}: signature {spec["signature"]} is not a card a duel may give')
    for at, deck in enumerate(decks):
        kept = sorted({entry['card'] for entry in deck['cards']} & KEPT)
        if at and kept:
            errors.append(f'deck {deck["key"]}: holds {kept}, which the story keeps for later')
        if deck.get('signature') in KEPT:
            errors.append(f'deck {deck["key"]}: its signature card is kept for later')
        try:
            quirk_byte(deck.get('quirk'))
        except ValueError as error:
            errors.append(f'deck {deck["key"]}: {error}')
        numbers = deck_numbers(deck['cards'], rows)
        if len(numbers) != DECK_SIZE or any(entry['copies'] > COPIES_MAX for entry in deck['cards']):
            errors.append(f'deck {deck["key"]}: {len(numbers)} cards or too many copies')
        if not any(row['level'] == 'rookie' for row in rows if row['number'] in numbers):
            errors.append(f'deck {deck["key"]}: no Rookie')
    errors += hint_width_errors()
    for error in errors:
        print('error:', error)
    return 1 if errors else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('generate').add_argument('--all', action='store_true', help='rewrite every card and deck')
    sub.add_parser('check')
    sub.add_parser('rivals', help='write the rivals\' decks from RIVALS')
    sub.add_parser('script', help='write the rivals\' duel (script 219 section 52) from RIVALS')
    sub.add_parser('encode', help='write CARD/DUELTAB.BIN').add_argument('out', type=Path)
    args = parser.parse_args()
    if args.command == 'generate':
        generate(args.all)
    elif args.command == 'check':
        return check()
    elif args.command == 'rivals':
        rivals()
    elif args.command == 'script':
        write_script()
    else:
        args.out.write_bytes(encode_disc())
    return 0


if __name__ == '__main__':
    sys.exit(main())
