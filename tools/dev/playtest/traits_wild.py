#!/usr/bin/env python3
"""A wild battle right after the Traits tab (docs/mods/traits.md): the tab loads the MENU overlay, and with QUICK
BATTLES on (the default) the battle code is preloaded, so a battle that starts on the very next frames must neither
hang nor change the traits. Opens the tab on the corpus field card, closes the menu, warps to the wild Goblimon of
screen 314, plays the battle with CONFIRM presses until the field is free again, and compares MOD_TRAITS before and
after, then walks a few frames and opens the tab a second time.

  python3 -m tools.dev.playtest.traits_wild --disc build/traits.cue --exe build/traits/exe/SLUS_010.32 --out build/traits-test/wild
"""
import argparse
import time
from pathlib import Path

from tools.dev.playtest.traits_real import boot_field, tab_shot, free


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--disc', default='build/traits.cue')
    ap.add_argument('--exe', default='build/traits/exe/SLUS_010.32')
    ap.add_argument('--out', default='build/traits-test/wild')
    ap.add_argument('--port', type=int, default=44501)
    ap.add_argument('--partner', type=int, default=5)
    ap.add_argument('--timeout', type=int, default=300)
    a = ap.parse_args()
    from tools.dev.playtest.traits_common import start_display
    start_display()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    e = boot_field(a.disc, a.exe, a.port, out, species=a.partner)
    before = e.peek('MOD_TRAITS', 'I')
    tab_shot(e, out, 'before')
    e.gs('set', 'gametime_running=0', 'hour=10', 'minute=0', 'partner.para.condition=0', 'partner.para.age=1',
         'partner.para.evoTimer=0', 'partner.para.remainingLifetime=1000', 'partner.stats.hp=9999', 'partner.stats.mp=9999',
         'partner.stats.currentHP=9999', 'partner.stats.currentMP=9999', 'partner.stats.off=400', 'partner.stats.def=150',
         'partner.stats.speed=500', 'partner.stats.brain=500')
    e.warp(314)
    e.run('pause')
    e.gs('approach', '0', '150')
    e.run('resume')
    ps = lambda: (e.peek('GAME_STATE', 'B'), e.peek('TAMER_STATE', 'B'), e.peek('IS_SCRIPT_PAUSED', 'i'))
    started, t0 = False, time.monotonic()
    while time.monotonic() - t0 < a.timeout:
        gs, tamer, paused = ps()
        started = started or bool(gs)
        if started and gs == 0 and tamer == 0 and paused == 1:
            time.sleep(1)
            if ps() == (0, 0, 1):
                break
        e.press('CONFIRM', 8)
        e.wait(.25)
    else:
        e.run('shot', str(out / 'wild-fail.png'))
        raise SystemExit('FAIL: the battle after the tab did not end (hang?)')
    after = e.peek('MOD_TRAITS', 'I')
    p0 = e.peek('TAMER_POSITION_DATA+0x78', '3i')
    e.press('RIGHT', 30)
    e.wait(.5)
    moved = e.peek('TAMER_POSITION_DATA+0x78', '3i') != p0
    tab_shot(e, out, 'after')
    ok = started and before == after and moved
    print(f'{"PASS" if ok else "FAIL"} traits_wild: battle started {started}, {time.monotonic() - t0:.0f} s, MOD_TRAITS {before:#x} -> {after:#x}, '
          f'field alive {moved}, the tab opened again')
    e.stop()
    raise SystemExit(0 if ok else 1)


if __name__ == '__main__':
    main()
