#!/usr/bin/env python3
"""Traits in the local two-player VS mode (docs/mods/traits.md, "Where a trait does not work").

Real run on a 2 MB emulator, no memory-card partner needed beyond the Continue at the end:
  1. the title menu; MOD_TRAITS is poked to Guts (a stale mask, as after a game that ended at the title);
  2. two registered Digimon (--p1 / --p2, default Vegiemon Brawler vs Birdramon First Strike) are written into the VS
     buffer and the VS mode is opened (TARGET_MENU 0x38) and played through the select screens with both pads;
  3. once the battle is on (MOD_TRAITS has been zeroed by vs_combat.c) VS_rollAttackOutcome is called with the live
     fighters, rolls stubbed, and the species rows' trait byte switched (DigimonPara.trait): the damage ratio of
     "attacker's own trait on / off", of the defender's Thick Hide, of MOD_TRAITS poked to every bit (must change
     nothing) and of First Strike by `struck` bit for each fighter slot;
  4. the battle is let run to its end (no input) and the title menu is reached again;
  5. MOD_TRAITS at the title (stale 0) and after a real Continue.

  traits_vs.py --disc build/traits.cue --exe build/traits/exe/SLUS_010.32 --out build/traits6-test/vs --port 43460
"""
import argparse
import struct
import time

from tools.dev.playtest.traits_common import *
from tools.dev.playtest.load_camera import card_fixture

TRAIT_OFF = 22          # DigimonPara.trait
MOVES_OFF = 35          # DigimonPara.moves[16]
RANGE_OFF = 8           # Move.range
HOOK = 'VS_tickFrame'   # the VS battle's frame loop (VS__combatMain) does not pass gameLoop
STRUCK = 6              # TechRules.struck


