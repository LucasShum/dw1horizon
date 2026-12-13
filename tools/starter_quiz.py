#!/usr/bin/env python3
"""Validate and enumerate Jijimon's deterministic starter quiz (3**7 paths)."""
import collections
import itertools
import json
from pathlib import Path
import re
import struct

from languages import CODES

ROOT = Path(__file__).resolve().parents[1]
AXES = ('battle', 'fire', 'ice', 'nature', 'air', 'vaccine', 'data', 'virus',
        'bold', 'calm', 'cunning')
GROUPS = ((1, 5), (5, 8), (8, 11))  # 'battle' (axis 0) is not scored: the grid has four elements
COUNT = 36  # starters
GRID = 36  # cells: 4 elements x 3 attributes x 3 temperaments
SLOTS = 38  # uint16 species ids in the executable's list (MOD_QUIZ_COUNT); spare ones hold 0xFFFF
WEIGHTS = SLOTS * 2  # 63 sparse weight bytes
CELLS = WEIGHTS + 63  # 36 cell indices in 45 bytes
VANILLA_CELLS = CELLS + 45  # 45 more, read with NEW DIGIMON off
SIZE = (VANILLA_CELLS + 45 + 3) & ~3  # align the int32 table tail
# These partner Rookie recolours are reached by evolution, never as a quiz result.
RECOLOURS = {
    71: 'SnowAgumon', 74: 'Dokunemon', 82: 'Psychemon', 93: 'Muchomon',
    96: 'Tsukaimon', 233: 'RedOtamamon', 251: 'Solarmon', 256: 'VioletElecmon',
}


# Vemmon has Baby II routes but no quiz slot; BlackAgumon is outside the evolution chart.
EVOLUTION_ONLY = {331: 'Vemmon', 482: 'BlackAgumon'}

def load():
    return json.loads((ROOT / 'content/tables/new-game.json').read_text())['newGame']


def check_reveal_text():
    """The quiz and optional-name question must leave the first sighting a surprise."""
    starters = set(load()['starters'])
    names = {s['name'].casefold() for p in (ROOT / 'content/species').glob('*.json')
             if (s := json.loads(p.read_text()))['id'] in starters}
    for lang in CODES:
        bank = json.loads((ROOT / 'text' / (lang + '.json')).read_text())
        for key in ('name.quiz.result', 'name.ask_partner', 'name.ask_partner_choice', 'name.confirm_partner',
                    'name.quiz.choose.ask', 'name.quiz.choose.answers'):
            rows = bank[key]
            text = ' '.join(rows)
            # Only speaker colours and the player's own name may be interpolated.
            if any(token != 'player' and not re.fullmatch(r'color \d+', token)
                   for token in re.findall(r'\{([^}]+)\}', text)):
                raise ValueError(f'{lang}: {key} reveals a name or species')
            if any(name in text.casefold() for name in names):
                raise ValueError(f'{lang}: {key} names a starter')


def validate(data):
    starters = data['starters']
    species = [json.loads(p.read_text()) for p in (ROOT / 'content/species').glob('*.json')]
    pool = {s['id'] for s in species if s.get('level') == 'rookie' and 'partner' in s}
    vanilla = {s['id'] for s in species if s.get('vanilla')} & set(starters)
    if len(starters) != COUNT or len(set(starters)) != COUNT or set(starters) != pool - set(RECOLOURS) - set(EVOLUTION_ONLY):
        raise ValueError(f'starters must contain each of the {COUNT} selected partner rookies exactly once')
    if any(type(s) is not int or not 0 <= s <= 65535 for s in starters):
        raise ValueError('starter ids must be uint16')
    quiz = data['quiz']
    if set(quiz) != {'weights', 'cells', 'vanillaCells'}:
        raise ValueError('quiz requires weights, cells and vanillaCells only')
    weights, cells, vanilla_cells = quiz['weights'], quiz['cells'], quiz['vanillaCells']
    if len(weights) != 7 or any(len(q) != 3 for q in weights):
        raise ValueError('quiz must have seven questions with three answers each')
    for q in weights:
        for answer in q:
            if not isinstance(answer, dict) or not 1 <= len(answer) <= 3:
                raise ValueError('each answer needs one to three weighted axes')
            if any(axis not in AXES[1:] or type(w) is not int or not 1 <= w <= 15
                   for axis, w in answer.items()):
                raise ValueError('unknown axis or weight outside 1..15')
    if len(cells) != GRID or any(type(i) is not int or not 0 <= i < COUNT for i in cells):
        raise ValueError(f'cells must be {GRID} valid starter indices')
    if {starters[i] for i in cells} != set(starters):
        raise ValueError('each expanded pool species must have exactly one cell')
    if len(vanilla_cells) != GRID or any(type(i) is not int or not 0 <= i < COUNT for i in vanilla_cells):
        raise ValueError(f'vanillaCells must be {GRID} valid starter indices')
    if {starters[i] for i in vanilla_cells} != vanilla:
        raise ValueError('vanillaCells must hold every vanilla starter and nothing else')
    for table in (cells, vanilla_cells):
        if starters[table[0]] != 3 or starters[table[4]] != 17:
            raise ValueError('Agumon and Gabumon must keep their fixed cells')


