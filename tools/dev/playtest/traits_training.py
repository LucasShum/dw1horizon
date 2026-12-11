#!/usr/bin/env python3
"""Tireless (trait 2) in the real gyms: one training session in each training overlay (TRN screen 112, TRN2 screen 99),
once with the trait bit off and once on, everything else equal, and the tiredness the session added.

The gym is entered the way training_care_hud.py does it (fixture: tiredness 14, other care values fixed); the trait is
poked into MOD_TRAITS after the fixture (a state load or a warp does not refresh it), the pad ends the first animation and
the session's award runs through the unchanged state machine.

  traits_training.py --disc build/traits.cue --exe build/traits/exe/SLUS_010.32 --out build/traits-test --port 43103
"""
import argparse
import json

from tools.dev.playtest.traits_common import *  # noqa
from tools.dev.playtest.training_care_hud import fixture, observer, checkpoint, unobserve, care, settle


def session(e, out, prefix, screen, mask, label):
    e.run('load', str(out / 'boot.state'))
    e.run('resume')
    fixture(e, out / 'boot.state', screen, prefix, sessions=1)
    traits(e, mask)
    before = care(e)
    observer(e, prefix)
    btn = 'CROSS' if e.peek('MOD_OPT_BUTTONS', 'i') else 'TRIANGLE'
    e.api('/api/v1/lua/press?button=' + btn)
    e.run('resume')
    try:
        checkpoint(e, 1)
    finally:
        e.api('/api/v1/lua/release?button=' + btn)
    after = care(e)
    unobserve(e)
    assert get_traits(e) == mask
    return dict(prefix=prefix, trait=label, tiredness_before=before['tiredness'], tiredness_after=after['tiredness'],
                added=after['tiredness'] - before['tiredness'], mask=hex(mask))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--disc', default='build/traits.cue')
    ap.add_argument('--exe', default='build/traits/exe/SLUS_010.32')
    ap.add_argument('--out', default='build/traits-test/training')
    ap.add_argument('--port', type=int, default=43103)
    args = ap.parse_args()
    xvfb = start_display()
    e = boot(args.disc, args.exe, args.port, args.out, 3)
    out = Path(args.out).resolve()
    try:
        e.run('save', str(out / 'boot.state'))
        rows = []
        for prefix, screen in (('TRN', 112), ('TRN2', 99)):
            for mask, label in ((0, 'off'), (bit('tireless'), 'on')):
                row = session(e, out, prefix, screen, mask, label)
                print(json.dumps(row), flush=True)
                rows.append(row)
        for prefix in ('TRN', 'TRN2'):
            off = next(r for r in rows if r['prefix'] == prefix and r['trait'] == 'off')['added']
            on = next(r for r in rows if r['prefix'] == prefix and r['trait'] == 'on')['added']
            print(f'{prefix}: tiredness added per session off {off}, on {on}')
    finally:
        e.stop()
        if xvfb:
            xvfb.terminate()


if __name__ == '__main__':
    main()
