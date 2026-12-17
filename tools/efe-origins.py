#!/usr/bin/env python3
"""Which Digimon types each technique's effect knows, and where it starts from.

Every technique chunk of ETCHI/EFEDAT.EFE (chunk i = technique i, 0x5000 bytes) holds
one or more tables of {i16 type, i16 bone, i16 x, y, z} rows ended by a negative type:
checkTechCompatibility (btl/std/vs *_effect.c) looks the attacker's original type up
there and drops the effect when it is missing (see getModTechBoneOffset /
getModDonorTechBoneOffset in efe.c for the mod-side fallbacks). The tables sit inside
the effect scripts and are found here by shape, so a table of one row can be a false
positive; real ones are usually long.

A species carried by its DIGI.DAT record (a new species, a record original) never loses an effect: without a row,
efe.c gives it the entity point of the row of the species closest to it in radius when most of the table's rows are
entity points (bone 0: punches, stings, clouds, areas), else its record's effectDefault (tools/species.py
effect_default: its own launch point, or "effect_origin_fallback").

Usage (from the repository root):
  python3 tools/efe-origins.py [TYPE ...]      rows of these types (all tables without)
  python3 tools/efe-origins.py 94 113 --min 2  only tables with at least 2 rows
  python3 tools/efe-origins.py --species 433 76  where each technique of these species starts, and why (row, donor,
                                                 entity, default; "DROPPED" = the clip plays and nothing hits)
"""
import argparse
import os
import re
import struct

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))


def names():
    out = {}                                   # the techniques' names (docs/data/techs.csv: id,name)
    for line in open(os.path.join(ROOT, 'docs/data/techs.csv')):
        m = re.match(r'(\d+),(.*)$', line.strip())
        if m:
            out.setdefault(int(m.group(1)), m.group(2).strip())
    return out


_V = rb'(?:[\x00-\xff][\x00-\x0a]|[\x00-\xb7]\x0b|[\x49-\xff]\xf4|[\x00-\xff][\xf5-\xff])'      # an i16 in -2999..2999
_ROW = re.compile(rb'(?=[\x01-\xb3]\x00[\x00-\x21]\x00' + _V * 3 + rb')', re.DOTALL)   # a row: type 1..179, bone 0..33


def tables(chunk):
    """(offset, rows) of every table of the chunk. Every 2-byte offset is tried (a table found by shape at a misaligned
    offset used to make the scan jump past the real table's first row: Giga Freeze lost 110 and 34, Blue Blaster 17,
    Pepper Breath 84); of the tables that end at one terminator the longest is kept (the others are its tails).
    (The offsets that hold a row are found at once; a table is a run of them, every 10 bytes, that ends at a negative
    type, and the longest of those ending at one terminator starts where the run does.)"""
    n = len(chunk)
    rows = {m.start() for m in _ROW.finditer(chunk, 0x34) if not m.start() & 1}
    found = []
    for o in sorted(rows):
        if o >= n - 12:
            break
        if o - 10 in rows and o - 10 >= 0x34:
            continue                     # a tail of the table that starts 10 bytes before
        p = o
        while p in rows:
            p += 10
        if p + 2 <= n and chunk[p + 1] >= 0x80:
            found.append((o, [struct.unpack_from('<hhhhh', chunk, q) for q in range(o, p, 10)]))
    yield from found


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('types', nargs='*', type=int)
    ap.add_argument('--min', type=int, default=1)
    ap.add_argument('--species', type=int, nargs='+')
    a = ap.parse_args()
    if a.species:
        return species_report(a.species)
    data = open(os.path.join(ROOT, 'extracted/ETCHI/EFEDAT.EFE'), 'rb').read()
    nm = names()
    want = set(a.types)
    for c in range(len(data) // 0x5000):
        chunk = data[c * 0x5000:(c + 1) * 0x5000]
        for off, rows in tables(chunk):
            if len(rows) < a.min or (want and not want & {r[0] for r in rows}):
                continue
            shown = [r for r in rows if not want or r[0] in want]
            print(f'{c:3d} {nm.get(c, "?"):24s} @{off:#06x} {len(rows):2d} rows: ' +
                  ' '.join(f'{t}:{b}({x},{y},{z})' for t, b, x, y, z in shown))


def species_report(ids):
    import sys
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    import species as S
    sp = S.load_content(); O = S.originals(); techs = S.names('techs')
    for t in ids:
        s = sp[t]; et = s.get('effects_like', t); et = t if et is None or et < 0 else et
        rad = int(s['model'].get('radius', 150)); d, why = S.effect_default(s) if S.has_effect_record(s) else (None, '')
        print(f'{t} {s["name"]}: effects type {et}, radius {rad}' + (f', default {d} ({why})' if d else ', no record'))
        for m in [m for m in S.table_rows(s)['para']['moves'] if m != 0xFF]:
            how = S.technique_origin(s, m)
            if how == 'row':
                rs = S.efe_rows().get(m, {}).get(et)
                where = f'row {list(rs[0][1:])}' if rs else 'its own technique (table not found by shape)'
                eo = [e for e in s.get('effect_origins', []) if rs and e[0] == rs[0][1] and (e[1] == 'any' or tuple(e[1:4]) == rs[0][2:])]
                if eo: where += f' -> {eo[0][4:]} (effect_origins)'
            elif how == 'entity':
                main_ = max(S.efe_tables()[m], key=len)
                best = min((r for r in main_ if r[1] == 0), key=lambda r: abs(O.rec[r[0]]['para']['radius'] - rad))
                where = f'entity point {list(best[1:])} of type {best[0]} (radius {O.rec[best[0]]["para"]["radius"]})'
            elif how == 'default':
                where = f'its default {d}'
            elif how == 'donor':
                where = 'a C donor (efe.c MOD_DONOR_ENTRIES, content/tables/effect-donors.json)'
            else:
                where = 'DROPPED: the clip plays, nothing hits'
            print(f'   {m:3d} {techs.get(m, m):22s} {how or "-":8s} {where}')


if __name__ == '__main__':
    main()
