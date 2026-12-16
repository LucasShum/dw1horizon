#!/usr/bin/env python3
"""A quick save made in one run loads in the next, even when the screen is reported differently (a real run, needs a
core and a disc, so it is skipped without them).

    python3 tools/player/test_quicksave_restart.py PATH/TO/horizon-play CORE DISC.cue [SYSTEM_DIR]

Run 1 (window 1280x720) saves slot 1 and run 2 (window 1600x720, the same WIDE AUTO) loads it: the width AUTO came to
is kept in settings.txt ("wide_auto"), so the core build id is the same and the load is exact (script result 1). Then
"wide_auto" is removed, the run measures again (another width) and the same slot must be refused (result 5, "another
version"), which shows the test would catch the bug. SYSTEM_DIR holds the BIOS (default: a temporary folder; give
one with openbios.bin or a real BIOS if the core needs it to start).
"""
import os
import re
import subprocess
import sys
import tempfile


def run(exe, core, system, saves, cue, size, script):
    env = dict(os.environ, SDL_AUDIODRIVER='dummy')
    cmd = [exe, '--core', core, '--system', system, '--saves', saves, '--frames', '1500', '--window', size,
           '--qs-script', script, cue]
    if not os.environ.get('DISPLAY') and os.path.exists('/usr/bin/xvfb-run'):
        cmd = ['xvfb-run', '-a'] + cmd
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=600, env=env)
    return r.stdout + r.stderr


def result(out, op):
    m = re.search(r'script: %s 1 -> (\d+)' % op, out)
    assert m, 'no script result for %s:\n%s' % (op, out[-2000:])
    return int(m.group(1))


def main():
    if len(sys.argv) < 4:
        print('test_quicksave_restart: skipped (needs EXE CORE DISC.cue)')
        return
    exe, core, cue = sys.argv[1:4]
    with tempfile.TemporaryDirectory() as d:
        system = sys.argv[4] if len(sys.argv) > 4 else os.path.join(d, 'system')
        os.makedirs(system, exist_ok=True)
        saves = os.path.join(d, 'saves')
        os.makedirs(saves)
        assert result(run(exe, core, system, saves, cue, '1280x720', '1400:save:1'), 'save') == 0
        out = run(exe, core, system, saves, cue, '1600x720', '1400:load:1')
        assert result(out, 'load') == 1, 'the slot is not loadable after a restart:\n' + out[-2000:]
        sp = os.path.join(saves, 'settings.txt')
        lines = [l for l in open(sp) if not l.startswith('wide_auto')]
        open(sp, 'w').writelines(lines)
        out = run(exe, core, system, saves, cue, '1600x720', '1400:load:1')
        assert result(out, 'load') == 5, 'another width should be refused:\n' + out[-2000:]
    print('test_quicksave_restart: ok')


if __name__ == '__main__':
    main()
