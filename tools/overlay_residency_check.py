#!/usr/bin/env python3
"""Executable code that runs before an overlay is read must not reach into that overlay.

Usage: python3 tools/overlay_residency_check.py ELF [ELF...]

Overlays share one load area, so an address in an overlay holds that overlay's code only while it is the last one read
there. A function of the main executable that runs before the overlay is read and calls (or takes the address of)
anything in it runs whatever another overlay left at that address. v0.0.13 did this: handleBattleStart (main
executable) asked BTL_hasAnimation (BTL_REL) whether a pulled-in wild Digimon has its faint clip, but startBattle calls
handleBattleStart before loadBattleData reads BTL_REL. With QUICK BATTLES off, or its read ahead blocked by a menu,
the address held the menu's code: fights with two or more wild Digimon froze at the start (the touched one shows its
red balloon, the others none) or ended at once with no rewards.

Each rule names a root function and the overlay that is not loaded while it runs. The check walks the executable's call
graph from the root (calls between executable functions, tools/xref.py) and fails on any reached function that
references the overlay, printing the call chain. Run on the linked ELF of a build (build/decomp-dev/build/us/psx/gcc/
SLUS_010.32.elf, or build/NAME/exe*/SLUS_010.32.elf).
"""
import collections
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from xref import MAIN, graph  # noqa: E402

# (root function, overlay section, why the overlay is not resident while the root runs)
RULES = (
    ('handleBattleStart', '.BTL', 'startBattle calls it before loadBattleData reads BTL_REL'),
)


def overlay_hits(target, overlay):
    """The overlay symbols a reference names: an overlay section target, or the candidates of an executable reference
    into the shared load area ('?overlay', 'ADDR OV:sym|OV:sym')."""
    sec, name = target
    if sec == overlay:
        return [name]
    if sec == '?overlay':
        return [h.split(':', 1)[1] for h in name.split(' ', 1)[1].split('|') if h.startswith(overlay[1:] + ':')]
    return []


def check(path):
    size, kind, edges = graph(path)
    calls = collections.defaultdict(set)   # executable function -> executable functions it calls
    into = collections.defaultdict(list)   # executable function -> (target, how) references outside the executable
    for target, sites in edges.items():
        for site, how in sites:
            if site[0] not in MAIN:
                continue
            if target[0] in MAIN:
                if how == 'call':
                    calls[site].add(target)
            else:
                into[site].append((target, how))
    errors = []
    for root, overlay, why in RULES:
        start = ('.main', root)
        if start not in size:
            errors.append(f'{root}: not in {path} (rename the rule in tools/overlay_residency_check.py)')
            continue
        parent = {start: None}
        queue = collections.deque([start])
        while queue:
            fn = queue.popleft()
            for target, how in sorted(into.get(fn, ())):
                for sym in overlay_hits(target, overlay):
                    chain, x = [], fn
                    while x:
                        chain.append(x[1])
                        x = parent[x]
                    errors.append(f'{" -> ".join(reversed(chain))} -> {overlay[1:]}:{sym} ({how}): {root} runs while '
                                  f'{overlay[1:]} is not loaded ({why})')
            for t in sorted(calls.get(fn, ())):
                if t not in parent:
                    parent[t] = fn
                    queue.append(t)
        print(f'{path}: {root}: {len(parent)} executable functions reached, checked for references into {overlay[1:]}')
    return errors


def main(argv):
    if not argv or argv[0] in ('-h', '--help'):
        print(__doc__)
        return 2
    errors = []
    for path in argv:
        errors += check(path)
    for e in errors:
        print('FAIL ' + e)
    return 1 if errors else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
