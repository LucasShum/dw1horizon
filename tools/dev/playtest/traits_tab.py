#!/usr/bin/env python3
"""Capture the Traits tab of the Digimon page and check the mask the partner's line gives (docs/mods/traits.md).

Supply a matching disc and executable. The partner is the card's, with the species asked for; its line is poked and
modTraitsRefresh called, so the tab shows what a partner raised along that line would.

  traits_tab.py --disc DISC.cue --exe EXE --out DIR [--partner 5 --line 3] [--language 6] [--only-traits]

--language is the game's MOD_LANG number (0 en, 1 es, 2 pt-br, 3 fr, 4 de, 5 it, 6 ja, 7 ca, 8 zh-hans, 9 id,
10 zh-hant), written to the card's option byte so the game boots in it. --only-traits skips the Status and Tech shots.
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


def go_tab(e, key, tab):
    """Press `key` until the tab is the one asked (a press during the tab's load is lost, a loaded Mega's takes longer)."""
    for _ in range(4):
        e.press(key, 6)
        try:
            await_tab(e, tab)
            return
        except AssertionError:
            pass
    raise AssertionError(f'tab {tab} did not become interactive')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--disc', required=True)
    parser.add_argument('--exe', required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--partner', type=int, default=5)
    parser.add_argument('--line', type=int, nargs='*', default=[3])
    parser.add_argument('--tag', default='')
    parser.add_argument('--language', type=int, default=0)
    parser.add_argument('--font', choices=('new', 'classic'), default='new', help='OPTIONS FONT (option byte 4; Chinese always NEW)')
    parser.add_argument('--only-traits', action='store_true')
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
    if args.language in (8, 10):   # Chinese needs the 8 MB machine (the 2 MB game refuses it and boots English)
        e.env['EMU_ARGS'] += ' -8mb'
    try:
        card = field_card(ROOT / 'tools/dev/saves/corpus/20261027-d2796814.mcd', out / 'fixture.mcd',
                          partner_type=args.partner)
        if True:   # the fixture card's options: language (byte 7) and font (byte 4: 1 NEW, 2 CLASSIC)
            from tools.dev import memory_card as mcd
            c = mcd.Card(card)
            data = c.read('BASLUS-01032DMR0')
            size = 0x2000 if len(data) >= 0x6000 else 0x1000
            for k in range(2):   # the options record (tag 9) of both extension copies, byte 7 is the language
                offset = 0x2000 + k * size
                head = data[offset:offset + size]
                records = []
                for rec, value in mcd.parse_records(head):
                    if rec == 9:
                        value = bytearray(value)
                        value[7] = args.language
                        value[4] = 1 if args.font == 'new' else 2
                        value = bytes(value)
                    records.append((rec, value))
                c.write('BASLUS-01032DMR0', offset, mcd.build_extension(head, records, size))
            header = bytearray(data[0x54:0x60])
            header[7] = args.language
            header[4] = 1 if args.font == 'new' else 2
            c.write('BASLUS-01032DMR0', 0x54, header)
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
        assert e.peek('MOD_LANG', 'i') == args.language, f"MOD_LANG {e.peek('MOD_LANG', 'i')}"
        print('MOD_FONT', e.peek('MOD_FONT', 'b'), '(0 NEW, 2 CLASSIC)')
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
        if not args.only_traits:
            e.run('shot', str(out / f'{tag}-status.png'))
        go_tab(e, 'RIGHT', 1)
        e.wait(1)
        if not args.only_traits:
            e.run('shot', str(out / f'{tag}-tech.png'))
        go_tab(e, 'RIGHT', 2)
        e.wait(1)
        e.run('shot', str(out / f'{tag}-traits.png'))
        if not args.only_traits:
            go_tab(e, 'LEFT', 1)
            go_tab(e, 'LEFT', 0)
            e.wait(1)
            e.run('shot', str(out / f'{tag}-status-again.png'))
        print(f'{tag}: MOD_TRAITS {mask:#x}')
    finally:
        e.stop()
        if xvfb:
            xvfb.terminate()


if __name__ == '__main__':
    main()
