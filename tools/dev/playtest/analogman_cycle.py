#!/usr/bin/env python3
"""Play the post-game Analogman cycle (arcs/postgame/README.md) and the Machinedramon rematch (arcs/factory/machinedramon.py)
on 2 MB, checking the saved state after each step, with screenshots.

  on:  a save with an original station beaten (Koromon recruited, the portal closed) stores Fragment 1 at the Item
       Keeper and is saved and loaded; its File City visit enters the cycle; a day later the portal opens on a General
       whose fragment is missing; the Generals in the order drawn (each pays its fragment, owes Jijimon's Chain Melon
       scene, and the next station's portal is drawn); the summit does not ask while a fragment is at the Keeper; taken
       back, Jijimon sends the tamer up and the summit takes them;
       a lost Chaosdramon fight leaves the door open, a save and load keeps it, Jijimon talks with it open, the next
       visit fights again without fragments; the win closes the door and starts the 20 days; a second full cycle with
       Jijimon visited only after the third General (three melons owed, one a talk); the third cycle's opening, Andromon's line, 158's door to the rebuilt Machinedramon (Giromon gone), its fight and its
       20 days; New Game+ clears it all. No box may stay on the screen after any step.
  off: nothing of it: a door left open closes and the city rolls the original's portal; 158's door is the base's and
       the wrecked room has no Machinedramon.
  --ending-card CARD: from a save in front of the final fight, the game's own ending runs (the fight is won with the
       HP poked), then the day's wait, the portal's opening and the three Generals; last, Continue on the clear save
       again (its movie) and New Game+ from there with no fight.

  analogman_cycle.py DISC.cue --exe EXE --out DIR [--new-digimon-off | --ending-card CARD] [--port N]
"""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import struct
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from tools.dev.saves.releases import Emu
from tools.dev.playtest.qol import test_card
from tools.langpatch import elf_symbols

PORTAL, DAYS, MACHINE = 16, 28, 29
NEO_THANKS = 238                     # Jijimon's thanks owed for the first NeoCrimson win (state.py)
DOOR_OPEN = 4                        # the portal while the summit's door is open (state.py CHAOS_DOOR_OPEN)
KOROMON, PUNIMON, TANEMON = 202, 215, 244    # their recruit triggers (200 + species)
FRAGMENTS = (128, 129, 130)
CHAIN_MELON = 70
# portal value -> the station it sends to and the fragment that pays
STATIONS = {3: ('fortress', 128), 1: ('ice-hall', 129), 2: ('basement', 130)}


