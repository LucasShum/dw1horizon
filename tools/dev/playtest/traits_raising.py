#!/usr/bin/env python3
"""A/B test of the raising traits (docs/mods/traits.md) 1, 3, 4, 5, 6, 7 on a 2 MB emulator (Tireless: traits_training.py).

Each case pokes MOD_TRAITS (bit off, then on), calls the game's own function at a frame boundary and reads the result.
Randomness is not sampled: randomLimit is stubbed to a fixed value X (min(X, limit - 1)) and the smallest X that no longer
triggers the event is the chance in percent, so "Hardy halves the chance" is read as two exact numbers.

  traits_raising.py --disc build/traits.cue --exe build/traits/exe/SLUS_010.32 --out build/traits-test --port 43101
  (--attach: use the emulator already running on the port, from an earlier run of traits_common.boot)
"""
import argparse
import json
import re
import struct
import sys

from tools.dev.playtest.traits_common import *

LEVEL_H = ROOT / 'build/decomp-int/include/dw/level.h'
SLOTS = {m.group(1): int(m.group(2)) for m in re.finditer(r'#define (MOD_CARE_\w+)\s+(\d+)', LEVEL_H.read_text())}
SLOT_NAME = {v: k for k, v in SLOTS.items()}
CHEERFUL = ['SLEEP_FRESH_HAPPY', 'SLEEP_TRAIN_HAPPY', 'SLEEP_LATER_HAPPY', 'AREA_BAD_HAPPY', 'TIRED_EXHAUSTED_HAPPY',
            'SICK_ONSET_HAPPY', 'SICK_TICK_HAPPY', 'SLEEP_SICK_HAPPY', 'SLEEP_INJ_HAPPY', 'FEED_FULL_HAPPY',
            'WILD_HAPPY', 'LOST_HAPPY', 'FLED_HAPPY']
CHEERFUL = {SLOTS['MOD_CARE_' + n] for n in CHEERFUL}

RESULTS = {}
PARA = lambda e, name: e.A('PARTNER_PARA') + FIELD[name]


def P(e, name, value):
    """A poke of one PartnerPara int16 for batch()."""
    return (PARA(e, name), u(value, 'h'))


def mask_poke(e, mask):
    return (e.A('MOD_TRAITS'), u(mask, 'I'))


def rd(e, name, n=2):
    return (PARA(e, name), n)


