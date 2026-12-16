#!/usr/bin/env python3
"""Angemon's Record Keeper talk in Jijimon's house (205): the "all gathered" line and the new residents' clues.

Each case sets the recruits and story flags the clues read, enters Angemon's real talk section (as the map trigger does),
presses CONFIRM through every box, and keeps a screenshot of each box so the lines can be read. The last box of the talk
is checked to leave the tamer free.

  record_keeper.py DISC --exe EXE --out DIR
Cases: nobody (the game's first three clues), the whole roster but one (the one new clue), the whole roster (the
"gathered" line), prosperity 100 with a resident missing (no such line).
"""
import argparse
import json
import struct
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from tools.dev.saves.releases import Emu
from tools.dev.playtest.airdramon_timeout import native_card
from tools.dev.playtest.birdramon_recruitment import call_section
from tools.dev.playtest.story_convergence import Run
from tools.city_residents import residents
from tools.langpatch import elf_symbols

AGUMON = 3
ANGEMON = 20
ANGEMON_SLOT = 1                     # Angemon's talk is section 6 (script 205): 5 + slot
GAME_FLAGS = (142, 198, 150, 135, 129)       # canyon cave-in, bandits, fortress, leomon stone, Myotismon joined
FLAG_GAME_BEATEN, FLAG_INTRO = 50, 81
MYOTISMON_FREED, OGRE_CLEARED = 128, 175


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('disc'); p.add_argument('--exe', required=True)
    p.add_argument('--port', type=int, default=42391)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--boxes', type=int, default=14)
    p.add_argument('--direct', type=int, nargs=2, help='call this script and section instead of Angemon talk')
    a = p.parse_args(); a.out.mkdir(parents=True, exist_ok=True)
    ids = [r['id'] for r in residents() if not r['hidden']]
    new_ids = [70, 184, 185, 193, 229, 235, 241, 243, 251, 257, 263, 267, 273, 280, 282, 287, 290, 294, 321, 351, 353]  # the 21 new residents
    assert set(new_ids) <= set(ids) and len(set(ids) - set(new_ids)) == 48
    card = native_card(ROOT / 'tools/dev/saves/corpus/20261027-d2796814.mcd', a.out / 'test.mcd',
                       partner_type=AGUMON, tamer_position=(1500, 0, -1450))
    e = Emu(a.disc, a.exe, a.port, str(a.out / 'emu'))
    for name, (addr, _, _) in elf_symbols(e.exe + '.elf').items(): e.table.setdefault(name, addr)
    e.env['EMU_ARGS'] = '-interpreter -debugger'
    e.ram = lambda: e.api('/api/v1/cpu/ram/raw')
    r = Run(e, a.out); result = dict(disc=Path(a.disc).name, cases=[])

    def recruits(have):
        have = set(have) | {ANGEMON}              # he is in the house only while he is in the city
        bits = bytearray(e.raw('SPECIES_RECRUITED_BITS', 128, e.ram()))
        for i in ids:
            if i < 112:
                e.gs('trigger', str(200 + i), str(int(i in have)))
            if i in have: bits[i // 8] |= 1 << (i % 8)
            else: bits[i // 8] &= ~(1 << (i % 8)) & 0xFF
        e.poke('SPECIES_RECRUITED_BITS', bytes(bits))

    def free(ram=None):
        ram = ram or e.ram()
        return e.peek('TAMER_STATE', 'b', ram) == 0 and e.peek('IS_SCRIPT_PAUSED', 'i', ram) == 1

    def case(name, have, spent=False, intro=1):
        recruits(have)
        e.gs('trigger', str(FLAG_INTRO), str(intro))
        for f in GAME_FLAGS + (FLAG_GAME_BEATEN, MYOTISMON_FREED, OGRE_CLEARED):
            e.gs('trigger', str(f), str(int(spent)))
        e.gs('pstat', '21', '2' if spent else '0'); e.gs('pstat', '40', '0'); e.gs('pstat', '41', '0')
        e.poke('TALKED_TO_ENTITY', bytes([5 + ANGEMON_SLOT]))
        if a.direct: call_section(e, a.direct[0], a.direct[1])
        else: call_section(e, e.peek('CURRENT_SCRIPT_ID', 'H'), 5 + ANGEMON_SLOT)
        boxes = 0; start = time.monotonic()
        while boxes < a.boxes and time.monotonic() - start < 60:
            e.wait(1.0); r.shot(f'{name}-{boxes:02d}'); boxes += 1
            if free():
                e.wait(.6)
                if free(): break
            e.press('CONFIRM', 6); e.wait(.4)
        ended = free()
        row = dict(case=name, boxes=boxes, ended=ended)
        result['cases'].append(row); print(json.dumps(row), flush=True)
        return ended

    ok = []
    try:
        e.start(card); assert e.continue_game() == 0
        e.poke('MOD_OPT_STORY', struct.pack('<i', 1))      # the extended story
        e.gs('set', 'hour=10', 'minute=0', 'gametime_running=0')
        e.gs('trigger', str(FLAG_INTRO), '1')
        recruits(set())
        r.go(205)
        if a.direct:
            ok.append(case('direct', set(ids) - {70, 185, 273}, spent=True))
            raise SystemExit(0)
        ok.append(case('intro', set(), intro=0))
        ok.append(case('nobody', set()))
        ok.append(case('only-new-clues', set(ids) - {70, 185, 273}, spent=True))
        ok.append(case('missing-one', set(ids) - {new_ids[-1]}, spent=True))
        ok.append(case('everyone', set(ids), spent=True))
        result['passed'] = all(ok)
    finally:
        (a.out / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
        e.stop()
    sys.exit(0 if result.get('passed') else 1)


if __name__ == '__main__': main()
