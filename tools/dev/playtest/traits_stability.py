#!/usr/bin/env python3
"""Stability of the battle traits: a whole real field battle (Greymon vs two wild Goblimon, screen 314) with every
trait bit set (MOD_TRAITS = 0xFFFFE, poked before the battle and again on every poll), played with CONFIRM presses until
the game is back in free field control. Reports hang/crash (the 2 MB emulator keeps running, GAME_STATE/TAMER_STATE/
IS_SCRIPT_PAUSED return to the field values), battle length and MOD_TRAITS after the battle.

  traits_stability.py --disc build/traits.cue --exe build/traits/exe/SLUS_010.32 --out build/traits-test --port 43104
  (--attach: use the emulator already running on the port, in field control)
"""
import argparse
import json
import time

from tools.dev.playtest.traits_common import *
from tools.dev.playtest.traits_battle import start_battle


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--disc', default='build/traits.cue')
    ap.add_argument('--exe', default='build/traits/exe/SLUS_010.32')
    ap.add_argument('--out', default='build/traits-test')
    ap.add_argument('--port', type=int, default=43104)
    ap.add_argument('--attach', action='store_true')
    ap.add_argument('--mask', type=lambda s: int(s, 0), default=ALL)
    ap.add_argument('--hp', type=int, default=3000, help='partner current HP (of 9999): low, so Guts is live')
    ap.add_argument('--timeout', type=int, default=300)
    a = ap.parse_args()
    start_display()
    e = attach(a.disc, a.exe, a.port, a.out) if a.attach else boot(a.disc, a.exe, a.port, a.out, species=5)
    ps = lambda: dict(gs=e.peek('GAME_STATE', 'B'), tamer=e.peek('TAMER_STATE', 'B'), paused=e.peek('IS_SCRIPT_PAUSED', 'i'),
                      screen=e.peek('CURRENT_SCREEN', 'h'), traits=e.peek('MOD_TRAITS', 'I'))
    print('before', ps(), flush=True)
    traits(e, a.mask)
    e.gs('set', 'gametime_running=0', 'hour=10', 'minute=0', 'partner.para.condition=0', 'partner.para.age=1',
         'partner.para.evoTimer=0', 'partner.para.remainingLifetime=1000', 'partner.stats.hp=9999', 'partner.stats.mp=9999',
         f'partner.stats.currentHP={a.hp}', 'partner.stats.currentMP=9999', 'partner.stats.off=400', 'partner.stats.def=150',
         'partner.stats.speed=500', 'partner.stats.brain=500')
    e.warp(314)
    traits(e, a.mask)
    e.run('pause')
    e.gs('approach', '0', '150')
    e.run('resume')
    started, t0, log, seen = False, time.monotonic(), [], set()
    while time.monotonic() - t0 < a.timeout:
        s = ps()
        if s['gs']:
            started = True
            if e.peek('MOD_TRAITS', 'I') != a.mask:
                traits(e, a.mask)
        seen.add((s['gs'], s['tamer']))
        if started and s['gs'] == 0 and s['tamer'] == 0 and s['paused'] == 1:
            time.sleep(1)
            s2 = ps()
            if s2['gs'] == 0 and s2['tamer'] == 0 and s2['paused'] == 1:
                log.append(s2)
                break
        e.press('CONFIRM', 8)
        e.wait(.25)
    else:
        print('TIMEOUT / hang?', ps())
        e.run('shot', f'{a.out}/stability-fail.png')
        raise SystemExit(1)
    end = ps()
    para_hp = e.peek('PARTNER_ENTITY+0x4c', 'h')
    flow = json.loads(e.api('/api/v1/execution-flow'))
    print(json.dumps(dict(started=started, seconds=round(time.monotonic() - t0, 1), end=end, partner_hp_after=para_hp,
                          states_seen=sorted(seen), emulator_running=flow['running'])), flush=True)
    # walk a few frames to prove the field is alive
    p0 = e.peek('TAMER_POSITION_DATA+0x78', '3i')
    e.press('RIGHT', 30)
    e.wait(.5)
    print('walk', p0, '->', e.peek('TAMER_POSITION_DATA+0x78', '3i'))
    if not a.attach:
        e.stop()


if __name__ == '__main__':
    main()
