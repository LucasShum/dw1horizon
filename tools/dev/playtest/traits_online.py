#!/usr/bin/env python3
"""Traits and the online battle (docs/mods/traits.md, "Where a trait does not work"): MOD_TRAITS must be 0 for the whole
online fight and be the partner's own mask again when it ends.

Runs one real online client (`online_battle.py pair --clients A`: the test host plays the server) with a Greymon
partner (a battle trait, Guts) on an 8 MB emulator, and while it plays attaches Lua breakpoints to the same emulator
that log, on every vsync where one changes, BTL_OL.active, MOD_TRAITS and GAME_STATE. Nothing is written to the game.

  traits_online.py --disc build/traits.cue --exe build/traits/exe/SLUS_010.32 --out build/traits6-test/online-probe \
      --port 43450 [--display :4345]
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from tools.dev.playtest.qol import ProofEmu
from tools.langpatch import elf_symbols

def lua_probe(sym):
    """a vsync listener that logs (BTL_OL.active, MOD_TRAITS, GAME_STATE) whenever one of them changes; it writes nothing"""
    return '''
      if TP and TP.l then pcall(function() TP.l:remove() end) end
      TP={log={},last=""}
      local m=PCSX.getMemPtr()
      local function r32(a) a=a%%0x200000; return m[a]+m[a+1]*256+m[a+2]*65536+m[a+3]*16777216 end
      TP.l=PCSX.Events.createEventListener('GPU::Vsync',function()
        local s=string.format('online=%%d MOD_TRAITS=%%#x game_state=%%d',r32(%d),r32(%d),m[%d%%0x200000])
        if s~=TP.last then TP.last=s; TP.log[#TP.log+1]=s end
      end)
      return 1
    ''' % (sym['BTL_OL'][0], sym['MOD_TRAITS'][0], sym['GAME_STATE'][0])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--disc', default='build/traits.cue')
    ap.add_argument('--exe', default='build/traits/exe/SLUS_010.32')
    ap.add_argument('--out', default='build/traits6-test/online-probe')
    ap.add_argument('--port', type=int, default=43450)
    ap.add_argument('--species', type=int, default=5)
    ap.add_argument('--screen', type=int, default=90)
    ap.add_argument('--limit', type=int, default=300)
    ap.add_argument('--fighters', nargs='+', default=['5/0x2e,0x32,0x36,0x3a/300,200,250,180,1800,900',
                                                      '126/0x2e,0x33,0x38,0x3d/220,280,200,260,2200,700'])
    a = ap.parse_args()
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    sym = elf_symbols(str(Path(a.exe).resolve()) + '.elf')
    env = dict(os.environ, EMU_PORT=str(a.port))
    cmd = [sys.executable, str(ROOT / 'tools/dev/playtest/online_battle.py'), 'pair', str(Path(a.disc).resolve()),
           '--exe', str(Path(a.exe).resolve()), '--out', str(out / 'run'), '--clients', 'A', '--screen', str(a.screen),
           '--species', str(a.species), '--fighters', *a.fighters, '--limit', str(a.limit), '--seed', '19088743',
           '--no-rand-count', '--port', str(a.port)]
    proc = subprocess.Popen(cmd, stdout=open(out / 'pair.log', 'w'), stderr=subprocess.STDOUT, env=env)
    e = ProofEmu(str(Path(a.disc).resolve()), str(Path(a.exe).resolve()), a.port, str(out / 'probe-emu'))
    armed = False
    log = ''
    t0 = time.monotonic()
    while proc.poll() is None and time.monotonic() - t0 < 2400:
        if not armed:
            try:
                if e.run('lua', 'return PCSX ~= nil', check=False).strip() == 'true':
                    n = e.run('lua', lua_probe(sym)).strip()
                    armed = True
                    print('probe armed:', n, flush=True)
            except Exception:
                pass
        else:
            try:  # the emulator is gone once the client has stopped it: keep what the last poll saw
                got = e.run('lua', 'return table.concat(TP.log,"\\n")', check=False)
                if got.strip():
                    log = got
            except Exception:
                pass
        time.sleep(1)
    print('client exit', proc.returncode)
    print(log)


if __name__ == '__main__':
    main()
