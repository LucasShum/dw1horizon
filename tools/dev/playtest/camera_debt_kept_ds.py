#!/usr/bin/env python3
"""The camera's scroll debt survives a tick with the follow off (DuckStation, one row per logic tick).

python3 tools/dev/playtest/camera_debt_kept_ds.py DISC.cue --exe EXE --card CARD.mcd --out build/camdebt \
    [--case 19:0] [--walk 40] [--debt 40] [--off 20] [--port 39733 --display :153]

Continues the card, warps to SCREEN:EXIT, holds RIGHT for --walk ticks of control (off the map's edge), waits
until the scroll is still, then at a tickCameraFollowPlayer stop writes the state the follow's hold leaves while a
camera band is read (modCamDebtX = D, the 3D origin and the scroll D px behind, PLAYER_OFFSET untouched) and turns
the follow off for --off ticks, as a talk or a won battle does. PASS: once the follow is back the debt is repaid and
the tamer stands where he stood on the screen before (within 2 px). Before the fix the debt was dropped on the first
tick without the follow and the tamer stayed D px off his framing.
"""
import argparse
import json
from pathlib import Path
import shutil
import socket
import struct
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from tools.dev import duckstation as ds  # noqa: E402
from tools.dev.playtest.inline_duckstation import Duck  # noqa: E402
from tools.langpatch import elf_symbols  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('disc')
    ap.add_argument('--exe', required=True)
    ap.add_argument('--card', required=True)
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--case', default='19:0')
    ap.add_argument('--walk', type=int, default=40)
    ap.add_argument('--debt', type=int, default=40)
    ap.add_argument('--off', type=int, default=20)
    ap.add_argument('--after', type=int, default=60)
    ap.add_argument('--port', type=int, default=39733)
    ap.add_argument('--display', default=':153')
    a = ap.parse_args()
    out = a.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    private = out / 'duck'
    private.mkdir(exist_ok=True)
    tree = private / 'squashfs-root'
    if not tree.exists():
        shutil.copytree(ROOT / '.tools/duckstation/squashfs-root', tree, symlinks=True)
    ds.D = str(private); ds.BIN = str(tree / 'usr/bin'); ds.INI = str(Path(ds.BIN) / 'settings.ini')
    ds.RUN = str(private / 'run.json'); ds.MAP = str(Path(a.exe + '.elf.map').resolve())
    ds.DISPLAY = a.display; ds.ENV['DISPLAY'] = a.display; ds.GDB_PORT = a.port
    A = {name: row[0] for name, row in elf_symbols(a.exe + '.elf').items()}
    ds.sym = lambda name: A[name.split('+')[0]] + (int(name.split('+')[1], 0) if '+' in name else 0)
    ds.wide_ids = lambda: True
    for sec, k, v in (('Console', 'Enable8MBRAM', 'false'), ('MemoryCards', 'Card1Type', 'Shared'),
                      ('MemoryCards', 'Card2Type', 'None'), ('CDROM', 'ReadSpeedup', '1'),
                      ('CDROM', 'SeekSpeedup', '1'), ('Main', 'EmulationSpeed', '1')):
        ds.setini(sec, k, v)
    card = out / 'card.mcd'
    shutil.copyfile(a.card, card)
    ds.setini('MemoryCards', 'Card1Path', str(card))
    e = Duck(A)
    screen, ex = map(int, a.case.split(':'))
    md = A['MAP_TILE_DATA']
    rows = []
    result = {}
    try:
        ds.main(['start', str(Path(a.disc).resolve())])
        time.sleep(3)
        ds.focus(ds.window())
        assert e.continue_game() == 0
        for _ in range(20):  # dialogs shown on Continue (medals...)
            time.sleep(1.2)
            if e.peek('TAMER_STATE', 'b') == 0 and e.peek('IS_SCRIPT_PAUSED', 'i') == 1:
                break
            e.press('CONFIRM')
        g = ds.GDB(); g.s.settimeout(120); g.s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        rd = lambda s, n: g.read(A[s] if isinstance(s, str) else s, n)
        u = lambda s, f: struct.unpack('<' + f, rd(s, struct.calcsize(f)))[0]

        def tamer_screen_x():
            m = struct.unpack('<9h', rd('GsWSMATRIX', 18)); t = struct.unpack('<3i', rd(A['GsWSMATRIX'] + 20, 12))
            tp = u(A['TAMER_ENTITY'] + 4, 'I')
            loc = struct.unpack('<3i', rd(tp + 0x78, 12))
            x = (m[0] * loc[0] + m[1] * loc[1] + m[2] * loc[2]) // 4096 + t[0]
            z = (m[6] * loc[0] + m[7] * loc[1] + m[8] * loc[2]) // 4096 + t[2]
            return x * u('VIEWPORT_DISTANCE', 'i') // z + u('DRAWING_OFFSET_X', 'i')

        g.write(A['TAMER_SUB_STATE'], b'\0')
        g.write(A['TARGET_MAP'], struct.pack('<h', screen))
        g.write(A['CURRENT_EXIT'], bytes([ex]))
        g.write(A['TAMER_STATE'], b'\5')
        assert g.cmd('Z0,%x,4' % A['tickCameraFollowPlayer']) == 'OK'
        phase, n, held, still, inject = 'arrive', 0, False, 0, None
        try:
            for total in range(4000):
                if phase == 'inject' and inject is None:
                    d = a.debt  # tickCameraFollowPlayer's hold: debt D, origin and scroll held behind, PLAYER_OFFSET kept
                    g.write(A['modCamDebtX'], struct.pack('<h', d))
                    g.write(A['DRAWING_OFFSET_X'], struct.pack('<i', u('DRAWING_OFFSET_X', 'i') + d))
                    g.write(md + 0x1bb4, struct.pack('<h', u(md + 0x1bb4, 'h') - d))
                    g.write(A['CAMERA_FOLLOW_PLAYER'], struct.pack('<i', 0))
                    inject = total
                if inject is not None and total == inject + a.off:
                    g.write(A['CAMERA_FOLLOW_PLAYER'], struct.pack('<i', 1))
                g.cmd('c')
                ctl = (u('CURRENT_SCREEN', 'h') == screen and u('TAMER_STATE', 'b') == 0 and
                       u('IS_SCRIPT_PAUSED', 'i') == 1 and u('GAME_STATE', 'h') == 0)
                r = dict(tick=total, phase=phase, cx=u(md + 0x1bb4, 'h'), dox=u('DRAWING_OFFSET_X', 'i'),
                         pox=u('PLAYER_OFFSET_X', 'h'), debtx=u('modCamDebtX', 'h'), follow=u('CAMERA_FOLLOW_PLAYER', 'i'),
                         tsx=tamer_screen_x() if ctl else 0)
                rows.append(r)
                if phase == 'arrive' and ctl:
                    subprocess.run(['xdotool', 'keydown', 'Right'], env=ds.ENV); held = True
                    phase = 'walk'
                elif phase == 'walk':
                    n += 1
                    if n >= a.walk:
                        subprocess.run(['xdotool', 'keyup', 'Right'], env=ds.ENV); held = False
                        phase = 'settle'
                elif phase == 'settle':
                    still = still + 1 if len(rows) > 1 and rows[-2]['cx'] == r['cx'] else 0
                    if still >= 10:
                        result['tsx_before'] = r['tsx']; result['cx_before'] = r['cx']
                        phase = 'inject'
                elif phase == 'inject' and total >= inject + a.off + a.after:
                    break
        finally:
            if held:
                subprocess.run(['xdotool', 'keyup', 'Right'], env=ds.ENV)
            g.cmd('z0,%x,4' % A['tickCameraFollowPlayer'])
            g.close()
        held_rows = [r for r in rows if inject is not None and inject <= r['tick'] < inject + a.off]
        end = rows[-1]
        result.update(tsx_held=held_rows[-1]['tsx'] if held_rows else None, debt_held=held_rows[-1]['debtx'] if held_rows else None,
                      tsx_end=end['tsx'], cx_end=end['cx'], debt_end=end['debtx'])
        result['pass'] = bool(held_rows) and end['debtx'] == 0 and abs(end['tsx'] - result['tsx_before']) <= 2
        ds.main(['shot', str(out / 'end.png')])
    finally:
        ds.main(['stop'])
        with open(out / 'ticks.tsv', 'w') as f:
            cols = ['tick', 'phase', 'cx', 'dox', 'pox', 'debtx', 'follow', 'tsx']
            f.write('\t'.join(cols) + '\n')
            for r in rows:
                f.write('\t'.join(str(r[c]) for c in cols) + '\n')
        print(json.dumps(result), flush=True)
    sys.exit(0 if result.get('pass') else 1)


if __name__ == '__main__':
    main()
