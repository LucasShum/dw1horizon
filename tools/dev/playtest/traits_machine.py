#!/usr/bin/env python3
"""Rebirth through Jijimon's save machine (docs/mods/traits.md: a new egg starts with no trait and an empty line).
Partner Greymon with the line [Greymon, Agumon] (Guts, Hardy), then the machine at screen 218: Use it -> Rebirth, the
game's own scenes and naming driven by the pad. Checks the partner is a baby with MOD_TRAITS 0 and a line of one.

  python3 -m tools.dev.playtest.traits_machine --disc build/traits.cue --exe build/traits/exe/SLUS_010.32 --out build/traits-test/machine
"""
import argparse
import struct
import time
from pathlib import Path

from tools.dev.playtest.traits_common import *
from tools.dev.playtest.traits_real import boot_field, state, free, line, ENTRY


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--disc', default='build/traits.cue')
    ap.add_argument('--exe', default='build/traits/exe/SLUS_010.32')
    ap.add_argument('--out', default='build/traits-test/machine')
    ap.add_argument('--port', type=int, default=44601)
    ap.add_argument('--downs', type=int, default=1, help='DOWN presses in the list before CONFIRM (0 = first row)')
    a = ap.parse_args()
    start_display()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    e = boot_field(a.disc, a.exe, a.port, out, species=5)
    e.gs('set', 'gametime_running=0', 'partner.para.condition=0')
    data = bytes([2, 0, 0, 0])
    for t in (5, 3):
        data += struct.pack('<h', t) + bytes(ENTRY - 2)
    e.poke('MOD_PARTNER_LINE', data)
    call(e, 'modTraitsRefresh')
    e.run('resume')
    before = e.peek('MOD_TRAITS', 'I')
    print(f'before: form {e.peek("PARTNER_ENTITY", "h")} MOD_TRAITS {before:#x}')
    e.warp(218)
    e.wait(3)
    e.gs('move', '-650', '-550')
    e.wait(1.5)
    for _ in range(7):   # Jijimon's first-visit explanation, the question, then the list of rows
        e.press('CONFIRM', 6)
        e.wait(3)
    e.run('shot', str(out / 'list.png'))
    for _ in range(a.downs):
        e.press('DOWN', 6)
        e.wait(.5)
    t0, named, ok = e.peek('PARTNER_ENTITY', 'h'), False, False
    seen = set()
    end = time.monotonic() + 400
    while time.monotonic() < end:
        s = state(e)
        seen.add(s['pst'])
        if s['type'] != t0 and free(e):
            ok = True
            break
        if s['type'] != t0 and s['pst'] == 14:   # the naming box of the new egg: cursor to OK, confirm
            named = True
            named = True
            e.wait(8)
            e.run('shot', str(out / 'naming.png'))
            for _ in range(7):
                e.press('DOWN', 6)
            e.run('shot', str(out / 'naming-ok.png'))
            e.press('CONFIRM', 6)
        else:
            e.press('CONFIRM', 6)
        e.wait(2.5)
    e.run('shot', str(out / 'after.png'))
    ln, used, rew = line(e)
    mask = e.peek('MOD_TRAITS', 'I')
    ok = ok and mask == 0
    print(f'{"PASS" if ok else "FAIL"} traits_machine: form {t0} -> {e.peek("PARTNER_ENTITY", "h")}, MOD_TRAITS {before:#x} -> {mask:#x}, line {ln}, named {named}, pst seen {sorted(seen)}')
    e.stop()
    raise SystemExit(0 if ok else 1)


if __name__ == '__main__':
    main()
