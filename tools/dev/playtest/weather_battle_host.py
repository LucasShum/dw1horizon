#!/usr/bin/env python3
"""Compile the tree's own BTL_weatherDamage (src/btl/battle_main.c) on the host and check every weather against every element:
+20 % for the favoured one, -20 % for the hindered one, nothing in clear weather, with an unknown weather id or in an online battle.

Usage: weather_battle_host.py TREE (build/decomp-int)
"""
import re, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tools'))
import content

# docs/mods/weather.md "In battle": weather id -> (favoured, hindered)
EXPECT = {1: (('water',), ('fire',)), 2: (('air',), ('mech',)), 3: (('ice',), ('nature',)), 4: (('dark', 'light'), ()), 5: (('earth',), ('air',))}


def main():
    src = (Path(sys.argv[1]) / 'src/btl/battle_main.c').read_text()
    m = re.search(r'#define BTL_WEATHER_PERCENT.*?\nstatic int32_t BTL_weatherDamage\(.*?\n}\n', src, re.S)
    assert m, 'BTL_weatherDamage not found'
    call = re.search(r'dmg = BTL_weatherDamage\(dmg, modSpeciesMove\(attacker->entity\.type, move\)->special\);', src)
    assert call and src.index('BTL_calculateDamage(') < call.start(), 'BTL_calculateDamage does not apply the weather'
    code = ('#include <stdint.h>\n#include <stdio.h>\nuint8_t MOD_WEATHER; struct { int active; } BTL_OL;\n' + m.group(0) +
            'int main(void){ for (int on = 0; on < 2; on++) for (int w = 0; w < 8; w++) for (int e = 0; e < 12; e++) {\n'
            '  MOD_WEATHER = w; BTL_OL.active = on; printf("%d %d %d %d\\n", on, w, e, (int)BTL_weatherDamage(1000, e)); } return 0; }\n')
    with tempfile.TemporaryDirectory(prefix='weather-host-') as d:
        c = Path(d) / 'w.c'; c.write_text(code)
        subprocess.run(['gcc', '-O1', '-Wall', '-Werror', '-o', str(Path(d) / 'w'), str(c)], check=True)
        out = subprocess.run([str(Path(d) / 'w')], check=True, capture_output=True, text=True).stdout
    n = 0
    for line in out.splitlines():
        online, w, e, dmg = map(int, line.split()); want = 1000
        if not online and w in EXPECT:
            up, down = ([content.ELEMENTS.index(x) for x in side] for side in EXPECT[w])
            want = 1200 if e in up else 800 if e in down else 1000
        assert dmg == want, f'online {online} weather {w} element {content.ELEMENTS[e]}: {dmg}, expected {want}'
        n += 1
    print(f'weather_battle_host: {n} cases OK')


if __name__ == '__main__':
    main()