class Run:
    def __init__(self, e, out):
        self.e, self.out, self.n, self.results = e, out, 0, []

    def trigger(self, n, v=None):
        r = self.e.gs('trigger', str(n), *([str(v)] if v is not None else []))
        return int(re.search(r'= (\d)', r).group(1))

    def pstat(self, n, v=None):
        r = self.e.gs('pstat', str(n), *([str(v)] if v is not None else []))
        return int(re.search(r'= (\d+)', r).group(1))

    def bag(self):
        return [t for t in struct.unpack('<30h', bytes(self.e.raw('INVENTORY', 60, self.e.ram()))) if t >= 0]

    def count(self, item):
        """How many of `item` the bag holds: a kind takes one slot and the stack's count is the byte after the 30 slots."""
        raw = bytes(self.e.raw('INVENTORY', 90, self.e.ram()))
        slots = struct.unpack('<30h', raw[:60])
        return sum(raw[60 + i] for i, t in enumerate(slots) if t == item)

    def keep(self, items):
        """A 30-slot bag holding only these items, one each (no full-bag menu after a fight)."""
        n = len(items)
        self.e.poke('INVENTORY', struct.pack('<30h', *items, *([-1] * (30 - n))) + bytes([1] * n) + bytes(30 - n)
                    + bytes(items) + bytes([255] * (30 - n)) + bytes([30]))

    def shot(self, name):
        self.n += 1
        path = self.out / f'{self.n:03d}-{name}.png'
        self.e.run('shot', str(path), check=False)
        return path

    def check(self, what, ok, seen=None):
        self.results.append(dict(check=what, ok=bool(ok), seen=seen))
        print(('PASS ' if ok else 'FAIL ') + what + ('' if seen is None else f'  ({seen})'), flush=True)

    def screen(self):
        return self.e.peek('CURRENT_SCREEN', 'h')

    def partner(self, strong):
        stats, health = ((9999, 9999, 999, 999), 30000) if strong else ((1, 1, 1, 1), 1)
        self.e.poke('PARTNER_ENTITY+0x38', struct.pack('<4h', *stats))
        self.e.poke('PARTNER_ENTITY+0x48', struct.pack('<4h', *[health] * 4))

    def award_open(self, ram=None):
        """UI box 1 is the medal / tamer level award (tamerTickAward, a tamer state of its own: the game stops its clock
        and the tamer until CONFIRM). It can pop up in File City after a day passes or the bag changes."""
        ram = ram or self.e.ram()
        state, render = self.box(1, ram)
        return state != 0 and render == self.e.A('renderAwardSomethingTextbox')

    def warp(self, screen, ex=0):
        # a warp armed over the award's tamer state leaves its box on the next screen as a second window (the game never
        # leaves with it open): answer it first
        answered = False
        for _ in range(10):
            if not self.award_open():
                break
            self.e.press('CONFIRM', 8)
            self.e.wait(1)
            answered = True
        if answered:
            self.e.gs('set', 'gametime_running=0')       # the answer starts the game's clock again (startGameTime)
        if not self.e.warp(screen, ex):
            self.shot(f'warp-{screen}-failed')
            raise AssertionError(f'warp to {screen} failed')
        self.e.wait(2)

    def drive(self, name, done, seconds=400, answer='CONFIRM'):
        """Answer boxes (CONFIRM; SQUARE in a battle) until done() holds or the screen changes; a shot every 2 s."""
        start = self.screen()
        for step in range(seconds):
            ram = self.e.ram()
            if done(ram):
                return True
            if step % 2 == 0:
                self.shot(f'{name}-{step:03d}')
            self.e.press('SQUARE' if self.e.peek('GAME_STATE', 'H', ram) == 1 else answer, 8)
            self.e.wait(1)
        return False

    def step_on(self, x, z, dirs=('UP', 'DOWN', 'LEFT', 'RIGHT')):
        """Put the tamer at (x, z) and walk a little each way until a script runs."""
        for d in dirs:
            self.e.gs('move', str(x), str(z))
            self.e.wait(0.5)
            self.e.press(d, 12)
            self.e.wait(1)
            if self.e.peek('IS_SCRIPT_PAUSED', 'i') == 0:
                return True
        return False

    def city(self):
        self.warp(168)
        self.e.wait(2)

    def free(self, ram=None):
        ram = ram or self.e.ram()
        return self.e.peek('IS_SCRIPT_PAUSED', 'i', ram) != 0 and self.e.peek('TAMER_STATE', 'b', ram) == 0

    def box(self, k, ram):
        """UI box k (UIBoxData, 36 bytes): its state and its render function."""
        state, = struct.unpack_from('<h', ram, self.e.A('UI_BOX_DATA') - 0x80000000 + k * 36 + 18)
        render, = struct.unpack_from('<I', ram, self.e.A('UI_BOX_DATA') - 0x80000000 + k * 36 + 32)
        return state, render

    def strays(self, ram=None):
        """UI box objects (world object 0x1a4, instance = box id) left drawing a box that is closed (state 0): a second
        window that stays on the screen. The harness made one before (2026-12-10) by warping with the medal box open."""
        ram = ram or self.e.ram()
        base = self.e.A('WORLD_OBJECTS') - 0x80000000
        ids = [struct.unpack_from('<hh', ram, base + i * 12) for i in range(128)]
        ids = [k for oid, k in ids if oid == 0x1a4]
        return [k for k in ids if not 0 <= k < 6 or self.box(k, ram)[0] == 0 or ids.count(k) > 1]

    def settle(self, name):
        """Answer what a poke opened (trigger 50 gives the Ending medal: its award box is UI box 1) until no box is open
        and the tamer is free, so that no warp leaves a box behind."""
        for step in range(20):
            ram = self.e.ram()
            if self.free(ram) and all(self.box(k, ram)[0] == 0 for k in range(6)):
                return
            if step == 0:
                self.shot(f'{name}-box')
            self.e.press('CONFIRM', 8)
            self.e.wait(1)
        raise AssertionError(f'{name}: a box stayed open')

    def no_strays(self, where):
        self.check(f'no window left on the screen ({where})', not self.strays(), self.strays())

    def keeper(self, item, store):
        """The Item Keeper (211) through its menu: one `item` stored (bag -> Keeping) or taken out (Keeping -> bag)."""
        e = self.e
        self.warp(211)
        e.gs('move', '150', '-50')
        e.wait(1)
        e.press('UP', 8)
        e.wait(1)
        left = self.e.A('renderKeeperBoxLeft')
        for _ in range(30):
            ram = e.ram()
            if self.box(1, ram) == (1, left) and self.box(2, ram)[0] == 1 and self.box(3, ram)[0] == 0:
                break
            e.press('CONFIRM', 8)       # Agumon's lines, then "Use it"
            e.wait(1.5)
        else:
            self.shot('keeper-never-opened')
            raise AssertionError('the Item Keeper never opened')
        e.wait(1)
        rows = list(e.raw('MOD_KEEPER_NEW', 3, e.ram())) if store else None
        bag = self.bag()
        if store:
            e.press('RIGHT', 8)         # the In hand column; the item is its first row (keep() puts it first)
        else:
            e.chord('R1', 'DOWN')       # the Keeping column's last row: the highest item id, the fragment
        e.wait(1)
        e.press('CONFIRM', 8)           # one across
        e.wait(1.5)
        self.shot('keeper-' + ('stored' if store else 'taken'))
        for _ in range(20):
            if self.free():
                break
            e.press('CANCEL', 8)
            e.wait(1.5)
        return bag, rows


