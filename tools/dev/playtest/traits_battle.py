#!/usr/bin/env python3
"""A/B test of the battle traits 8..19 (docs/mods/traits.md) inside a REAL field battle (partner vs two wild Goblimon).

The battle is started the way battle_return.py does it (a Greymon card fixture, big stats, warp to screen 314, approach a
wild Digimon). Inside the live fight the game's own functions are called with MOD_TRAITS poked bit off / bit on and
everything else equal: BTL_calculateDamage, BTL_applyMoveStatus, BTL_calculateHitChance and modBoost. randomLimit is
stubbed to a fixed X (min(X, limit-1)); a status chance is read exactly by sweeping X over 0..99 (the count of X that
land it is the chance in percent), a damage factor from the same roll off and on.

  traits_battle.py --disc build/traits.cue --exe build/traits/exe/SLUS_010.32 --out build/traits-test --port 43102
  (--attach: a battle is already running on the port)
"""
import argparse
import struct
import sys
import time

from tools.dev.playtest.traits_common import *

FIGHTER = 360
FLAGS, SPEEDBUF, POIS, CONF, STUN, FLAT = 52, 50, 28, 30, 32, 34
EXPECT = {  # trait -> (move, range-ish description, expected percent)
}


def start_battle(e, species=5):
    e.gs('set', 'gametime_running=0', 'hour=10', 'minute=0', 'partner.para.condition=0', 'partner.para.age=1',
         'partner.para.evoTimer=0', 'partner.para.remainingLifetime=1000', 'partner.stats.hp=9999',
         'partner.stats.mp=9999', 'partner.stats.currentHP=9999', 'partner.stats.currentMP=9999',
         'partner.stats.off=999', 'partner.stats.def=999', 'partner.stats.speed=999', 'partner.stats.brain=999')
    e.warp(314)
    e.run('pause')
    e.gs('approach', '0', '150')
    e.run('resume')
    for _ in range(60):
        if e.peek('GAME_STATE', 'B'):
            return
        time.sleep(1)
    raise AssertionError('no battle started')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--disc', default='build/traits.cue')
    ap.add_argument('--exe', default='build/traits/exe/SLUS_010.32')
    ap.add_argument('--out', default='build/traits-test')
    ap.add_argument('--port', type=int, default=43102)
    ap.add_argument('--attach', action='store_true')
    a = ap.parse_args()
    start_display()
    if a.attach:
        e = attach(a.disc, a.exe, a.port, a.out)
        if not e.peek('GAME_STATE', 'B'):
            start_battle(e)
    else:
        e = boot(a.disc, a.exe, a.port, a.out, species=5)
        start_battle(e)
    assert e.peek('GAME_STATE', 'B'), 'not in a battle'
    ET = e.A('ENTITY_TABLE')
    ram = e.ram()
    ent = [struct.unpack_from('<I', ram, (ET & 0x1fffff) + 4 * i)[0] for i in range(4)]
    P, E1, E2 = ent[1], ent[2], ent[3]
    cd = struct.unpack_from('<I', ram, e.A('COMBAT_DATA_PTR') & 0x1fffff)[0]
    sl = [r['v0'] for r in batch(e, 'BTL_getFighterSlot', [dict(args=[i]) for i in (1, 2, 3)])]
    slot = {i: (v if v < 0x80000000 else -1) for i, v in zip((1, 2, 3), sl)}
    print('entities', [hex(x) for x in ent], 'fighter slots (entity 1,2,3)', slot)
    MT, TR = e.A('MOD_TRAITS'), e.A('BTL_TECH_RULES')
    hpP = P + 0x4c

    def p32(v): return struct.pack('<I', v)

    def dmg(mask, atk, dfn, move, X=50, hp=None, struck=1, defstat=None):
        pk = [(MT, p32(mask)), (TR + 6, bytes([struck]))]
        if hp is not None:
            pk.append((hpP, struct.pack('<h', hp)))
        if defstat is not None:
            pk.append((P + 0x3a, struct.pack('<h', defstat)))
        return dict(args=[atk, dfn, move], pokes=pk, rand=X)

    def run(items, name='BTL_calculateDamage'):
        return [r['v0'] for r in batch(e, name, items)]

    def ab(label, move, bit_names, atk=None, dfn=None, **kw):
        atk, dfn = atk or P, dfn or E1
        m = bit(*bit_names)
        xs = (0, 13, 27, 50, 73, 99)
        items = [dmg(0, atk, dfn, move, X, **kw) for X in xs] + [dmg(m, atk, dfn, move, X, **kw) for X in xs]
        r = run(items)
        off, on = r[:6], r[6:]
        print(f'{label:46s} move {move:#x} off {off} on {on} ratio {[round(b / a, 3) if a else None for a, b in zip(off, on)]}')
        return off, on

    print('--- damage, partner attacking enemy[2]; 6 rolls x off/on each')
    for e_ in (1,):
        pass
    ab('Guts (HP 2000/9999, under a quarter)', 0x30, ['guts'], hp=2000)
    ab('Guts boundary HP 2499 (4*2499<9999)', 0x30, ['guts'], hp=2499)
    ab('Guts boundary HP 2500 (not low)', 0x30, ['guts'], hp=2500)
    ab('Guts at full HP', 0x30, ['guts'])
    ab('First Strike unspent (struck 0)', 0x30, ['first_strike'], struck=0)
    ab('First Strike spent (struck 1)', 0x30, ['first_strike'], struck=1)
    ab('Brawler, range 1 move', 0x30, ['brawler'])
    ab('Brawler on a range 2 move', 9, ['brawler'])
    ab('Marksman, range 2 move', 9, ['marksman'])
    ab('Marksman on a range 1 move', 0x30, ['marksman'])
    ab('Sweeper, range 3 move', 3, ['sweeper'])
    ab('Sweeper on a range 1 move', 0x30, ['sweeper'])
    ab('Guts + Brawler (additive: +50 %)', 0x30, ['guts', 'brawler'], hp=2000)
    ab('Guts + First Strike (+105 %)', 0x30, ['guts', 'first_strike'], hp=2000, struck=0)
    ab('Thick Hide, enemy hits partner (def 50)', 0x30, ['thick_hide'], atk=E1, dfn=P, defstat=50)
    ab('Thick Hide, enemy hits enemy', 0x30, ['thick_hide'], atk=E1, dfn=E2)
    print('--- never changed with every trait on')
    ab('Counter (0x2d) partner, HP 2000, struck 0', 0x2d, ['guts', 'first_strike', 'brawler', 'marksman', 'sweeper', 'thick_hide'], hp=2000, struck=0)
    ab('Finisher 0x3a partner, all bits', 0x3a, ['guts', 'first_strike', 'brawler', 'marksman', 'sweeper'], hp=2000, struck=0)
    ab('Finisher 0x60 partner, all bits', 0x60, ['guts', 'first_strike', 'brawler', 'marksman', 'sweeper'], hp=2000, struck=0)
    print('--- an enemy never benefits: enemy[2] -> enemy[3], all attacking bits on (ALL minus Thick Hide)')
    for mv in (0x30, 9, 3):
        ab(f'enemy vs enemy, all traits', mv, [n for n in TRAITS if n and n != 'thick_hide'], atk=E1, dfn=E2, hp=2000, struck=0)
    ab('enemy -> partner, partner has ALL (only Thick Hide)', 0x30, [n for n in TRAITS if n], atk=E1, dfn=P, defstat=50)

    print('--- status: BTL_applyMoveStatus(defender, fighter, move), roll X swept 0..99, count of X that land')
    sc, sct = e.A('BTL_STATUS_CASTER'), e.A('BTL_STATUS_CASTER_TRAITS')
    fb = cd + slot[2] * FIGHTER
    fp = cd + slot[1] * FIGHTER

    def status(move, caster_mask, defender, fighter, def_mask=0, caster_type=5):
        items = []
        for X in range(100):
            items.append(dict(args=[defender, fighter, move],
                              pokes=[(MT, p32(def_mask)), (sc, struct.pack('<h', caster_type)), (sct, p32(caster_mask)),
                                     (fighter + FLAGS, b'\0\0'), (fighter + POIS, bytes(8))],
                              reads=[(fighter + FLAGS, 2), (fighter + POIS, 8)], rand=X))
        res = batch(e, 'BTL_applyMoveStatus', items)
        n, timers = 0, set()
        for r in res:
            fl = struct.unpack('<H', r['reads'][0])[0]
            t = struct.unpack('<4h', r['reads'][1])
            if fl & 0xf or t[3] == -1:  # flatten only arms flatTimer = -1
                n += 1  # poison, conf, stun, flat timers
                timers.add(t)
        return n, sorted(timers)[:3]

    # caster = the partner (type 5): its techniques; the mask poked is what BTL_STATUS_CASTER_TRAITS says
    for label, mv, bits_ in (('Afflicter stun 0x11', 0x11, ['afflicter']), ('Afflicter confusion 0xe', 0xe, ['afflicter']),
                             ('Afflicter flatten 5', 5, ['afflicter']), ('Afflicter poison 0x20 (unchanged)', 0x20, ['afflicter'])):
        off = status(mv, 0, E1, fb)
        on = status(mv, bit(*bits_), E1, fb)
        print(f'{label:46s} chance/100 off {off[0]} on {on[0]}')
    for label, mv in (('Pure vs poison 0x20', 0x20), ('Pure vs confusion 0xe', 0xe), ('Pure vs stun 0x11 (not covered)', 0x11), ('Pure vs flatten 5 (not covered)', 5)):
        off = status(mv, 0, P, fp, def_mask=0)
        on = status(mv, 0, P, fp, def_mask=bit('pure'))
        print(f'{label:46s} partner defender: off {off[0]} on {on[0]}')
    on = status(0x20, 0, E1, fb, def_mask=bit('pure'))
    print(f'{"Pure bit on, ENEMY poisoned by 0x20":46s} {on[0]} (must equal the off chance, an enemy has no traits)')
    off = status(0x11, 0, P, fp)
    on = status(0x11, 0, P, fp, def_mask=bit('steady'))
    print(f'{"Steady: stun timers on the partner":46s} off {off[1]} on {on[1]}')
    off = status(0x11, 0, E1, fb)
    on = status(0x11, 0, E1, fb, def_mask=bit('steady'))
    print(f'{"Steady bit on, stun timers on an ENEMY":46s} off {off[1]} on {on[1]}')

    print('--- hit chance (BTL_calculateHitChance, partner as defender / not)')
    fe = cd + slot[2] * FIGHTER
    for mv in (0x30, 9, 0x3a):
        r = []
        for m in (0, bit('nimble')):
            r.append(run([dict(args=[E1, P, fp, mv], pokes=[(MT, p32(m)), (fp + FLAGS, b'\0\0'), (fp + SPEEDBUF, b'\x64\0')])], 'BTL_calculateHitChance')[0])
        r2 = []
        for m in (0, bit('nimble')):
            r2.append(run([dict(args=[P, E1, fe, mv], pokes=[(MT, p32(m)), (fe + FLAGS, b'\0\0'), (fe + SPEEDBUF, b'\x64\0')])], 'BTL_calculateHitChance')[0])
        print(f'Nimble move {mv:#x}: enemy->partner off/on {r}, partner->enemy off/on {r2}')

    print('--- MP cost via modBoost(type, move, 1)')
    for tname, ty in (('partner type 5', 5), ('enemy type 80', 80)):
        for mv in (0x30, 9, 3, 0x14):
            r = [run([dict(args=[ty, mv, 1], pokes=[(MT, p32(m))])], 'modBoost')[0] for m in (0, bit('frugal'))]
            print(f'Frugal {tname} move {mv:#x}: off/on {r}')
    if not a.attach:
        e.stop()


if __name__ == '__main__':
    main()