def pack(data):
    validate(data)
    out = bytearray(struct.pack(f'<{SLOTS}H', *data['starters'], *[0xFFFF] * (SLOTS - COUNT)))
    for question in data['quiz']['weights']:
        for answer in question:
            row = [(AXES.index(axis) << 4) | answer[axis] for axis in AXES if axis in answer]
            out.extend(row + [0] * (3 - len(row)))
    for grid in ('cells', 'vanillaCells'):
        out.extend(data['quiz'][grid] + [0] * (45 - GRID))
    out.extend(b'\0' * (SIZE - len(out)))
    assert len(out) == SIZE
    return bytes(out)


def unpack(raw):
    starters = [s for s in struct.unpack_from(f'<{SLOTS}H', raw) if s != 0xFFFF]
    weights = []
    for q in range(7):
        question = []
        for a in range(3):
            question.append({AXES[b >> 4]: b & 15 for b in raw[WEIGHTS + q*9 + a*3:WEIGHTS + 3 + q*9 + a*3] if b})
        weights.append(question)
    return dict(starters=starters, quiz=dict(weights=weights, cells=list(raw[CELLS:CELLS + GRID]),
                                                 vanillaCells=list(raw[VANILLA_CELLS:VANILLA_CELLS + GRID])))


def result(data, answers, new_digimon=True):
    """Match modQuizResult: scores and last supporting question per axis, lower axis on a same-answer tie."""
    if len(answers) != 7 or any(type(a) is not int or not 0 <= a < 3 for a in answers):
        raise ValueError('expected seven answer indices in 0..2')
    scores, last = [0] * 11, [0] * 11
    for q, a in enumerate(answers):
        for axis, weight in data['quiz']['weights'][q][a].items():
            i = AXES.index(axis)
            scores[i] += weight
            last[i] = q + 1
    cell = 0
    for lo, hi in GROUPS:
        best = max(range(lo, hi), key=lambda i: (scores[i], last[i], -i))
        cell = cell * (hi - lo) + best - lo
    return data['quiz']['cells' if new_digimon else 'vanillaCells'][cell]


def choices(data, new_digimon=True):
    """Match starterPageList: the starter-list indices Jijimon's carousel offers to a player with a partner in mind,
    every result the grid in use can give (each once, in starter-list order) and nothing else."""
    cells = set(data['quiz']['cells' if new_digimon else 'vanillaCells'])
    return [i for i in range(len(data['starters'])) if i in cells]


def opening_technique(para, powers, learn=None):
    """Match modInitializeStarterTechniques (patch 0332) for a starter without an authored row: what evolving into it
    teaches (EVL_applyEvolution), the weakest technique of its main element in the learn.moveBase/window slots (the
    first one found, a power 0 one only when it comes first). None: the first list entry, when it is learnable.
    Returns (technique, slot)."""
    if learn is None:
        learn = json.loads((ROOT / 'content/tables/evolution-rules.json').read_text())['evolutionFormula']['learn']
    special = para['special'][0]
    # the new rows (specialties 7..11) teach from their own eight techniques, 122 onwards
    base = learn['moveBase'][special] if special <= 6 else 122 + (special - 7) * 8 if special <= 11 else -1
    window = learn['window'] if special <= 6 else 7
    best = slot = None
    for i, move in enumerate(para['moves'][:16]):
        if base >= 0 and base <= move <= base + window and (
                best is None or (powers[best] > powers[move] and powers[move] != 0)):
            best, slot = move, i
    if best is None:
        return (para['moves'][0], 0) if para['moves'][0] < 0x3a else None
    return best, slot


def check(data):
    validate(data)
    restored = unpack(pack(data))
    if restored != {k: data[k] for k in ('starters', 'quiz')}:
        raise ValueError('packed quiz does not round trip')
    counts = collections.Counter(data['starters'][result(data, path)]
                                 for path in itertools.product(range(3), repeat=7))
    for species in data['starters']:
        if not 0.005 <= counts[species] / 2187 <= 0.06:
            raise ValueError(f'species {species}: {counts[species]}/2187 outside 0.5%..6%')
    vanilla = collections.Counter(data['starters'][result(data, path, False)]
                                  for path in itertools.product(range(3), repeat=7))
    if not all(0.09 <= n / 2187 <= 0.13 for n in vanilla.values()):
        raise ValueError(f'NEW DIGIMON off outside 9%..13%: {vanilla}')
    for name, seen, total in (('new digimon on', counts, COUNT), ('new digimon off', vanilla, 9)):
        print(f'{name}: 2187 paths; {len(seen)}/{total} starters reached; '
              f'min {min(seen.values())}/2187 ({100*min(seen.values())/2187:.4f}%); '
              f'max {max(seen.values())}/2187 ({100*max(seen.values())/2187:.4f}%)')
    for name, option, seen in (('new digimon on', True, counts), ('new digimon off', False, vanilla)):
        offered = {data['starters'][i] for i in choices(data, option)}
        if offered != set(seen) or offered & set(RECOLOURS) | offered & set(EVOLUTION_ONLY):
            raise ValueError(f'{name}: the partner carousel must offer exactly the quiz results')
        print(f'{name}: the partner carousel offers {len(offered)} species')
    return counts


if __name__ == '__main__':
    check(load())
    check_reveal_text()
