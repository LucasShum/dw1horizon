#!/usr/bin/env python3
"""A wild fight with two Digimon on screen and QUICK BATTLES off, in 2 MB DuckStation: the battle must start.

python3 tools/dev/playtest/two_wild_battle_ds.py DISC.cue --exe EXE --card CARD.mcd --out build/two-wild \
    [--screen 88 --exit 1 --slots 0,1] [--port 39741 --display :153]

EXE is the executable's path without .elf (build/NAME/exe/SLUS_010.32), CARD a card whose slot 1 continues into the
field (build/states/file-city.mcd). Runs a private copy of .tools/duckstation (no shared setting or card changes).

v0.0.13 and v0.0.14 froze here (player report, Freezeland 88): handleBattleStart asked BTL_REL whether a pulled-in
Digimon has its faint clip before BTL_REL was read, and without the QUICK BATTLES read ahead the address held the menu's
code. The touched Digimon showed its red balloon, the other none, and the game stayed in GAME_STATE 3 with ENEMY_COUNT 0.
The script continues the card, turns QUICK BATTLES off, warps to SCREEN, checks BTL_REL was not read ahead
(MOD_BTL_PRELOAD 0), holds the two wild slots side by side in front of the Tamer, touches the first and talks through.
PASS: GAME_STATE 1 with ENEMY_COUNT 2 within 30 s. The static check of the same rule is tools/overlay_residency_check.py.
"""
import argparse
import json
import math
from pathlib import Path
import shutil
import struct
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from tools.dev import duckstation as ds  # noqa: E402
from tools.dev.playtest.inline_duckstation import Duck  # noqa: E402
from tools.langpatch import elf_symbols  # noqa: E402

LOCK = threading.Lock()


def npc_data(g, table, slot):
    """The position data of NPC slot (0x68 bytes per slot, pointer at +4) or None."""
    p = struct.unpack('<I', g.read(table['NPC_ENTITIES'] + slot * 0x68 + 4, 4))[0]
    return p if 0x80000000 < p < 0x801FFF00 else None


def place(table, slots, spots):
    with LOCK:
        g = ds.GDB()
        try:
            for slot, (x, z) in zip(slots, spots):
                p = npc_data(g, table, slot)
                if p:
                    g.write(p + 0x78, struct.pack('<3i', x, 0, z))
                    g.write(table['NPC_ENTITIES'] + slot * 0x68 + 0x10, struct.pack('<3i', x << 15, 0, z << 15))
        finally:
            g.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('disc')
    ap.add_argument('--exe', required=True)
    ap.add_argument('--card', required=True, type=Path)
    ap.add_argument('--out', required=True, type=Path)
    ap.add_argument('--screen', type=int, default=88)
    ap.add_argument('--exit', type=int, default=1)
    ap.add_argument('--slots', default='0,1')
    ap.add_argument('--port', type=int, default=39741)
    ap.add_argument('--display', default=':153')
    a = ap.parse_args()
    out = a.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    slots = [int(s) for s in a.slots.split(',')]
    private = out / 'duck'
    tree = private / 'squashfs-root'
    if not tree.exists():
        shutil.copytree(ROOT / '.tools/duckstation/squashfs-root', tree, symlinks=True)
    ds.D = str(private); ds.BIN = str(tree / 'usr/bin'); ds.INI = str(Path(ds.BIN) / 'settings.ini')
    ds.RUN = str(private / 'run.json'); ds.MAP = str(Path(a.exe + '.elf.map').resolve())
    ds.DISPLAY = a.display; ds.ENV['DISPLAY'] = a.display; ds.GDB_PORT = a.port
    table = {name: row[0] for name, row in elf_symbols(a.exe + '.elf').items()}
    ds.sym = lambda name: table[name.split('+')[0]] + (int(name.split('+')[1], 0) if '+' in name else 0)
    ds.wide_ids = lambda: True
    for sec, k, v in (('Console', 'Enable8MBRAM', 'false'), ('MemoryCards', 'Card1Type', 'Shared'),
                      ('MemoryCards', 'Card2Type', 'None')):
        ds.setini(sec, k, v)
    card = out / 'card.mcd'
    shutil.copyfile(a.card, card)
    ds.setini('MemoryCards', 'Card1Path', str(card))
    e = Duck(table)
    result = dict(screen=a.screen, slots=slots)
    stop = threading.Event()
    try:
        ds.main(['start', str(Path(a.disc).resolve())])
        assert e.continue_game() == 0, 'Continue failed'
        e.poke('MOD_OPT_QUICK_BATTLE', b'\0')
        ds.main(['warp', str(a.screen), str(a.exit)])
        for _ in range(60):
            time.sleep(1)
            if e.peek('CURRENT_SCREEN', 'h') == a.screen and e.peek('GAME_STATE', 'b') == 0 and e.peek('TAMER_STATE', 'b') == 0:
                break
        else:
            raise AssertionError('no control on screen %d' % a.screen)
        time.sleep(3)
        result['preload'] = e.peek('MOD_BTL_PRELOAD', 'B')
        assert result['preload'] == 0, 'BTL_REL was read ahead: the case needs QUICK BATTLES off'
        with LOCK:
            g = ds.GDB()
            try:
                g.write(table['PARTNER_ENTITY'] + 0x38, struct.pack('<4h', 999, 999, 400, 400))
                tx, _, tz = struct.unpack('<3i', g.read(table['TAMER_POSITION_DATA'] + 0x78, 12))
            finally:
                g.close()
        spots = [(tx - 150 + 300 * k, tz + 260) for k in range(len(slots))]

        def hold():
            while not stop.is_set():
                place(table, slots, spots)
                time.sleep(0.2)
        t = threading.Thread(target=hold, daemon=True)
        t.start()
        time.sleep(2)
        with LOCK:
            ds.main(['approach', str(slots[0]), '150'])
        time.sleep(0.5)
        ds.main(['shot', str(out / '1-before.png')])
        e.press('CONFIRM')
        time.sleep(1.5)
        stop.set(); t.join()
        start = time.time()
        while time.time() - start < 30:
            e.press('CONFIRM')
            time.sleep(1.5)
            state, enemies = e.peek('GAME_STATE', 'b'), e.peek('ENEMY_COUNT')
            if state == 1 and enemies >= 2:
                break
        result.update(game_state=state, enemy_count=enemies, seconds=round(time.time() - start, 1))
        ds.main(['shot', str(out / '2-after.png')])
        result['ok'] = state == 1 and enemies == len(slots)
        print(('PASS' if result['ok'] else 'FAIL') + ': GAME_STATE %d, ENEMY_COUNT %d after %.0f s'
              % (state, enemies, result['seconds']))
    finally:
        stop.set()
        ds.main(['stop'])
        (out / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    sys.exit(0 if result.get('ok') else 1)


if __name__ == '__main__':
    main()
