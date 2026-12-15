#!/usr/bin/env python3
"""modTraitsRefresh (docs/mods/traits.md): the trait mask after a load, an evolution and a new egg, and the traits adding
up for life (the Rookie's raising trait still in force at Ultimate and Mega). The partner's form (PARTNER_ENTITY.type) and MOD_PARTNER_LINE are poked, then the game's own
modTraitsRefresh / modPartnerLinePush(oldType) run on the 2 MB emulator, and MOD_TRAITS is compared with the mask the
species files give (the same rule traits_tab.py uses).

  traits_refresh.py --disc build/traits.cue --exe build/traits/exe/SLUS_010.32 --out build/traits-test --port 43101
  (--attach: use the emulator already running on the port)
"""
import argparse
import glob
import json
import struct

from tools.dev.playtest.traits_common import *

ENTRY = 20  # sizeof(ModLineEntry)
NAMES = ('light_eater', 'tireless', 'hardy', 'night_owl', 'quick_learner', 'tidy', 'cheerful', 'guts', 'first_strike',
         'sharp_eye', 'afflicter', 'brawler', 'marksman', 'sweeper', 'thick_hide', 'steady', 'pure', 'frugal', 'nimble')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--disc', default='build/traits.cue')
    ap.add_argument('--exe', default='build/traits/exe/SLUS_010.32')
    ap.add_argument('--out', default='build/traits-test')
    ap.add_argument('--port', type=int, default=43101)
    ap.add_argument('--attach', action='store_true')
    a = ap.parse_args()
    start_display()
    e = attach(a.disc, a.exe, a.port, a.out) if a.attach else boot(a.disc, a.exe, a.port, a.out, species=3)
    rows = {j['id']: j for j in (json.load(open(f)) for f in glob.glob(str(ROOT / 'content/species/*.json')))}

    def want(partner, line):
        m = 0
        for t in [*line, partner]:
            n = rows[t].get('trait')
            if n:
                m |= 1 << (NAMES.index(n.lower().replace(' ', '_')) + 1)
        return m

    def names(m):
        return [n for i, n in enumerate(NAMES) if m >> (i + 1) & 1] or ['none']

    T, L = e.A('PARTNER_ENTITY'), e.A('MOD_PARTNER_LINE')
    orig = struct.unpack('<h', e.ram()[T & 0x1fffff:][:2])[0]
    loaded = e.peek('MOD_TRAITS', 'I')

    def line_bytes(line):
        b = bytes([len(line), 0, 0, 0])
        for t in line:
            b += struct.pack('<h', t) + bytes(ENTRY - 2)
        return b + bytes(4 + 9 * ENTRY - len(b)) if len(b) < 4 + 9 * ENTRY else b

    def refresh(ptype, line, fn='modTraitsRefresh', args=()):
        pk = [(T, struct.pack('<h', ptype)), (L, line_bytes(line))]
        r = batch(e, fn, [dict(args=list(args), pokes=pk, reads=[(e.A('MOD_TRAITS'), 4)])])[0]
        return struct.unpack('<I', r['reads'][0])[0]

    ok = True

    def check(label, got, expect):
        nonlocal ok
        ok &= got == expect
        print(f'{"OK " if got == expect else "BAD"} {label}: MOD_TRAITS {got:#x} {names(got)}, expected {expect:#x} {names(expect)}')

    # a real Continue: the mask is made when the loaded partner is created (initializePartner), and holds its form's trait
    own = want(orig, [])
    check(f'CONTINUE, the card\'s {rows[orig]["name"]} as loaded (its own trait at least)', loaded & own if own else loaded, own)
    AG, GR, BM = 3, 5, 104   # Agumon (rookie, Hardy), Greymon (champion, Guts), BlueMeramon (ultimate, Frugal)
    check('Rookie Agumon, line [Agumon]', refresh(AG, [AG]), want(AG, [AG]))
    check('Champion Greymon, line [Agumon, Greymon]', refresh(GR, [GR, AG]), want(GR, [GR, AG]))
    check('Ultimate BlueMeramon, line [BlueMeramon, Greymon, Agumon]: Hardy kept',
          refresh(BM, [BM, GR, AG]), want(BM, [BM, GR, AG]))
    # the longest road: Elecmon (Quick Learner), Leomon (Guts), IceLeomon (Steady), SaberLeomon (Sharp Eye)
    EL, LE, IL, SL = 18, 48, 63, 258
    check('Mega SaberLeomon, line [SaberLeomon, IceLeomon, Leomon, Elecmon]: four traits, Quick Learner kept',
          refresh(SL, [SL, IL, LE, EL]), want(SL, [SL, IL, LE, EL]))
    check('EVOLUTION IceLeomon -> SaberLeomon: modPartnerLinePush(IceLeomon)',
          refresh(SL, [IL, LE, EL], 'modPartnerLinePush', [IL]), want(SL, [IL, LE, EL, SL]))
    check('REWIND SaberLeomon -> IceLeomon: the Mega\'s Sharp Eye goes, Quick Learner stays',
          refresh(IL, [IL, LE, EL]), want(IL, [IL, LE, EL]))
    # a new egg: line restarts with the form it hatched as (Botamon, no trait)
    check('NEW EGG: modPartnerLinePush(-1) as Botamon', refresh(1, [AG, GR], 'modPartnerLinePush', [0xffffffff]), 0)
    cnt = e.ram()[L & 0x1fffff]
    print(f'   line count after the new egg: {cnt} (expected 1)')
    ok &= cnt == 1
    # an evolution: Agumon -> Greymon, EVL ends in modPartnerLinePush(oldType)
    check('EVOLUTION Agumon -> Greymon: modPartnerLinePush(Agumon), line [Agumon]',
          refresh(GR, [AG], 'modPartnerLinePush', [AG]), want(GR, [AG, GR]))
    check('EVOLUTION Greymon -> BlueMeramon: modPartnerLinePush(Greymon)',
          refresh(BM, [GR, AG], 'modPartnerLinePush', [GR]), want(BM, [GR, AG, BM]))
    # Sukamon: turning into him and his way back are not written; a Sukamon that evolves into something else is
    SK, ET = 39, 42

    def count_top():
        r = e.ram()[L & 0x1fffff:]
        return r[0], struct.unpack('<h', r[4:6])[0]

    for label, ptype, old, expect_line in (
            ('INTO SUKAMON: Greymon -> Sukamon, line [Greymon, Agumon] kept', SK, GR, [GR, AG]),
            ('WAY BACK: Sukamon -> Greymon, line [Greymon, Agumon] kept', GR, SK, [GR, AG]),
            ('SUKAMON EVOLVES: Sukamon -> Etemon, Etemon written on top', ET, SK, [ET, GR, AG])):
        check(label, refresh(ptype, [GR, AG], 'modPartnerLinePush', [old]), want(ptype, expect_line))
        got = count_top()
        good = got == (len(expect_line), expect_line[0])
        ok &= good
        print(f'   {"OK " if good else "BAD"} line count, top species {got}, expected {(len(expect_line), expect_line[0])}')
    # put the emulator back as it was
    refresh(orig, [orig])
    print('RESULT', 'all as expected' if ok else 'MISMATCH (see BAD lines)')
    if not a.attach:
        e.stop()


if __name__ == '__main__':
    main()
