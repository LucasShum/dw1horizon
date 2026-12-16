#!/usr/bin/env python3
"""Hawkmon on the Great Canyon Entrance in every state of the bridge, on the original 2 MB.

The Great Canyon Entrance is screen 36 (the invisible bridge) until the Motor is broken (R1, flag 719); from then on its
three ways in lead to screen 367, the same place with the stone bridge, which runs 36's script and setup ("like": 36).
Hawkmon (arcs/residents/hawkmon.py) stands on the ledge from 05:00 to 07:59 once Shellmon's news (flag 786) has run,
and the post-game challenger copy all day when pstat 8 is 56. This plays each case on the real disc:

  36 before the Motor, 367 after it (a warp in and the real way down from the Top Area, step 0 of screen 44),
  367 out of hours (no Hawkmon, the wild Digimon back), the challenger on 367, a card saved before the Motor and
  continued after it, a card saved standing on 367, and the recruit itself on 367 (talk, yes, the city's flag).

    python3 tools/dev/playtest/hawkmon_stone_bridge.py DISC.cue --exe build/NAME/exe/SLUS_010.32 [--out DIR]
"""
import argparse
import json
from pathlib import Path
import socket
import struct
import sys
import time

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from tools.dev.saves.releases import Emu, JIJIMON
from tools.dev.playtest.birdramon_recruitment import field_card, call_section
from tools.langpatch import elf_symbols

HAWKMON = 184
ROOT1, NEWS, BRIDGE_CROSSED = 719, 786, 103
CHALLENGER_VAR, CH_HAWKMON = 8, 56
WILD = {80, 68}                         # Goblimon by day, Gotsumon at night (screen 36's MAPHEAD section)


def npcs(e, ram=None):
    """{NPC slot: species} of the Digimon the screen spawned (an entity table entry points at the slot)."""
    ram = ram or e.ram()
    base = e.A('NPC_ENTITIES')
    table = e.peek('ENTITY_TABLE', '10I', ram)
    out = {}
    for k in range(8):
        if base + k * 104 in table:
            out[k] = e.peek(f'NPC_ENTITIES+{k * 104}', 'i', ram)
    return out


def entity_of(e, slot, ram=None):
    table = e.peek('ENTITY_TABLE', '10I', ram or e.ram())
    return table.index(e.A('NPC_ENTITIES') + slot * 104)


