#!/usr/bin/env python3
"""Capture the Traits tab of the Digimon page and check the mask the partner's line gives (docs/mods/traits.md).

Supply a matching disc and executable. The partner is the card's, with the species asked for; its line is poked and
modTraitsRefresh called, so the tab shows what a partner raised along that line would.

  traits_tab.py --disc DISC.cue --exe EXE --out DIR [--partner 5 --line 3]
"""
import argparse
import glob
import json
import os
from pathlib import Path
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
import species
from tools.dev.playtest.food_sickness import emulator
from tools.dev.playtest.birdramon_recruitment import field_card
from tools.dev.playtest.training_evolution import call
from tools.dev.playtest.status_portraits import await_status

ENTRY = 20   # sizeof(ModLineEntry)


def expected(partner, line):
    rows = {j['id']: j for j in (json.load(open(f)) for f in glob.glob(str(ROOT / 'content/species/*.json')))}
    mask = 0
    for t in [*line, partner]:
        name = rows[t].get('trait')
        if name:
            mask |= 1 << (species.TRAITS.index(name) + 1)
    if rows[partner]['level'] in ('ultimate', 'mega'):
        mask &= ~0xfe
    return mask


def await_tab(e, tab):
    for _ in range(100):
        ram = e.ram()
        if e.peek('MENU_STATE', 'b', ram) == 1 and e.peek('DIGIMON_MENU_STATE', 'b', ram) == tab:
            return
        e.wait(.2)
    raise AssertionError(f'tab {tab} did not become interactive')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--disc', required=True)
    parser.add_argument('--exe', required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--partner', type=int, default=5)
    parser.add_argument('--line', type=int, nargs='*', default=[3])
    parser.add_argument('--tag', default='')
    parser.add_argument('--port', type=int, default=42991)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    tag = args.tag or str(args.partner)
    xvfb = None
    if not os.environ.get('DISPLAY'):
        xvfb = subprocess.Popen(['Xvfb', ':297', '-screen', '0', '1024x768x24', '-nolisten', 'tcp'],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        os.environ['DISPLAY'] = ':297'
    e = emulator(str(Path(args.disc).resolve()), str(Path(args.exe).resolve()), args.port, out)
    try:
        card = field_card(ROOT / 'tools/dev/saves/corpus/20261027-d2796814.mcd', out / 'fixture.mcd',
                          partner_type=args.partner)
        e.start(str(card))
        assert e.continue_game() == 0
        e.gs('set', 'gametime_running=0', 'partner.para.condition=0', 'partner.para.tiredness=0')
        line = bytes([len(args.line), 0, 0, 0])
        for t in args.line:
            line += struct.pack('<h', t) + bytes(ENTRY - 2)
        e.poke('MOD_PARTNER_LINE', line)
        call(e, 'modTraitsRefresh')
        e.run('resume')
        e.wait(.5)
        mask = e.peek('MOD_TRAITS', 'I')
        want = expected(args.partner, args.line)
        assert mask == want, f'MOD_TRAITS {mask:#x}, expected {want:#x}'
        for _ in range(6):
            if e.peek('IS_IN_MENU', 'i'):
                break
            e.press('TRIANGLE', 12)
            e.wait(.3)
        assert e.peek('IS_IN_MENU', 'i')
        call(e, 'handleGameMenuSelection', 2)
        e.run('resume')
        await_status(e)
        e.wait(1)
        e.run('shot', str(out / f'{tag}-status.png'))
        e.press('RIGHT', 6)
        await_tab(e, 1)
        e.wait(1)
        e.run('shot', str(out / f'{tag}-tech.png'))
        e.press('RIGHT', 6)
        await_tab(e, 2)
        e.wait(1)
        e.run('shot', str(out / f'{tag}-traits.png'))
        e.press('LEFT', 6)
        await_tab(e, 1)
        e.press('LEFT', 6)
        await_tab(e, 0)
        e.wait(1)
        e.run('shot', str(out / f'{tag}-status-again.png'))
        print(f'{tag}: MOD_TRAITS {mask:#x}')
    finally:
        e.stop()
        if xvfb:
            xvfb.terminate()


if __name__ == '__main__':
    main()
