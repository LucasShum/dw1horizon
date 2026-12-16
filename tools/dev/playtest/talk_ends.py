#!/usr/bin/env python3
"""The talks whose added handler went on into `npc.talk()` with its guard still holding: each must end.

On v0.0.13 `return numemon0.talk()` jumped back to the top of the section, where the same handler answered again: the
sewer Numemon repeated "So be careful if your partner is a Rookie." forever (player report), and Monzaemon at Jijimon's
house (206) looped without a line for any partner but Numemon. Each case seeds the state its guard reads, enters the
real talk section (as call_section does for the map trigger), closes boxes, and records whether the tamer is free again.

  talk_ends.py DISC --exe EXE --out DIR [--expect-loop]
--expect-loop: the unfixed disc, where every case must still be talking after the deadline.
"""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from tools.dev.saves.releases import Emu
from tools.dev.playtest.airdramon_timeout import native_card
from tools.dev.playtest.birdramon_recruitment import call_section
from tools.dev.playtest.story_convergence import Run
from tools.langpatch import elf_symbols

AGUMON = 3       # a Rookie partner: not a Numemon, so Monzaemon's costume scene is not his answer


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('disc'); p.add_argument('--exe', required=True)
    p.add_argument('--expect-loop', action='store_true')
    p.add_argument('--deadline', type=float, default=40)
    p.add_argument('--port', type=int, default=42373)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args(); a.out.mkdir(parents=True, exist_ok=True)
    card = native_card(ROOT / 'tools/dev/saves/corpus/20261027-d2796814.mcd', a.out / 'test.mcd',
                       partner_type=AGUMON, tamer_position=(1500, 0, -1450))
    e = Emu(a.disc, a.exe, a.port, str(a.out / 'emu'))
    for name, (addr, _, _) in elf_symbols(e.exe + '.elf').items(): e.table.setdefault(name, addr)
    e.env['EMU_ARGS'] = '-interpreter -debugger'          # call_section's breakpoint
    e.ram = lambda: e.api('/api/v1/cpu/ram/raw')
    r = Run(e, a.out); result = dict(disc=Path(a.disc).name, expect_loop=a.expect_loop, cases=[])

    def free(ram=None):
        ram = ram or e.ram()
        return e.peek('TAMER_STATE', 'b', ram) == 0 and e.peek('IS_SCRIPT_PAUSED', 'i', ram) == 1

    def close(case, deadline):
        start = time.monotonic(); presses = 0
        while time.monotonic() - start < deadline:
            if free():
                e.wait(.6)
                if free(): break
            e.press('CONFIRM', 6); presses += 1; e.wait(.4)
            if presses == 12: r.shot(f'{case}-after-12-presses')
        return free(), presses, round(time.monotonic() - start, 1)

    def talk(case, slot, rescue):
        """Enter the NPC's talk and press CONFIRM until the tamer is free or the deadline passes. Still talking: clear
        what the looping handler's guard reads (the rescue a stuck save can take) and see the talk end."""
        e.poke('TALKED_TO_ENTITY', bytes([5 + slot]))
        call_section(e, e.peek('CURRENT_SCRIPT_ID', 'H'), 5 + slot)
        e.wait(1.5); r.shot(f'{case}-start')
        ended, presses, seconds = close(case, a.deadline)
        row = dict(case=case, ended=ended, presses=presses, seconds=seconds)
        r.shot(f'{case}-end')
        if not ended:
            rescue()
            row['rescued'] = close(case + '-rescue', a.deadline)[0]
        result['cases'].append(row); print(json.dumps(row), flush=True)
        return ended

    try:
        e.start(card); assert e.continue_game() == 0
        e.gs('set', 'hour=10', 'minute=0', 'gametime_running=0', 'partner.para.condition=0',
             'partner.para.foodLevel=100', 'partner.para.energyLevel=100', 'partner.para.poopLevel=0',
             'partner.para.tiredness=0', 'partner.para.nextHungerHour=23', 'partner.para.sleepyHour=23')
        # The sewer with the Grey Lord's circle open (no root2), Numemon met once: the player's state.
        r.set(root2=False, sewer_fog_seen=True, sewer_numemon_met=True)
        r.go(220)
        ok = [talk('sewer-numemon', 0, lambda: r.set(sewer_numemon_met=False))]
        # Jijimon's house in the city with Monzaemon there, partner not a Numemon.
        r.recruit(Monzaemon=True)
        r.go(206)
        ok.append(talk('monzaemon-206', 1, lambda: r.recruit(Monzaemon=False)))
        result['passed'] = (not any(ok)) if a.expect_loop else all(ok)
    finally:
        (a.out / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
        e.stop()
    sys.exit(0 if result.get('passed') else 1)


if __name__ == '__main__': main()