def recruited(e, ram=None):
    ram = ram or e.ram()
    return bool(e.raw('SPECIES_RECRUITED_BITS', 128, ram)[HAWKMON // 8] & (1 << (HAWKMON % 8)))


def story(e, *, root1, news=1, hour=6, challenger=0):
    for n, v in ((ROOT1, root1), (NEWS, news), (BRIDGE_CROSSED, 1)):
        e.gs('trigger', str(n), str(v))
    e.gs('pstat', str(CHALLENGER_VAR), str(challenger))
    e.gs('set', f'hour={hour}', 'gametime_running=0')
    if recruited(e):
        a = e.A('SPECIES_RECRUITED_BITS') + HAWKMON // 8
        b = e.ram()[a - 0x80000000]
        e.run('poke', f'{a:#x}', bytes([b & ~(1 << (HAWKMON % 8))]).hex())


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('disc'); p.add_argument('--exe', required=True)
    p.add_argument('--port', type=int, default=42151)
    p.add_argument('--out', type=Path, default=Path('build/hawkmon-stone-bridge'))
    p.add_argument('--card', type=Path, default=ROOT / 'tools/dev/saves/corpus/20261027-d2796814.mcd')
    args = p.parse_args()
    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        probe.bind(('127.0.0.1', args.port))
    out = args.out.resolve(); out.mkdir(parents=True, exist_ok=True)
    e = Emu(args.disc, args.exe, args.port, str(out / 'emu'))
    for name, (address, _, _) in elf_symbols(args.exe + '.elf').items():
        e.table.setdefault(name, address)
    e.env['EMU_ARGS'] = '-interpreter -debugger'
    results = {}
    failures = []

    def check(case, ok, **seen):
        results[case] = dict(ok=bool(ok), **seen)
        print(('PASS ' if ok else 'FAIL ') + case, json.dumps(seen), flush=True)
        if not ok: failures.append(case)
        (out / 'result.json').write_text(json.dumps(results, indent=2) + '\n')

    def arrive(screen, ex=0):
        assert e.warp(screen, ex), f'warp {screen} failed'
        e.wait(2)
        return e.peek('CURRENT_SCREEN', 'h')

    def boot(card):
        e.start(card)
        e.run('lua', f"""BR_MOV=PCSX.addBreakpoint({e.A('playMovie')},'Exec',4,'hawk-skip-intro',function()
 PCSX.getRegisters().GPR.n.a1=0
end)""")
        err = e.continue_game()
        assert err == 0, f'Continue failed: {err}'
        e.wait(6); assert e.in_control()
        e.poke('MOD_OPT_STORY', struct.pack('<i', 1))

    try:
        boot(field_card(args.card, out / 'native.mcd'))
        e.gs('set', 'partner.para.age=1', 'partner.para.evoTimer=0', 'partner.para.condition=0',
             'partner.para.foodLevel=100', 'partner.para.remainingLifetime=1000', 'gametime_running=0')
        e.run('save', str(out / 'field.state'))

        def fresh(**kw):
            e.run('load', str(out / 'field.state')); e.run('lua', 'PCSX.resumeEmulator()')
            story(e, **kw)

        # 1. before the Motor: the original screen
        fresh(root1=0)
        s = arrive(36); n = npcs(e); e.run('shot', str(out / '1-gcan01-before-motor.png'))
        check('36 before the Motor, 06:00', s == 36 and n.get(4) == HAWKMON, screen=s, npcs=n)

        # 2. after the Motor: the stone bridge, warped in
        fresh(root1=1)
        s = arrive(367); n = npcs(e); e.run('shot', str(out / '2-gcan21-after-motor.png'))
        check('367 after the Motor, 06:00', s == 367 and n.get(4) == HAWKMON and not WILD & set(n.values()), screen=s, npcs=n)

        # 3. the real way down from the Top Area (44, step 0: warp(367, entry=1) with R1)
        fresh(root1=1)
        arrive(44)
        call_section(e, e.peek('CURRENT_SCRIPT_ID', 'H'), 51, 0)      # step tile 0 is section 51
        for _ in range(40):
            if e.peek('CURRENT_SCREEN', 'h') == 367 and e.peek('TAMER_STATE', 'b') == 0: break
            e.wait(1)
        e.wait(2); s = e.peek('CURRENT_SCREEN', 'h'); n = npcs(e); e.run('shot', str(out / '3-down-from-top-area.png'))
        check('367 by the way down from 44, 06:00', s == 367 and n.get(4) == HAWKMON, screen=s, npcs=n)

        # 4. out of hours: no Hawkmon, and the same Digimon on 367 as on 36
        fresh(root1=0, hour=10)
        s36 = arrive(36); e.wait(3); n36 = npcs(e)
        fresh(root1=1, hour=10)
        s = arrive(367); e.wait(3); n = npcs(e); e.run('shot', str(out / '4-gcan21-10h.png'))
        check('367 at 10:00 (no Hawkmon, as 36)', s == 367 and HAWKMON not in n.values() and n == n36, screen=s, npcs=n,
              on_36=n36, hour=e.peek('HOUR', 'h'))

        # 5. the post-game challenger, all day
        fresh(root1=1, news=0, hour=14, challenger=CH_HAWKMON)
        s = arrive(367); n = npcs(e); e.run('shot', str(out / '5-challenger.png'))
        check('367 challenger day, 14:00', s == 367 and n.get(5) == HAWKMON, screen=s, npcs=n)

        # 6. the recruit on 367: Hawkmon's own talk handler (script 36 section 9, as checkMapInteraction calls it)
        fresh(root1=1)
        arrive(367); ram = e.ram(); n = npcs(e, ram)
        assert n.get(4) == HAWKMON, n
        e.poke('TALKED_TO_ENTITY', bytes([entity_of(e, 4, ram)]))
        script = e.peek('CURRENT_SCRIPT_ID', 'H', ram)
        assert script == 36, script                                   # 367 runs screen 36's script
        call_section(e, script, 9, 1)                                  # slot 4's scriptId in GCAN01/GCAN21 (dws.log: section 9)
        deadline = time.monotonic() + 180; shot = False
        while time.monotonic() < deadline:
            ram = e.ram()
            if recruited(e, ram) and e.peek('IS_SCRIPT_PAUSED', 'i', ram) == 1 and e.peek('TAMER_STATE', 'b', ram) == 0: break
            if not shot and e.peek('GAME_STATE', 'H', ram) != 1:
                e.run('shot', str(out / '6-talk.png')); shot = True
            e.press('CONFIRM', 6); e.wait(.4)
        e.wait(1); ram = e.ram(); e.run('shot', str(out / '6-joined.png'))
        joined = recruited(e, ram)
        news_left = e.gs('trigger', str(NEWS)).strip()
        check('recruit on 367 (yes to the lookout question)', joined and news_left.startswith(f'trigger {NEWS} = 0'),
              recruited=joined, news=news_left, screen=e.peek('CURRENT_SCREEN', 'h', ram))
        s = arrive(367); n = npcs(e)
        check('367 after the recruit (no second Hawkmon)', HAWKMON not in n.values(), screen=s, npcs=n)
        e.warp(207); e.wait(2); n = npcs(e); e.run('shot', str(out / '6-birdra-transport.png'))
        check('Birdra Transport has Hawkmon', HAWKMON in n.values(), screen=e.peek('CURRENT_SCREEN', 'h'), npcs=n)

        # 7. a card saved before the Motor (news told, standing at Jijimon's), continued, then the Motor broken
        fresh(root1=0)
        arrive(JIJIMON)
        e.save_at_jijimon()
        e.stop(); before = out / 'saved-before-motor.mcd'
        import shutil; shutil.copy(e.card_out(), before)
        boot(before)
        story(e, root1=1)
        s = arrive(367); n = npcs(e)
        check('card saved before the Motor, continued, Motor broken: 367', s == 367 and n.get(4) == HAWKMON, screen=s, npcs=n)

        # 8. a card saved standing on 367 after the Motor (the file names 367 as its screen), continued at 06:00
        e.warp(JIJIMON); e.in_control()

        def on_bridge(x):
            x.poke('CURRENT_SCREEN', struct.pack('<h', 367)); x.poke('PREVIOUS_SCREEN', struct.pack('<h', 44))
        e.save_at_jijimon(at_confirm=on_bridge)
        e.stop(); after = out / 'saved-on-367.mcd'
        shutil.copy(e.card_out(), after)
        boot(after)
        story(e, root1=1)
        s0 = e.peek('CURRENT_SCREEN', 'h')
        s = arrive(367); n = npcs(e); e.run('shot', str(out / '8-continued-on-367.png'))
        check('card saved on 367, continued, re-entered at 06:00', s0 == 367 and s == 367 and n.get(4) == HAWKMON,
              continued_on=s0, screen=s, npcs=n)
    except Exception:
        e.run('shot', str(out / 'failure.png'), check=False)
        raise
    finally:
        e.stop()
    print('FAILED: ' + ', '.join(failures) if failures else 'ALL PASS', flush=True)
    sys.exit(1 if failures else 0)


if __name__ == '__main__':
    main()