def entry(ty):
    b = bytearray(64)
    struct.pack_into('<7h', b, 0, 900, 500, 250, 150, 120, 100, 50)
    b[28] = ty
    b[29:32] = bytes((0x2e, 0xff, 0xff))
    struct.pack_into('<HBB', b, 32, ty, ty, 0xD7)
    return bytes(b)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--disc', default='build/traits.cue')
    ap.add_argument('--exe', default='build/traits/exe/SLUS_010.32')
    ap.add_argument('--out', default='build/traits6-test/vs')
    ap.add_argument('--port', type=int, default=43460)
    ap.add_argument('--p1', type=int, default=25)
    ap.add_argument('--p2', type=int, default=21)
    a = ap.parse_args()
    start_display()
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    e = make(a.disc, a.exe, a.port, out)
    e.start(str(card_fixture(out, 168, [0, 0, 0], 5, False, 1, 0)))
    for _ in range(200):
        if e.peek('CURRENT_MENU', 'i') == 0 and e.peek('MAIN_MENU_TICKS', 'i') > 3:
            break
        e.press('START')
        time.sleep(.5)
    GUTS = bit('guts')
    traits(e, GUTS)
    print('title: MOD_TRAITS poked to', hex(get_traits(e)))
    ptr = e.peek('VS__REGISTERED_DIGIMON_BUFFER', 'I')
    e.run('poke', f'{ptr:#x}', (entry(a.p1) + bytes(64 * 39) + entry(a.p2) + bytes(64 * 39)).hex())
    e.run('lua', 'PCSX.settings.pads[2].Connected=true return 1')

    def pad2(b, frames=12):
        e.run('lua', f'PCSX.SIO0.slots[2].pads[1].setOverride(PCSX.CONSTS.PAD.BUTTON.{b}); return 1')
        time.sleep(frames / 60 * 3 + .5)
        e.run('lua', f'PCSX.SIO0.slots[2].pads[1].clearOverride(PCSX.CONSTS.PAD.BUTTON.{b}); return 1')

    e.poke('TARGET_MENU', struct.pack('<I', 0x38))
    time.sleep(8)
    t0 = time.time()
    steps = [(1, 'CROSS'), (1, 'CIRCLE'), (1, 'START'), (1, 'TRIANGLE'), (2, 'TRIANGLE'), (2, 'START'), (1, 'START'), (1, 'START')]
    k = 0
    while time.time() - t0 < 400 and get_traits(e) != 0:
        who, b = steps[k % len(steps)]
        k += 1
        (pad2 if who == 2 else e.press)(b)
        time.sleep(4)
    assert get_traits(e) == 0, 'the VS battle did not start'
    print(f'VS battle on after {time.time() - t0:.0f} s: MOD_TRAITS {get_traits(e):#x} (VS zeroed the poked mask)')
    time.sleep(3)

    ET = e.A('ENTITY_TABLE')
    ram = e.ram()
    ent = [struct.unpack_from('<I', ram, (ET & 0x1fffff) + 4 * i)[0] for i in range(3)]
    types = {s: struct.unpack_from('<h', ram, ent[s] & 0x1fffff)[0] for s in (1, 2)}
    print('fighters', {s: (hex(ent[s]), types[s]) for s in (1, 2)})
    rows = {s: r['v0'] for s, r in zip((1, 2), batch(e, 'digimonPara', [dict(args=[types[s]]) for s in (1, 2)], hook=HOOK))}
    ram = e.ram()
    orig = {s: ram[(rows[s] & 0x1fffff) + TRAIT_OFF] for s in (1, 2)}
    # technique ids below 0x3a (0x3a-0x70 are finishers, which a trait never changes): the common and the first slots
    moves = {s: [3, 9, 0x14, 0x2e, 0x2f, 0x30, 0x31, 0x32, 0x33] for s in (1, 2)}
    print('own trait bytes', orig)
    mm = {}
    for s in (1, 2):
        res = batch(e, 'modSpeciesMove', [dict(args=[types[s], m]) for m in moves[s]], hook=HOOK)
        ram = e.ram()
        for m, r in zip(moves[s], res):
            mm[(s, m)] = ram[(r['v0'] & 0x1fffff) + RANGE_OFF]
    print('ranges', {f'{s}:{m:#x}': r for (s, m), r in mm.items()})
    MT, TR = e.A('MOD_TRAITS'), e.A('VS_TECH_RULES')

    def item(att, att_trait, def_trait, move, X, struck=0, mask=0):
        dfn = 3 - att
        return dict(args=[ent[att], ent[dfn], move], rand=X,
                    pokes=[(rows[att] + TRAIT_OFF, bytes([att_trait])), (rows[dfn] + TRAIT_OFF, bytes([def_trait])),
                           (MT, struct.pack('<I', mask)), (TR + STRUCK, bytes([struck]))])

    def damage(items):
        return [r['v0'] for r in batch(e, 'VS_rollAttackOutcome', items, hook=HOOK)]

    def ratio(att, move, att_trait, def_trait=0, **kw):
        xs = (0, 40, 99)
        off = damage([item(att, 0, 0, move, X) for X in xs])
        on = damage([item(att, att_trait, def_trait, move, X, **kw) for X in xs])
        return off, on, [round(b / a, 3) if a else None for a, b in zip(off, on)]

    T = TRAITS
    ok = True
    print('--- A/B: trait byte of the attacker row 0 vs the trait; every fighter, every move')
    for s in (1, 2):
        for m in moves[s]:
            rg = mm[(s, m)]
            for name in ('brawler', 'marksman', 'sweeper'):
                if rg not in (1, 2, 3):
                    continue
                _, _, r = ratio(s, m, T[name])
                want = 1.2 if (name, rg) in (('brawler', 1),) else 1.12 if (name, rg) in (('marksman', 2), ('sweeper', 3)) else 1.0
                good = all(x is not None and abs(x - want) < 0.03 for x in r)
                ok &= good
                if True:
                    print(f'{"OK " if good else "BAD"} fighter {s} move {m:#x} range {rg} {name}: ratios {r} expected {want}')
    print('--- the defender\'s Thick Hide, only the defender\'s row')
    for s in (1, 2):
        m = next(m for m in moves[s] if mm[(s, m)] in (1, 2, 3))
        off, on, r = ratio(s, m, 0, T['thick_hide'])
        good = all(x is not None and abs(x - 0.9) < 0.03 for x in r)
        ok &= good
        print(f'{"OK " if good else "BAD"} fighter {s} hits a Thick Hide: {off} -> {on} {r} expected 0.9')
        off2, on2, r2 = ratio(s, m, T['thick_hide'], 0)
        good = r2 == [1.0, 1.0, 1.0]
        ok &= good
        print(f'{"OK " if good else "BAD"} fighter {s} itself Thick Hide (attacking): ratios {r2} expected 1.0')
    print('--- MOD_TRAITS (the partner\'s mask) poked to every bit changes nothing in VS')
    for s in (1, 2):
        m = next(m for m in moves[s] if mm[(s, m)] in (1, 2, 3))
        base = damage([item(s, 0, 0, m, X) for X in (0, 40, 99)])
        full = damage([item(s, 0, 0, m, X, mask=ALL) for X in (0, 40, 99)])
        good = base == full
        ok &= good
        print(f'{"OK " if good else "BAD"} fighter {s}: {base} vs mask ALL {full}')
    print('--- First Strike by the fighter\'s own struck bit (bit 1 = fighter 1, bit 2 = fighter 2)')
    for s in (1, 2):
        m = next(m for m in moves[s] if mm[(s, m)] in (1, 2, 3))
        for struck in (0, 1, 2, 3):
            off, on, r = ratio(s, m, T['first_strike'], struck=struck)
            spent = bool(struck & s)
            want = 1.0 if spent else 1.75
            good = all(x is not None and abs(x - want) < 0.03 for x in r)
            ok &= good
            print(f'{"OK " if good else "BAD"} fighter {s} struck={struck}: ratios {r} expected {want} (own bit {"set" if spent else "clear"})')
    for s in (1, 2):  # put the rows back
        e.run('poke', f'{rows[s] + TRAIT_OFF:#x}', bytes([orig[s]]).hex())
    e.poke('VS_TECH_RULES+6', b'\0')
    print('MEASUREMENTS', 'ALL OK' if ok else 'MISMATCH')

    print('--- the battle runs to its end')
    e.run('resume')
    t1 = time.time()
    while time.time() - t1 < 600:
        time.sleep(5)
        if e.peek('CURRENT_MENU', 'i') == 0 and e.peek('MAIN_MENU_TICKS', 'i') > 20:
            break
        e.press('CROSS', 10)
    else:
        e.run('shot', str(out / 'vs-hang.png'))
        raise AssertionError('the VS battle did not end in 10 minutes')
    print(f'back at the title menu {time.time() - t1:.0f} s after the measurements (battle ended, no hang)')
    print('title after VS: MOD_TRAITS', hex(get_traits(e)), '(the poked Guts was zeroed and nothing restored it)')
    assert e.continue_game() == 0 and e.in_control()
    print('after a real Continue: MOD_TRAITS', hex(get_traits(e)), 'partner type', e.peek('PARTNER_ENTITY', 'i'),
          'expected', hex(GUTS))
    e.stop()


if __name__ == '__main__':
    main()
