"""Owned City roster, checked against recruit writes in every compiled story."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import re

ROOT = Path(__file__).resolve().parents[1]
ROSTER = ROOT / 'content/tables/city-residents.json'
# Geko Swamp sets Otamamon's defeat flag for Misty Trees; it never moves to File City.
STORY_SPECIES = {109}
LEVELS = {'rookie': 3, 'champion': 4, 'ultimate': 5, 'mega': 6}


def residents(content=None):
    species = {s['id']: s for p in (ROOT / 'content/species').glob('*.json')
               for s in [json.loads(p.read_text())]}
    if content is not None:
        species.update(content)
    rows = json.loads(ROSTER.read_text())
    ids = [r['id'] for r in rows]
    if len(set(ids)) != len(ids) or any(not 0 <= i < 1024 or i not in species for i in ids):
        raise ValueError('City roster: unique, defined species ids below 1024 required')
    if any(species[i]['level'] not in LEVELS for i in ids):
        raise ValueError('City roster: residents must be Rookie or higher')
    points = lambda i: 1 if i in (11, 39, 53) else LEVELS[species[i]['level']] - 2
    if sum(map(points, ids)) > 255:
        raise ValueError('City roster: prosperity exceeds its saved byte')
    return sorted(rows, key=lambda r: (LEVELS[species[r['id']]['level']], r['id']))


def city_cell(row, content=None):
    """A City roster cell on the disc: id, level << 12 and 0x8000 when hidden. The tab draws every cell in its
    level's colour each frame: 20 records past the 16-slot species cache would read the disc all the time."""
    s = (content or {}).get(row['id'])
    if s is None:           # (content's own species first: then the owned files need not be read, once per cell)
        s = _owned_species()[row['id']]
    return row['id'] | LEVELS[s['level']] << 12 | (0x8000 if row['hidden'] else 0)


def _owned_species():
    return {s['id']: s for p in (ROOT / 'content/species').glob('*.json') for s in [json.loads(p.read_text())]}


def compiled_recruits(path):
    # Decode instructions, never search raw bytes: dialogue and dead padding can
    # contain the same bytes. Ordinary flags 312+ have unrelated meanings;
    # high species use the reserved recruit-bit operands of patch 0304.
    from tools.dws import bytecode, basebuild
    data = Path(path).read_bytes()
    # DG entry zero is unused disc residue; getScript(0) reads MAPHEAD instead.
    offsets = bytecode.container_entries(data)[1:] if bytecode.is_container(data) else [0, len(data)]
    ids = set()
    for lo, hi in zip(offsets, offsets[1:]):
        if lo == hi:
            continue
        script = data[lo:hi]
        key = hashlib.sha1(script).digest()
        have = _SCRIPT_RECRUITS.get(key)
        if have is None:
            have = set()
            lines, _ = basebuild.flow_text(script, str(path))
            for line in lines:
                match = re.match(r'\s*SET_TRIGGER (\d+)\b', line)
                if match:
                    flag = int(match[1])
                    if 200 <= flag < 312:
                        have.add(flag - 200)
                    elif 0x8070 <= flag < 0x8400:
                        have.add(flag - 0x8000)
            have = _SCRIPT_RECRUITS[key] = frozenset(have)
        ids |= have
    return ids


# the recruits of a script by the SHA-1 of its bytes: the story step checks 44 passes whose DG.SCN files share most of their scripts
_SCRIPT_RECRUITS = {}