def station(r, portal, name):
    """Through the Back Dimension's last screen to the station the portal sends to, the fight, back to File City."""
    r.partner(True)
    r.keep([t for t in r.bag() if t in (128, 129, 130)])
    r.warp(228, 1)
    r.step_on(-3100, 760, ('LEFT', 'UP', 'DOWN', 'RIGHT'))
    r.drive(f'{name}-station', lambda ram: r.e.peek('CURRENT_SCREEN', 'h', ram) in range(168, 180) and r.free(ram), seconds=500)
    r.shot(f'{name}-back-in-city')


def beaten(r, koromon, portal):
    """The game beaten after an original station (a 0.0.12 save past the ending: no cycle yet). Trigger 50 gives the
    Ending medal, whose box is answered before anything else."""
    e = r.e
    e.gs('trigger', '50', '1')       # the game beaten
    r.settle('medal')
    e.gs('trigger', '256', '1')      # Digitamamon recruited: his summit scene is over
    e.gs('trigger', '344', '1')      # factory_giromon_beaten (the town reopened long ago)
    r.trigger(KOROMON, koromon)
    r.trigger(PUNIMON, koromon)
    r.pstat(PORTAL, portal)
    r.settle('flags')


def reload(r, name):
    """Save at Jijimon's machine (218), start the emulator again with that card and Continue: what the save keeps."""
    e = r.e
    r.warp(218)
    e.save_at_jijimon()
    e.stop()
    card = r.out / f'{name}.mcd'
    shutil.copyfile(e.card_out(), card)
    e.start(str(card))
    assert e.continue_game() == 0, f'Continue of {name} failed'
    e.wait(3)
    r.check(f'{name}: NEW DIGIMON on after the load', e.peek('MOD_OPT_NEW_DIGIMON', 'i') == 1, e.peek('MOD_OPT_NEW_DIGIMON', 'i'))
    e.gs('set', 'gametime_running=0', 'hour=10', 'minute=0')


def summit(r, name, until, seconds=700):
    """Onto the summit's trigger (225) and answer every box (yes first) until `until` holds."""
    e = r.e
    r.warp(225)
    e.gs('move', '0', '-1900')
    for _ in range(4):
        e.press('UP', 12); e.wait(1)
        if e.peek('IS_SCRIPT_PAUSED', 'i') == 0:
            break
    return r.drive(name, until, seconds=seconds)


def in_battle(r):
    return lambda ram: r.e.peek('GAME_STATE', 'H', ram) == 1


def home(r):
    """Back in File City, or in Jijimon's house (218, or 205 in the larger city) once his thanks for the first NeoCrimson
    win (pstat 238, state.py NEO_THANKS) has played: the win's warp ends there the first time."""
    return lambda ram: ((r.e.peek('CURRENT_SCREEN', 'h', ram) in range(168, 180)
                         or (r.e.peek('CURRENT_SCREEN', 'h', ram) in (205, 218) and r.pstat(NEO_THANKS) == 0))
                        and r.free(ram))


def owed(r):
    """The Chain Melons Jijimon owes: Punimon's recruit bit is 1, Tanemon's 2."""
    return r.trigger(PUNIMON) + 2 * r.trigger(TANEMON)


def owned(r):
    kept = r.e.raw('MOD_KEEPER_NEW', 3, r.e.ram())
    return {i for i in FRAGMENTS if i in r.bag() or kept[i - 128]}


