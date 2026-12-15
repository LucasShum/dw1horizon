#!/usr/bin/env python3
"""Traits add up for life (docs/mods/traits.md): a partner raised Agumon -> Greymon -> MetalGreymon -> WarGreymon through
the game's own evolution scene keeps Agumon's raising trait (Hardy) at Ultimate and Mega, Hardy still stops spoiled food
from making the Mega sick, the Traits tab lists the four traits, and going back a form (the save machine's Devolve routine of
a New Game Plus run, called without its menu) drops only the Mega's trait.

  python3 -m tools.dev.playtest.traits_cumulative --disc DISC.cue --exe EXE --out build/traits-test/cumulative
"""
import argparse
import struct
import time
from pathlib import Path

from tools.dev.playtest.traits_common import *
from tools.dev.playtest.traits_real import ENTRY, boot_field, evolve, free, line, snap, tab_shot
from tools.dev.playtest.traits_raising import SLOTS, chance_by_sweep, mask_poke, P

AGUMON, GREYMON, METALGREYMON, WARGREYMON = 3, 5, 224, 373


def rewind(e, timeout=240):
    """The save machine's Devolve without its menu: modPartnerLineQuery(1), the routine its script calls after "I am
    sure" (needs a New Game Plus run, pstat 20 > 0), then the game's own evolution scene into the form before. True once
    the partner is that form and free on the field."""
    target = line(e)[0][1]
    e.gs('trigger', '642', '1')
    e.gs('pstat', '20', '1')
    call(e, 'modPartnerLineQuery', 1)
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        e.wait(2)
        if e.peek('PARTNER_ENTITY', 'h') == target and free(e):
            return True
        e.press('CONFIRM', 6)
    return False

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--disc', required=True)
    ap.add_argument('--exe', required=True)
    ap.add_argument('--out', default='build/traits-test/cumulative')
    ap.add_argument('--port', type=int, default=44611)
    ap.add_argument('--no-devolve', action='store_true')
    a = ap.parse_args()
    start_display()
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    e = boot_field(a.disc, a.exe, a.port, out, species=AGUMON)
    ok = True

    def expect(label, cond):
        nonlocal ok
        ok &= bool(cond)
        print(f'{"OK " if cond else "BAD"} {label}', flush=True)

    e.gs('set', 'gametime_running=0', 'partner.para.condition=0')
    e.poke('MOD_PARTNER_LINE', bytes([1, 0, 0, 0]) + struct.pack('<h', AGUMON) + bytes(ENTRY - 2))
    call(e, 'modTraitsRefresh')
    t, ln, m, w = snap(e, 'start')
    expect('Rookie Agumon: Hardy', m == w and m & bit('hardy'))
    for target in (GREYMON, METALGREYMON, WARGREYMON):
        expect(f'evolution scene into {target} finished', evolve(e, target))
        t, ln, m, w = snap(e, f'after the evolution into {target}')
        expect(f'{target}: mask as the species files give it, Hardy still in force', m == w and m & bit('hardy'))
    expect('line [WarGreymon, MetalGreymon, Greymon, Agumon]', ln[:4] == [WARGREYMON, METALGREYMON, GREYMON, AGUMON])
    own = e.peek('MOD_TRAITS', 'I')
    expect('Mega mask holds Hardy, Guts, Marksman, Thick Hide',
           own == bit('hardy') | bit('guts') | bit('marksman') | bit('thick_hide'))

    tab_shot(e, out, 'mega')
    print(f'   Traits tab at Mega: {out / "mega-traits.png"}')

    # the hook at Mega: spoiled food (handleItemSickness(40)) with the game's own mask, then with Hardy taken out
    die = call(e, 'careDie', SLOTS['MOD_CARE_FOOD_SICK_DIE'])
    real = chance_by_sweep(e, 'handleItemSickness', [40], [P(e, 'condition', 0)], lambda c: c & 0x40, die)
    without = chance_by_sweep(e, 'handleItemSickness', [40], [mask_poke(e, own & ~bit('hardy')), P(e, 'condition', 0)],
                              lambda c: c & 0x40, die)
    call(e, 'tamerSetState', 0)  # handleItemSickness opens the sick message
    e.poke('MOD_TRAITS', struct.pack('<I', own))
    e.gs('set', 'partner.para.condition=0')
    e.run('resume')
    for _ in range(3):   # close the sick message the call opened
        e.press('CONFIRM', 6)
        e.wait(1)
    print(f'   spoiled food on the Mega, rolls out of {die} that make it sick: game mask {real}, without Hardy {without}')
    expect('Hardy works at Mega (no sickness with the game mask, some without Hardy)', real == 0 and without > 0)
    e.wait(1)

    if not a.no_devolve:
        moved = rewind(e)
        t, ln, m, w = snap(e, 'after Devolve')
        expect('Devolve: back to MetalGreymon', moved and t == METALGREYMON)
        expect('Devolve: Thick Hide gone, Hardy, Guts, Marksman kept',
               m == bit('hardy') | bit('guts') | bit('marksman') and m == w)
        tab_shot(e, out, 'devolved')

    print('PASS traits_cumulative' if ok else 'FAIL traits_cumulative')
    e.stop()
    raise SystemExit(0 if ok else 1)


if __name__ == '__main__':
    main()