def membership_bits():
    """The executable's 112 roster bits, generated only from the owned JSON."""
    data = bytearray(14)
    for row in residents():
        if row['id'] < 112:
            data[row['id'] // 8] |= 1 << (row['id'] % 8)
    return bytes(data)


CHALLENGES = ROOT / 'content/tables/resident-challenges.json'
CHALLENGE_HEAD = 5             # mod_rules.h MOD_CHALLENGE_ROWS: then one row each, species | level << 12
CHALLENGE_MAX = 72             # mod_rules.h MOD_CHALLENGE_MAX
CHALLENGE_BAG_LAST = 14        # the bag's saved wide registers end before w15 (Sukamon's backup)
CHALLENGE_STATS = {'max-sheet-or-partner': 0}
CHALLENGE_STAGES = {'same-or-lower': 0, 'any': 1}
CHALLENGE_POOLS = ('original', 'new')  # by species: CHALLENGE_NEW_FIRST and above is the new pool
CHALLENGE_NEW_FIRST = 112      # Horizon's own species: the original game's are 0-111
CHALLENGE_SPECIES = 0xfff      # mod_rules.h MOD_CHALLENGE_SPECIES: a row's species, its level above (MOD_CHALLENGE_LEVEL)
CHALLENGE_LEVEL_SHIFT = 12


def challenge_rows(doc=None):
    """The rows of content/tables/resident-challenges.json, checked."""
    doc = doc or json.loads(CHALLENGES.read_text())
    rows = doc['residents']
    if len(rows) > CHALLENGE_MAX:
        raise ValueError(f'resident-challenges.json: {len(rows)} residents, at most {CHALLENGE_MAX}')
    roster = {r['id'] for r in residents()}
    for r in rows:
        if r['species'] not in roster:
            raise ValueError(f"resident-challenges.json: {r['name']} ({r['species']}) is not a city resident")
        pool = 'new' if r['species'] >= CHALLENGE_NEW_FIRST else 'original'
        if r.get('pool') != pool:
            raise ValueError(f"resident-challenges.json: {r['name']} ({r['species']}): pool must be {pool!r}")
    return rows


def challenge_sheet(row, species):
    """A row's floor stats: its species' `wild` sheet, or the row's own `base` for a species with none (the game's own
    residents: most have no wild sheet). Exactly one of the two."""
    w, base = species[row['species']].get('wild'), row.get('base')
    if (w is None) == (base is None):
        raise ValueError(f"resident-challenges.json: {row['name']}: give `base` only when its species has no `wild` stats")
    w = w or base
    if any(type(w.get(k)) is not int or not 1 <= w[k] <= 9999 for k in ('hp', 'mp', 'off', 'def', 'speed', 'brain')):
        raise ValueError(f"resident-challenges.json: {row['name']}: hp, mp, off, def, speed and brain 1..9999")
    return w


def challenge_rule(doc):
    rule = doc['rule']
    if rule['stats'] not in CHALLENGE_STATS:
        raise ValueError(f"{CHALLENGES.name}: stats must be one of {sorted(CHALLENGE_STATS)}")
    if not 0 <= rule['sheetPercent'] <= 1000 or not 0 <= rule['partnerPercent'] <= 1000:
        raise ValueError(f'{CHALLENGES.name}: sheetPercent and partnerPercent must be 0..1000 (the species sheet is the minimum)')
    return rule


def challenge_table(doc=None):
    """MOD_CHALLENGE (mod_rules.h, the executable): the save numbers of both pools (the bag, then each pool's challenger
    var and tried flag), then each row: its species in the low 12 bits (its pool is the species: CHALLENGE_NEW_FIRST and
    above is the new one) and its level (LEVELS, include/dw/level.h; 0 with the stage rule "any") above them, so the
    daily pick reads no species sheet. The floor stats are not here: they are the site NPC's own
    (challenge_site_stats), which the battle raises to the partner's when those are higher."""
    doc = doc or json.loads(CHALLENGES.read_text())
    rule, save = challenge_rule(doc), doc['save']
    v = [-1] * (CHALLENGE_HEAD + CHALLENGE_MAX)
    v[0] = save['bagWreg']
    if not 0 <= v[0] or v[0] + (-(-CHALLENGE_MAX // 16)) - 1 > CHALLENGE_BAG_LAST:
        raise ValueError(f'{CHALLENGES.name}: the bag takes {-(-CHALLENGE_MAX // 16)} saved wide registers from bagWreg, '
                         f'within w0-w{CHALLENGE_BAG_LAST}')
    v[1], v[2], v[3], v[4] = save['challengerVar'], save['triedFlag'], save['newChallengerVar'], save['newTriedFlag']
    if v[1] == v[3] or v[2] == v[4]:
        raise ValueError(f'{CHALLENGES.name}: the two pools need their own challenger var and tried flag')
    any_level = CHALLENGE_STAGES[rule['stages']]
    levels = {d['id']: d['level'] for p in (ROOT / 'content/species').glob('*.json') for d in [json.loads(p.read_text())]}
    for i, r in enumerate(challenge_rows(doc)):
        if not 0 < r['species'] <= CHALLENGE_SPECIES:
            raise ValueError(f"{CHALLENGES.name}: {r['name']}: a row's species must be 1..{CHALLENGE_SPECIES}")
        level = 0 if any_level else LEVELS[levels[r['species']]]
        v[CHALLENGE_HEAD + i] = level << CHALLENGE_LEVEL_SHIFT | r['species']
    return struct.pack(f'<{len(v)}h', *v)


def challenge_fight_table(doc=None):
    """BTL_CHALLENGE_FIGHT (mod_rules.h, the battle overlay): the partner's bonus, no items, no late-game step and the
    scratch pstat that arms the fight."""
    doc = doc or json.loads(CHALLENGES.read_text())
    rule = challenge_rule(doc)
    return struct.pack('<4h', rule['partnerPercent'], 1 if rule['noItems'] else 0, 1 if rule['noLateStep'] else 0,
                       doc['save']['armedPstat'])


# The residents whose challenge is fought by the very NPC of their recruit fight, with that fight's own stats: those
# stats are the challenge's floor too (writing the sheet there would change the recruit fight).
CHALLENGE_RECRUIT_STATS = ('Armadillomon', 'Candlemon', 'Datamon', 'Digmon', 'Knightmon', 'Kotemon', 'Mammothmon',
                           'Mushroomon', 'Phantomon', 'Pumpkinmon', 'Starmon', 'Triceramon')
NPC_STATS = (('hp', 'hp'), ('mp', 'mp'), ('offense', 'off'), ('defense', 'def'), ('speed', 'speed'), ('brain', 'brain'))


def challenge_site_stats(row, doc=None):
    """The stats a row's site NPC must declare (the challenge's floor): its sheet x (100 + sheetPercent) / 100, at most
    9999; None for the CHALLENGE_RECRUIT_STATS rows, whose NPC keeps its recruit fight's stats."""
    if row['name'] in CHALLENGE_RECRUIT_STATS:
        return None
    doc = doc or json.loads(CHALLENGES.read_text())
    species = {s['id']: s for p in (ROOT / 'content/species').glob('*.json') for s in [json.loads(p.read_text())]}
    w, pc = challenge_sheet(row, species), doc['rule']['sheetPercent']
    return {k: min(9999, w[j] * (100 + pc) // 100) for k, j in NPC_STATS}


def extra_header():
    """Exact-sized compiled list; no extra resident storage for the current roster."""
    ids = sorted(r['id'] for r in residents() if r['id'] >= 112)
    return ('/* Generated from content/tables/city-residents.json. */\n'
            f'#define CITY_RESIDENTS_EXTRA_COUNT {len(ids)}\n'
            'static const uint16_t CITY_RESIDENTS_EXTRA[] = {' +
            ', '.join(map(str, ids or [0])) + '};\n')


def write_extra_header(tree):
    path = Path(tree) / 'src/main/city_residents_extra.h'
    # Old patch series need no generated input.
    if path.exists():
        data = extra_header()
        if path.read_text() != data:
            path.write_text(data)


def verify(paths, original=False):
    """One pass (DG + MAPHEAD): original high flags are unrelated legacy writes."""
    expected = {r['id'] for r in residents() if not original or r['id'] < 59}
    species = {s['id']: s for p in (ROOT / 'content/species').glob('*.json')
               for s in [json.loads(p.read_text())]}
    actual = set()
    for path in paths:
        actual.update(i for i in compiled_recruits(path)
                      if i not in STORY_SPECIES and (not original or i < 59) and (i not in species or species[i]['level'] in LEVELS))
    if expected != actual:
        raise ValueError(f'City roster disagrees with {"original" if original else "extended"} compiled story: '
                         f'unreachable {sorted(expected - actual)}, unlisted {sorted(actual - expected)}')
    return len(expected)


def verify_archive(data):
    """Check the optional City block without changing the v2 species record ABI."""
    sector = struct.unpack_from('<I', data, 0x38)[0]
    if not sector:
        raise ValueError('City block missing')
    start = sector * 2048
    rows = residents()
    count = struct.unpack_from('<H', data, start)[0]
    ids = struct.unpack_from(f'<{count}H', data, start + 2)
    owned = _owned_species()
    expected = tuple(city_cell(r, owned) for r in rows)
    if ids != expected:
        raise ValueError('City block roster differs from owned data')
    for k, row in enumerate(rows):
        if row['id'] <= 61:
            continue
        offset = start + (1 + k // 7) * 2048 + k % 7 * 288
        icon = data[offset:offset + 288]
        if len(icon) != 288 or not any(icon[32:]) or not any(icon[2:32]):
            raise ValueError(f'City icon missing for species {row["id"]}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--c-extra-header', type=Path, help='update a patched compiler tree before building')
    parser.add_argument('stories', nargs='*', type=Path, help='compiled DG.SCN or MAPHEAD.SCN')
    parser.add_argument('--original', action='store_true', help='check the original story (ids below 59)')
    args = parser.parse_args()
    if args.c_extra_header:
        write_extra_header(args.c_extra_header)
        return
    if not args.stories:
        parser.error('provide compiled stories or --c-extra-header')
    groups = {}
    for path in args.stories:
        groups.setdefault(path.parent, []).append(path)
    for folder, paths in groups.items():
        if len(paths) < 2:  # a pass is DG + MAPHEAD: a lone file is a build's intermediate, not a story
            continue
        original = args.original or 'base' in folder.parts
        print(f'City roster: {verify(paths, original)} residents match {folder} ({"original" if original else "extended"})')


if __name__ == '__main__':
    main()