def generals(r, cycle, paid, visit=True):
    """The stations in the order drawn until the three fragments are owned; `paid`: the fragments they should pay (the
    rest are owned). With `visit`, Jijimon after each; without, only after the last one. Analogman speaks only at the
    end of the third General's station scene (not asserted: it is in that station's screenshots)."""
    order, due = [], 0
    while r.pstat(PORTAL) in STATIONS and len(order) < 3:
        portal = r.pstat(PORTAL)
        name, fragment = STATIONS[portal]
        r.check(f'{cycle}: the station drawn is one whose fragment is missing', fragment not in owned(r), (portal, owned(r)))
        before = r.pstat(DAYS)
        station(r, portal, f'{cycle}-{name}')
        order.append(portal)
        due += 1
        nxt = r.pstat(PORTAL)
        missing = {p for p, (_, i) in STATIONS.items() if i not in owned(r)}
        r.check(f'{cycle} {name}: fragment {fragment} paid', fragment in r.bag(), r.bag())
        r.check(f'{cycle} {name}: the next station is a missing one, or the summit', nxt in (missing or {0}), (nxt, missing))
        r.check(f'{cycle} {name}: {due} melon(s) owed', owed(r) == due, owed(r))
        if nxt:
            r.check(f'{cycle} {name}: no Koromon and the clock runs on', r.pstat(DAYS) >= before and not r.trigger(KOROMON),
                    (before, r.pstat(DAYS), r.trigger(KOROMON)))
        r.no_strays(f'{cycle} {name}')
        if visit or not nxt:
            while due:
                melons = r.count(CHAIN_MELON)
                talk_jijimon(r, f'{cycle}-{name}-melon-{due}')
                due -= 1
                r.check(f'{cycle} {name}: Jijimon gives a Chain Melon', r.count(CHAIN_MELON) == melons + 1, (melons, r.count(CHAIN_MELON), r.bag()))
                r.check(f'{cycle} {name}: {due} still owed', owed(r) == due, owed(r))
    r.check(f'{cycle}: the stations without repeats, one for each fragment missing',
            len(order) == len(paid) == len(set(order)) and {STATIONS[p][1] for p in order} == set(paid), order)
    r.check(f'{cycle}: after the last General the portal is closed and the clock reset',
            (r.pstat(PORTAL), r.pstat(DAYS)) == (0, 0), (r.pstat(PORTAL), r.pstat(DAYS)))


def win_summit(r, cycle):
    r.partner(True)
    summit(r, f'{cycle}-summit-win', home(r))
    r.check(f'{cycle}: the win closes the door and starts the 20 days', r.pstat(DAYS) == 0 and r.pstat(PORTAL) == 0,
            (r.pstat(DAYS), r.pstat(PORTAL)))
    r.no_strays(f'{cycle} summit win')


def analogman_back(r, cycle):
    r.pstat(DAYS, 19)
    r.city()
    r.check(f'{cycle}: 19 days on, nothing yet', r.pstat(PORTAL) == 0, r.pstat(PORTAL))
    r.pstat(DAYS, 20)
    r.warp(169)
    r.drive(f'{cycle}-city', lambda ram: r.free(ram), seconds=30)
    r.check(f'{cycle}: 20 days on, the Generals again', r.pstat(PORTAL) in STATIONS, r.pstat(PORTAL))


def talk_jijimon(r, name):
    """Jijimon's own talk in his house (218), answered to the end."""
    e = r.e
    r.warp(218)
    e.gs('approach', '0')
    e.wait(1)
    e.press('CONFIRM', 8)
    e.wait(2)
    r.shot(f'{name}-talk')
    ok = r.drive(f'{name}-talk', lambda ram: r.free(ram), seconds=60)
    r.check(f'{name}: his talk ends with the tamer free', ok)