def sh(b):
    return struct.unpack('<%dh' % (len(b) // 2), b)


def light_eater(e):
    row = {}
    amounts = (5, 10, 20, 30)
    for mask, label in ((0, 'off'), (bit('light_eater'), 'on')):
        r = batch(e, 'addEnergy', [dict(args=[a], pokes=[mask_poke(e, mask), P(e, 'energyLevel', 0)],
                                        reads=[rd(e, 'energyLevel')]) for a in amounts])
        row[label + ' (amount, energyLevel after from 0)'] = [(a, sh(x['reads'][0])[0]) for a, x in zip(amounts, r)]
    r = batch(e, 'addEnergy', [dict(args=[-10], pokes=[mask_poke(e, bit('light_eater')), P(e, 'energyLevel', 30)],
                                    reads=[rd(e, 'energyLevel')])])
    row['on, addEnergy(-10) from 30 (not scaled)'] = sh(r[0]['reads'][0])[0]
    RESULTS['1 light_eater'] = row


def night_owl(e):
    species_list = list(range(0, 480))
    row = {}
    out = {}
    for mask, label in ((0, 'off'), (bit('night_owl'), 'on')):
        r = batch(e, 'setSleepTimes', [dict(args=[e.A('PARTNER_PARA'), s], pokes=[mask_poke(e, mask)],
                                            reads=[(PARA(e, 'sleepyHour'), 8)]) for s in species_list])
        out[label] = [sh(x['reads'][0]) for x in r]
    diff = {}
    for s, a, b in zip(species_list, out['off'], out['on']):
        d = (a[0], b[0], 'wake', a[2], b[2], 'minutes', a[1], b[1], a[3], b[3])
        diff.setdefault((a[0], b[0], a[2] == b[2], a[1] == b[1] and a[3] == b[3]), []).append(s)
    row['(sleepyHour off, on, wakeup unchanged, minutes unchanged): number of species (first ids)'] = \
        {str(k): (len(v), v[:6]) for k, v in sorted(diff.items())}
    # no species sleeps at 23: poke the table row of species 4 (sleepyHour 22) to 23 and call again (restored after)
    row_addr = e.A('SLEEP_PATTERN') + 12
    wrap = {}
    for m, label in ((0, 'off'), (bit('night_owl'), 'on')):
        r = batch(e, 'setSleepTimes', [dict(args=[e.A('PARTNER_PARA'), 4], pokes=[mask_poke(e, m), (row_addr, b'\x17')],
                                            reads=[(PARA(e, 'sleepyHour'), 8)])])
        wrap[label] = sh(r[0]['reads'][0])
    batch(e, 'careAmt', [dict(args=[0], pokes=[(row_addr, b'\x16')])])
    row['species 4 with its row set to sleepyHour 23: (sleepyH, M, wakeH, M) off, on'] = wrap
    RESULTS['4 night_owl'] = row


def cheerful(e):
    items = []
    for slot in range(150):
        for m in (0, bit('cheerful')):
            items.append(dict(args=[slot], pokes=[mask_poke(e, m)]))
    r = batch(e, 'careAmt', items)
    changed, listed_same, other = {}, {}, {}
    for slot in range(150):
        off, on = r[2 * slot]['v0'], r[2 * slot + 1]['v0']
        name = SLOT_NAME.get(slot, str(slot))
        if off != on:
            changed[name] = (off, on) + (() if slot in CHEERFUL else ('NOT IN CHEERFUL_SLOTS',))
        elif slot in CHEERFUL:
            listed_same[name] = off
        elif name.endswith('HAPPY') and off:
            other[name] = off
    row = {'slots halved (off, on)': changed, 'listed slots with no change (value)': listed_same,
           'other happiness slots, value unchanged (gains or not listed)': other}
    # end to end: tickSicknessMechanics with the roll forced to 0: onset and the first tick both lower the happiness
    period = call(e, 'careGet', SLOTS['MOD_CARE_SICK_PERIOD'])
    need = call(e, 'careGet', SLOTS['MOD_CARE_SICK_MIN_COUNTER'])
    res = {}
    for m, label in ((0, 'off'), (bit('cheerful'), 'on')):
        res[label] = sh(batch(e, 'tickSicknessMechanics', [dict(
            pokes=[mask_poke(e, m), P(e, 'condition', 0), P(e, 'happiness', 90), P(e, 'sicknessCounter', max(need, 1) + 5),
                   P(e, 'sicknessTries', 0), P(e, 'tiredness', 60), (e.A('CURRENT_FRAME'), u(period * 3, 'H')),
                   (e.A('LAST_HANDLED_FRAME'), u(period * 3 - 1, 'H'))],
            rand=0, reads=[rd(e, 'happiness')])])[0]['reads'][0])[0]
    row['tickSicknessMechanics, forced onset, happiness 90 ->'] = res
    RESULTS['7 cheerful'] = row


def chance_by_sweep(e, name, args, setup, hit, die=100):
    """For X in 0..die-1 (randomLimit forced to X) the number of X for which `hit(read bytes)` is true: the chance in
    percent. setup: pokes before the call; reads: PartnerPara condition."""
    r = batch(e, name, [dict(args=args, pokes=setup, rand=x, reads=[rd(e, 'condition', 4)]) for x in range(die)])
    return sum(1 for x in r if hit(struct.unpack('<I', x['reads'][0])[0]))


def hardy(e):
    row = {}
    hp = e.peek('PARTNER_ENTITY+0x48', 'h')
    cur = e.A('PARTNER_ENTITY+0x4c')
    die = call(e, 'careDie', SLOTS['MOD_CARE_FOOD_SICK_DIE'])
    period = call(e, 'careGet', SLOTS['MOD_CARE_SICK_PERIOD'])
    need = call(e, 'careGet', SLOTS['MOD_CARE_SICK_MIN_COUNTER'])
    rest = call(e, 'careAmt', SLOTS['MOD_CARE_SICK_REST_TIRED'])
    free = call(e, 'careAmt', SLOTS['MOD_CARE_SICK_FREE_TRIES'])
    per = call(e, 'careAmt', SLOTS['MOD_CARE_SICK_PER_TRY'])
    half = max(1, hp // 2)
    hpr = 100 * half // hp
    row['setup'] = f'sickness: rest tiredness {rest}, free tries {free}, per try {per}; base hp {hp}, current {half} ({hpr} %), tiredness 80; food die {die}; sickness period {period} frames'
    for m, label in ((0, 'off'), (bit('hardy'), 'on')):
        mp = mask_poke(e, m)
        row[label + ' injury after battle (chance %d expected off)' % (80 - hpr)] = chance_by_sweep(
            e, 'handleBattleInjury', [], [mp, P(e, 'condition', 0), P(e, 'tiredness', 80), (cur, u(half, 'h'))],
            lambda c: c & 0x20)
        row[label + ' spoiled food, handleItemSickness(40)'] = chance_by_sweep(
            e, 'handleItemSickness', [40], [mp, P(e, 'condition', 0)], lambda c: c & 0x40, die)
        for tired in (rest, rest + 20, rest + 40):
            row[label + ' daily sickness, tiredness %d, tries 1' % tired] = chance_by_sweep(
                e, 'tickSicknessMechanics', [],
                [mp, P(e, 'condition', 0), P(e, 'sicknessCounter', max(need, 1) + 5), P(e, 'sicknessTries', 12),
                 P(e, 'tiredness', tired), (e.A('CURRENT_FRAME'), u(period * 3, 'H')),
                 (e.A('LAST_HANDLED_FRAME'), u(period * 3 - 1, 'H'))], lambda c: c & 0x40)
    call(e, 'tamerSetState', 0)  # handleItemSickness opens the sick message
    RESULTS['3 hardy'] = row


def tidy(e):
    """tickPoopingMechanic on 39 consecutive crossings of the poop period (three cycles of 13 frames)."""
    period = call(e, 'careGet', SLOTS['MOD_CARE_POOP_PERIOD'])
    row = {'poop period (frames)': period}
    for m, label in ((0, 'off'), (bit('tidy'), 'on')):
        items = []
        for k in range(1, 40):
            cur = (period * k) % 28800
            items.append(dict(pokes=[mask_poke(e, m), (e.A('TAMER_STATE'), b'\0'), P(e, 'condition', 0), P(e, 'poopLevel', 100),
                                     (e.A('CURRENT_FRAME'), u(cur, 'H')), (e.A('LAST_HANDLED_FRAME'), u(cur - 1, 'H'))],
                              reads=[rd(e, 'poopLevel')]))
        r = batch(e, 'tickPoopingMechanic', items)
        dec = sum(100 - sh(x['reads'][0])[0] for x in r)
        row[label + ' decrements in 39 crossings'] = dec
    RESULTS['6 tidy'] = row


def quick_learner(e):
    """battleMoveLearning with one technique in usedMoves: how many of the 100 rolls (forced 0..99) learn it."""
    species = e.peek('PARTNER_ENTITY', 'h')
    ram = e.ram()
    combat = e.peek('COMBAT_DATA_PTR', 'I', ram)
    used = combat + 1440 + 213
    learned = e.A('PARTNER_ENTITY+0x58')
    paras = e.A('DIGIMON_DATA') + species * 52
    moves = [b for b in ram[(paras & 0x1fffff) + 35:(paras & 0x1fffff) + 51] if b != 0xff]
    row = {'species': species, 'species technique list': moves}
    res = {}

    def sweep(mask, mv, xs):
        items = [dict(pokes=[mask_poke(e, mask), (used, bytes([mv]) + b'\xff' * 11), (learned, bytes(16))],
                      rand=x, reads=[(learned, 16)]) for x in xs]
        return sum(1 for x in batch(e, 'battleMoveLearning', items) if any(x['reads'][0]))
    for mv in moves:
        # a technique the species can learn is learned by the roll 0 (the table's chance is above 0)
        if sweep(bit('quick_learner'), mv, [0]) or sweep(0, mv, [0]):
            res[mv] = {'off': sweep(0, mv, range(0, 100, 5)), 'on': sweep(bit('quick_learner'), mv, range(0, 100, 5))}
    row['technique -> rolls out of 20 (forced 0,5..95, each = 5 percent) that learn it'] = res
    RESULTS['5 quick_learner'] = row


ACTIONS = dict(light_eater=light_eater, night_owl=night_owl, cheerful=cheerful, hardy=hardy, tidy=tidy,
               quick_learner=quick_learner)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--disc', default='build/traits.cue')
    ap.add_argument('--exe', default='build/traits/exe/SLUS_010.32')
    ap.add_argument('--out', default='build/traits-test')
    ap.add_argument('--port', type=int, default=43101)
    ap.add_argument('--partner', type=int, default=3)
    ap.add_argument('--attach', action='store_true')
    ap.add_argument('--only', nargs='*', default=list(ACTIONS))
    args = ap.parse_args()
    xvfb = start_display()
    e = attach(args.disc, args.exe, args.port, args.out) if args.attach else \
        boot(args.disc, args.exe, args.port, args.out, args.partner)
    try:
        e.gs('set', 'gametime_running=0')
        for name in args.only:
            ACTIONS[name](e)
    finally:
        for k, v in RESULTS.items():
            print(k)
            for kk, vv in (v.items() if isinstance(v, dict) else [('', v)]):
                print('   ', kk, '=', json.dumps(vv, default=str))
        if not args.attach:
            e.stop()
        if xvfb:
            xvfb.terminate()


if __name__ == '__main__':
    main()
