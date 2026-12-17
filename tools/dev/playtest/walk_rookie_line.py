#!/usr/bin/env python3
"""WALK AS ROOKIE in the emulator: the partner walks as the Rookie of its own line (docs/mods/options.md).

  EMU_PORT=38331 DW_SYMS=EXE tools/dev/playtest/walk_rookie_line.py DISC.cue OUTDIR [--card CARD.mcd]

From CARD (default the v0.0.6 save of tools/dev/saves/corpus: an Omnimon, saved before the partner line existed, so it
has no line record), WALK AS ROOKIE on (poked), in the world:
  1. old save: no line, so the static table's Rookie (Omnimon walks as Agumon): old-save.png;
  2. the Cheats menu's Evolve, the real evolution scene each time: Gabumon > Garurumon > WereGarurumon > SaberLeomon,
     then a screen change (an evolution keeps the real form until the next screen): the SaberLeomon walks as Gabumon,
     where the table says Patamon: gabumon-line.png;
  3. Save Game, a fresh boot of that card, Continue: the line came back from the save, still Gabumon: reload.png;
  4. Patamon > Angemon > SaberLeomon: the newest Rookie is Patamon: patamon-line.png; then MetalGarurumon, whose table
     Rookie is Gabumon, walks as Patamon too: metalgarurumon-patamon.png.
Each picture is taken after a step to the left. Checks read MOD_PARTNER_SHOWN (the species drawn) and MOD_PARTNER_LINE from RAM; writes OUTDIR/result.json, exit 1 on a
failed check.
"""

from pathlib import Path as _DevPath
import sys as _dev_sys
_DEV_ROOT = str(next(p for p in _DevPath(__file__).resolve().parents if (p / "tools").is_dir()))
_dev_sys.path.insert(0, _DEV_ROOT)
_dev_sys.path.insert(0, str(_DevPath(_DEV_ROOT) / "tools"))
_dev_sys.path.insert(0, str(_DevPath(_DEV_ROOT) / "tools/dev/playtest"))
import argparse, json, os, struct, sys
import species_proof as sp

ROOT = _DEV_ROOT
CARD = os.path.join(ROOT, 'tools/dev/saves/corpus/20261105-v0.0.6.mcd')
GABUMON, PATAMON, AGUMON = 17, 31, 3
GARURUMON, WEREGARURUMON, SABERLEOMON, METALGARURUMON, ANGEMON, OMNIMON = 22, 62, 258, 191, 20, 461


def line():
    """MOD_PARTNER_LINE: count, then the species of its entries (16-bit fields, 10 per entry, after 4 bytes)"""
    ram = sp.EMU.ram()
    a = sp.EMU.A('MOD_PARTNER_LINE') & 0x1FFFFF
    count = ram[a]
    return [struct.unpack_from('<h', ram, a + 4 + 20 * k)[0] for k in range(count)]


def shown():
    return struct.unpack_from('<h', sp.EMU.ram(), sp.EMU.A('MOD_PARTNER_SHOWN') & 0x1FFFFF)[0]


def walk_on():
    sp.EMU.poke('MOD_OPT_WALK_ROOKIE', (1).to_bytes(4, 'little'))


def settle(want, secs=40):
    """the field plays the change (and reads the other model) while the tamer is free: wait for the shown species"""
    for _ in range(secs):
        if shown() == want:
            break
        sp.EMU.wait(1)
    sp.EMU.wait(3)
    return shown()


def new_screen():
    """an evolution keeps the real form until the next screen: go out of Jijimon's house and back"""
    sp.EMU.warp(sp.EMU.peek('CURRENT_SCREEN', 'h') if sp.EMU.has('CURRENT_SCREEN') else 218)
    sp.EMU.in_control()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('disc')
    ap.add_argument('out')
    ap.add_argument('--card', default=CARD)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    results, failed = [], 0

    def check(name, want, got, extra=None):
        nonlocal failed
        ok = want == got
        failed += not ok
        results.append(dict(check=name, want=want, got=got, ok=ok, **(extra or {})))
        print(('PASS' if ok else 'FAIL'), name, 'want', want, 'got', got, extra or '', flush=True)
        sp.EMU.in_control()     # a message the evolution left (tamer level) closed
        sp.EMU.press('LEFT', 25)  # a step aside: the partner, which arrives under the tamer, is in the picture
        sp.EMU.wait(3)
        sp.run(sp.E + ['shot', os.path.join(a.out, name + '.png')])

    if not sp.boot(a.disc, a.card):
        sys.exit('the card never reached the world')
    check('old-save-line', [], line())
    walk_on()
    check('old-save', AGUMON, settle(AGUMON), dict(partner=sp.partner_type()))

    for t in (GABUMON, GARURUMON, WEREGARURUMON, SABERLEOMON):
        sp.lab_evolve(t, a.out)
    new_screen()
    check('gabumon-line', GABUMON, settle(GABUMON), dict(partner=sp.partner_type(), line=line()))

    sp.save_game(SABERLEOMON, a.out)
    if not sp.boot(a.disc, os.path.join(a.out, f'save-{SABERLEOMON}.mcd')):
        sys.exit('the saved card never reached the world')
    walk_on()   # the saved options keep it too; poked again in case the save machine of the build drops it
    check('reload', GABUMON, settle(GABUMON), dict(partner=sp.partner_type(), line=line()))

    for t in (PATAMON, ANGEMON, SABERLEOMON):
        sp.lab_evolve(t, a.out)
    new_screen()
    check('patamon-line', PATAMON, settle(PATAMON), dict(partner=sp.partner_type(), line=line()))
    sp.lab_evolve(METALGARURUMON, a.out)
    new_screen()
    check('metalgarurumon-patamon', PATAMON, settle(PATAMON), dict(partner=sp.partner_type(), line=line()))

    sp.EMU.stop()
    json.dump(results, open(os.path.join(a.out, 'result.json'), 'w'), indent=2)
    print('%d checks, %d failed' % (len(results), failed))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