def on(r):
    e = r.e
    r.partner(True)
    # A 0.0.12-style save past the ending: an original station beaten (Koromon and Punimon recruited, the portal closed),
    # Board Fragment 1 already won there and stored at the Item Keeper through its menu; saved and loaded again.
    beaten(r, 1, 0)
    r.pstat(DAYS, 5)
    r.pstat(MACHINE, 0)
    r.keep([128])
    bag, _ = r.keeper(128, store=True)
    r.check('the Item Keeper takes Board Fragment 1', list(e.raw('MOD_KEEPER_NEW', 3, e.ram())) == [1, 0, 0] and 128 not in r.bag(),
            (list(e.raw('MOD_KEEPER_NEW', 3, e.ram())), r.bag()))
    reload(r, 'old-save')
    r.check('the save keeps the stored fragment', list(e.raw('MOD_KEEPER_NEW', 3, e.ram())) == [1, 0, 0],
            list(e.raw('MOD_KEEPER_NEW', 3, e.ram())))
    r.city()
    r.check('the city visit enters the cycle: Koromon and Punimon leave', (r.trigger(KOROMON), r.trigger(PUNIMON)) == (0, 0))
    r.check('portal closed, Analogman a day away', (r.pstat(PORTAL), r.pstat(DAYS)) == (0, 19), (r.pstat(PORTAL), r.trigger(KOROMON)))
    r.check('Machinedramon ready from the ending', r.pstat(MACHINE) >= 20, r.pstat(MACHINE))
    r.no_strays('city')
    r.pstat(DAYS, 20)                # a day later
    r.warp(169)
    r.drive('analogman-city', lambda ram: r.free(ram), seconds=30)
    r.check("a day later the portal opens on a General whose fragment is missing", r.pstat(PORTAL) in (1, 2), r.pstat(PORTAL))
    generals(r, 'cycle1', paid=(129, 130))
    # the summit: the machine takes fragments only from the bag, so with Fragment 1 at the Keeper it does not ask
    r.partner(True)
    asked = summit(r, 'summit-keeper', lambda ram: r.e.peek('GAME_STATE', 'H', ram) == 1 or r.pstat(PORTAL) == DOOR_OPEN, 40)
    r.check('with a fragment at the Item Keeper the summit does not open', not asked and r.pstat(PORTAL) == 0,
            (asked, r.pstat(PORTAL), r.bag()))
    # with nothing to ask, the trigger's script runs again while the tamer stands on it: he walks off, as a player does
    for _ in range(10):
        if r.free():
            break
        e.press('DOWN', 30); e.wait(1)
    r.check('with nothing to ask the tamer walks off the summit trigger', r.free(), r.screen())
    r.keeper(128, store=False)
    r.check('the Item Keeper gives Board Fragment 1 back', list(e.raw('MOD_KEEPER_NEW', 3, e.ram())) == [0, 0, 0] and 128 in r.bag(),
            (list(e.raw('MOD_KEEPER_NEW', 3, e.ram())), r.bag()))
    talk_jijimon(r, 'jijimon-sends-the-tamer-up')       # the three fragments owned: Jijimon's line, then his menu
    # the machine takes them, then lose to Chaosdramon
    r.partner(True)
    summit(r, 'summit-ask', in_battle(r))
    r.check('the door opened', r.pstat(PORTAL) == DOOR_OPEN, r.pstat(PORTAL))
    r.check('the fragments went into the machine', not set(FRAGMENTS) & set(r.bag()), r.bag())
    r.partner(False)
    r.drive('summit-lose', lambda ram: r.e.peek('CURRENT_SCREEN', 'h', ram) != 225 and r.free(ram), seconds=500)
    r.shot('after-the-loss')
    r.check('a loss leaves the door open', r.pstat(PORTAL) == DOOR_OPEN, r.pstat(PORTAL))
    r.no_strays('after the loss')
    # saved and loaded with the door open; Jijimon's talk then; the city leaves the door open
    reload(r, 'door-open')
    r.check('the save keeps the door open', r.pstat(PORTAL) == DOOR_OPEN, r.pstat(PORTAL))
    talk_jijimon(r, 'door-open-jijimon')
    r.city()
    r.check('with the option on the city leaves the door open', r.pstat(PORTAL) == DOOR_OPEN and not r.trigger(KOROMON),
            (r.pstat(PORTAL), r.trigger(KOROMON)))
    # back: the fight starts with no fragments; win both
    win_summit(r, 'cycle1')
    # the second cycle: 20 days on the Generals pay the fragments again (the machine has them), the summit asks again
    analogman_back(r, 'cycle2')
    generals(r, 'cycle2', paid=(128, 129, 130), visit=False)
    r.partner(True)
    summit(r, 'cycle2-summit-ask', in_battle(r))
    r.check('cycle2: the door opened again', r.pstat(PORTAL) == DOOR_OPEN and not set(FRAGMENTS) & set(r.bag()), (r.pstat(PORTAL), r.bag()))
    r.drive('cycle2-summit-win', home(r), seconds=700)
    r.check('cycle2: the win closes the door and starts the 20 days', r.pstat(DAYS) == 0 and r.pstat(PORTAL) == 0,
            (r.pstat(DAYS), r.pstat(PORTAL)))
    analogman_back(r, 'cycle3')
    machinedramon(r)
    new_game_plus(r)


def machinedramon(r):
    e = r.e
    r.warp(157)
    e.gs('approach', '0')
    e.wait(1)
    e.press('CONFIRM', 8)
    e.wait(2)
    r.shot('andromon')
    r.drive('andromon', lambda ram: r.free(ram), seconds=20)
    r.warp(158)
    for x, z in ((-1400, 1000), (-1350, 1050), (-1400, 950)):
        e.gs('move', str(x), str(z)); e.wait(0.5)
        e.press('LEFT', 6); e.press('CONFIRM', 8); e.wait(4)
        if r.screen() != 158:
            break
    r.drive('door', lambda ram: r.e.peek('CURRENT_SCREEN', 'h', ram) == 160 and r.free(ram), seconds=20)
    r.check("158's door leads to the wrecked room", r.screen() == 160, r.screen())
    r.shot('machinedramon-room')
    r.partner(True)
    r.step_on(2500, 600, ('LEFT', 'UP', 'DOWN'))
    # the emulator's clock runs fast: a long fight and its scenes let the night and a new day pass (the daily counter
    # reads 1 by the time the win is looked at), so the game's clock is held at 10:00 for the whole fight
    def won(ram):
        r.e.gs('set', 'gametime_running=0', 'hour=10', 'minute=0')
        return r.free(ram) and r.e.peek('GAME_STATE', 'H', ram) == 0 and r.pstat(MACHINE) == 0
    r.drive('machinedramon', won, seconds=400)
    r.shot('machinedramon-after')
    r.check('the win starts its 20 days', r.pstat(MACHINE) == 0, r.pstat(MACHINE))
    r.warp(160)
    r.shot('wrecked-room-after-win')
    r.step_on(2500, 600, ('LEFT', 'UP', 'DOWN'))
    e.wait(3)
    r.check('after the win no Machinedramon in the room', e.peek('GAME_STATE', 'H') == 0 and r.pstat(MACHINE) == 0,
            (e.peek('GAME_STATE', 'H'), r.pstat(MACHINE)))
    e.gs('set', 'hour=10', 'minute=0')
    r.warp(158)
    for x, z in ((-1400, 1000), (-1350, 1050), (-1400, 950)):
        e.gs('move', str(x), str(z)); e.wait(0.5)
        e.press('LEFT', 6); e.press('CONFIRM', 8); e.wait(4)
        if r.screen() != 158:
            break
    r.drive('door-after', lambda ram: r.free(ram), seconds=20)
    r.check("after the win the door is the base's (159 with a cook, else 160)", r.screen() in (159, 160), r.screen())
    r.shot('door-after-win')
    r.no_strays('Machinedramon')


def start_new_game_plus(r):
    """Jijimon's machine (218): New Game+, until the new game's path starts (MAIN_STATE changes). The game must be
    beaten in this run (trigger 50) for the row to show."""
    e = r.e
    r.warp(218)
    e.gs('move', '-650', '-550')
    e.wait(1)
    # the machine's rows: Use it / Rebirth / New Game+ / Don't use it; Jijimon explains, offers Start again / Not yet
    # and asks once more. Each choice is read from the game (a fixed run of presses lost its place after the ending)
    picks = [2, 0, 0]
    start = (r.screen(), e.peek('MAIN_STATE', 'b'))
    for _ in range(80):
        ram = e.ram()
        if (r.screen(), e.peek('MAIN_STATE', 'b', ram)) != start:
            break
        if picks and e.peek('ACTIVE_INSTRUCTION', 'B', ram) == 0x10:        # a choice is open
            e.wait(0.7)
            want = picks.pop(0)
            for _ in range(12):
                if e.peek('DIALOGUE_SELECTION+10', 'H') == want:
                    break
                e.press('DOWN', 6); e.wait(0.6)
            r.shot(f'new-game-plus-choice-{want}')
        e.press('CONFIRM', 8)
        e.wait(1)
    e.wait(5)
    r.shot('new-game-plus-start')


def new_game_plus(r):
    """New Game+ from Jijimon's machine (218) in the cycle (the Generals open, fragments in the bag and at the Keeper):
    the new run starts outside it."""
    e = r.e
    keeper = e.has('MOD_KEEPER_NEW')         # not on discs older than the Item Keeper's fragments
    r.keep([128, 129])
    if keeper:
        e.poke('MOD_KEEPER_NEW', bytes([0, 0, 1]))
    start_new_game_plus(r)
    ram = e.ram()
    r.check('New Game+ started', e.peek('MAIN_STATE', 'b', ram) == 0, e.peek('MAIN_STATE', 'b', ram))
    r.check('New Game+: the game beaten clear, the portal 0, Koromon not recruited',
            (r.trigger(50), r.pstat(PORTAL), r.trigger(KOROMON)) == (0, 0, 0), (r.trigger(50), r.pstat(PORTAL), r.trigger(KOROMON)))
    r.check('New Game+: no melon owed', owed(r) == 0, owed(r))
    r.check('New Game+: the clocks start again', r.pstat(DAYS) < 20 and r.pstat(MACHINE) < 20, (r.pstat(DAYS), r.pstat(MACHINE)))
    r.check('New Game+: no fragment in the bag or at the Item Keeper',
            not set(FRAGMENTS) & set(r.bag()) and (not keeper or list(e.raw('MOD_KEEPER_NEW', 3, ram)) == [0, 0, 0]),
            (r.bag(), keeper and list(e.raw('MOD_KEEPER_NEW', 3, ram))))
    # the new run's opening: Jijimon's questions, the name, the dark scene, then the Start Village (screen 238) with
    # control back (a freeze on the last question or the name was reported); CONFIRM takes every first answer
    r.drive('opening', lambda ram: r.screen() == 238, seconds=400)
    r.check('New Game+: the questions and the name lead to the Start Village', r.screen() == 238, r.screen())
    # the base game's opening goes on after the name: the talk in Jijimon's house (218, a few minutes of boxes) ends with
    # the tamer free outside it in File City (204; 238 is only the opening's own screen)
    seen = []
    def free_in_village(ram):
        seen.append(r.screen())
        return r.screen() == 204 and r.free(ram) and 218 in seen
    r.drive('village', free_in_village, seconds=400)
    r.check('New Game+: the opening ends with the player in control in File City', r.screen() == 204 and r.free(), r.screen())
    r.shot('new-game-plus-village')


def ending(r, card):
    """The final fight on the summit from a card saved before it, the game's own ending code (only the foe's HP is
    lowered once the battle has started), the day after, the portal's opening and the three Generals."""
    import dwmap
    e = r.e
    e.start(str(card))
    assert e.continue_game() == 0, 'Continue of the pre-final card failed'
    e.poke('MOD_OPT_NEW_DIGIMON', struct.pack('<i', 1))
    e.gs('set', 'gametime_running=0')
    r.shot('before-final')
    r.check('the card stands before the final fight', r.screen() == 225 and not r.trigger(50), (r.screen(), r.trigger(50)))
    screen = dwmap.MapFile((ROOT / 'extracted/MAP/MAP16/MGEN99.MAP').read_bytes())
    tiles = [i for i, value in enumerate(screen.collision) if value == 51]
    i = tiles[len(tiles) // 2]
    e.gs('move', str((i % 100 - 50) * 100 + 50), str((50 - i // 100) * 100 - 50))
    fights = 0
    def step(ram):
        nonlocal fights
        if r.e.peek('GAME_STATE', 'H', ram) == 1:
            r.partner(True)
            for k in range(8):          # NPC_ENTITIES[k].digimonEntity.stats.current.currentHP (104-byte entities)
                if r.e.peek(f'NPC_ENTITIES+{k * 104 + 0x4c}', 'h', ram) > 1:
                    r.e.poke(f'NPC_ENTITIES+{k * 104 + 0x4c}', struct.pack('<h', 1))
            fights += 1
        # the ceremony in File City (its farewell) saves the game, then the credits (MAIN_STATE 3) end on the title
        return fights > 0 and r.e.peek('MAIN_STATE', 'b', ram) == 3
    done = r.drive('ending', step, seconds=1500)
    r.check('the final fight and the ceremony played into the credits', done and fights > 0, (r.screen(), fights))
    e.wait(20)
    r.shot('the-credits')
    with open(e.card_out(), 'rb') as a, open(card, 'rb') as b:
        r.check('the ending saved the game', a.read() != b.read())
    shutil.copy(e.card_out(), r.out / 'after-the-ending.mcd')
    # the credits end on the title, where Continue loads the save the ending made: the same from a fresh start
    err = continue_cleared(r)
    r.shot('after-the-ending')
    r.check('Continue after the credits: the game beaten, in the field', err == 0 and r.trigger(50) == 1 and r.free(),
            (err, r.screen(), r.trigger(50)))
    e.poke('MOD_OPT_NEW_DIGIMON', struct.pack('<i', 1))
    e.gs('set', 'gametime_running=0')
    r.check('the ending opens no station, Analogman a day away', (r.pstat(PORTAL), r.pstat(DAYS), r.trigger(KOROMON)) == (0, 19, 0),
            (r.pstat(PORTAL), r.pstat(DAYS), r.trigger(KOROMON)))
    r.check('Machinedramon ready after the ending', r.pstat(MACHINE) >= 20, r.pstat(MACHINE))
    r.no_strays('after the ending')
    # the day passes on the game's clock
    e.gs('set', 'hour=23', 'minute=58', 'gametime_running=1')
    for _ in range(240):
        if r.pstat(DAYS) == 20:
            break
        e.wait(1)
    e.gs('set', 'gametime_running=0')
    r.check("a day later Analogman's clock is at 20", r.pstat(DAYS) == 20, r.pstat(DAYS))
    r.warp(169)
    r.drive('ending-city', lambda ram: r.free(ram), seconds=30)
    r.check('the next City visit: the portal opens on a General', r.pstat(PORTAL) in STATIONS, r.pstat(PORTAL))
    generals(r, 'after-ending', paid=FRAGMENTS)
    # New Game+ right after Continue on the clear save, with no fight (a reported freeze on its last question): the
    # clear save's movie loads over the title code at EVL's tail, which New Game+ must load again
    err = continue_cleared(r)
    r.check('Continue on the clear save again', err == 0 and r.trigger(50) == 1, (err, r.screen(), r.trigger(50)))
    new_game_plus(r)


def continue_cleared(r):
    """Power on with the card the ending saved and Continue: the clear save (MAIN_STATE 2) plays its movie first
    (main.c, playMovie(2)), which START skips. 0 once the tamer is free in the field."""
    e = r.e
    e.stop()
    e.start(str(r.out / 'after-the-ending.mcd'))
    err = e.continue_game()
    if err == 'no control after Continue':
        for _ in range(90):
            if r.screen() != 0 and r.free():
                err = 0
                break
            e.press('START' if r.screen() == 0 else 'CONFIRM', 8); e.wait(2)
    return err


def off(r):
    e = r.e
    beaten(r, 0, DOOR_OPEN)          # a save from the cycle with the door open, played with the option off
    r.pstat(MACHINE, 30)
    r.city()
    r.check("off: the door closes and the original's portal is back", r.pstat(PORTAL) in (1, 2, 3) and not r.trigger(KOROMON),
            (r.pstat(PORTAL), r.trigger(KOROMON)))
    r.shot('off-city')
    portal = r.pstat(PORTAL)
    r.city()
    r.check('off: later visits keep the station', r.pstat(PORTAL) == portal, r.pstat(PORTAL))
    e.gs('set', 'hour=10', 'minute=0')
    r.warp(158)
    for x, z in ((-1400, 1000), (-1350, 1050), (-1400, 950)):
        e.gs('move', str(x), str(z)); e.wait(0.5)
        e.press('LEFT', 6); e.press('CONFIRM', 8); e.wait(4)
        if r.screen() != 158:
            break
    r.drive('door-off', lambda ram: r.free(ram), seconds=20)
    r.check("off: 158's door is the base's", r.screen() in (159, 160), r.screen())
    r.shot('door-off')
    r.warp(160)                      # the wrecked room itself (the base's door leads here without a cook)
    r.shot('off-wrecked-room')
    r.step_on(2500, 600, ('LEFT', 'UP', 'DOWN'))
    e.wait(3)
    r.check('off: no Machinedramon fight in the wrecked room',
            e.peek('GAME_STATE', 'H') == 0 and r.pstat(MACHINE) == 30, (e.peek('GAME_STATE', 'H'), r.pstat(MACHINE)))
    r.shot('off-wrecked-room-after')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('disc'); p.add_argument('--exe', required=True); p.add_argument('--out', required=True)
    p.add_argument('--new-digimon-off', action='store_true')
    p.add_argument('--ending-card', type=Path, help='a card saved before the final fight: play the real ending into the cycle instead')
    p.add_argument('--port', type=int, default=int(os.environ.get('EMU_PORT', 39271)))
    a = p.parse_args(); out = Path(a.out).resolve(); out.mkdir(parents=True, exist_ok=True)
    e = Emu(a.disc, a.exe, a.port, str(out / 'emu'))
    for name, (address, _, _) in elf_symbols(a.exe + '.elf').items():
        e.table.setdefault(name, address)
    r = Run(e, out)
    try:
        if a.ending_card:
            ending(r, a.ending_card)
        else:
            e.start(test_card(out))
            assert e.continue_game() == 0, 'Continue failed'
            e.gs('set', 'gametime_running=0', 'hour=10', 'minute=0')
            e.poke('MOD_OPT_NEW_DIGIMON', struct.pack('<i', 0 if a.new_digimon_off else 1))
            (off if a.new_digimon_off else on)(r)
    finally:
        (out / 'results.json').write_text(json.dumps(r.results, indent=1, default=repr) + '\n')
        e.stop()
    bad = [x for x in r.results if not x['ok']]
    print(f'{len(r.results) - len(bad)} passed, {len(bad)} failed')
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
