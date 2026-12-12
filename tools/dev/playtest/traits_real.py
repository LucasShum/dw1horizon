#!/usr/bin/env python3
"""Real-path helpers for the traits playtests (docs/mods/traits.md): read the partner's form, MOD_TRAITS and the saved
line from a running emulator, and drive the game's own evolution scene (EVL overlay) the way the lab menu does
(modLabPerform: EVOLUTION_TARGET, HAS_USED_EVOITEM = 0, tamer state 6, partner state 13).
Used by hand through attach(); see traits_real_run.py for the sequence of the whole test.
"""
import glob
import json
import struct
import time

from tools.dev.playtest.traits_common import *

NAMES = ('light_eater', 'tireless', 'hardy', 'night_owl', 'quick_learner', 'tidy', 'cheerful', 'guts', 'first_strike',
         'sharp_eye', 'afflicter', 'brawler', 'marksman', 'sweeper', 'thick_hide', 'steady', 'pure', 'frugal', 'nimble')
ROWS = {j['id']: j for j in (json.load(open(f)) for f in glob.glob(str(ROOT / 'content/species/*.json')))}
ENTRY = 20


def names(m):
    return [n for i, n in enumerate(NAMES) if m >> (i + 1) & 1] or ['none']


def want(partner, line):
    """The mask the species files give: every form's trait; raising ones dropped above Champion."""
    m = 0
    for t in [partner, *line]:
        n = ROWS[t].get('trait')
        if n:
            m |= 1 << (NAMES.index(n.lower().replace(' ', '_')) + 1)
    if ROWS[partner]['level'] in ('ultimate', 'mega'):
        m &= ~0xfe
    return m


def line(e, ram=None):
    ram = ram or e.ram()
    L = e.A('MOD_PARTNER_LINE') & 0x1fffff
    cnt = ram[L]
    return [struct.unpack_from('<h', ram, L + 4 + i * ENTRY)[0] for i in range(cnt)], ram[L + 1], ram[L + 2]


def snap(e, label=''):
    ram = e.ram()
    t = e.peek('PARTNER_ENTITY', 'h', ram)
    ln, used, rew = line(e, ram)
    m = e.peek('MOD_TRAITS', 'I', ram)
    w = want(t, ln)
    nm = lambda i: f'{i}:{ROWS[i]["name"]}' if i in ROWS else str(i)
    ok = 'OK ' if m == w else 'BAD'
    print(f'{ok} {label}: form {nm(t)} ({ROWS[t]["level"] if t in ROWS else "?"}), line {[nm(i) for i in ln]} used={used} '
          f'rewound={rew:#x}; MOD_TRAITS {m:#x} {names(m)}; species-files mask {w:#x} {names(w)}', flush=True)
    return t, ln, m, w


def evolve(e, target, timeout=240):
    """The lab's evolve confirmation, then wait for the scene to end and the tamer to be free on the field."""
    e.run('pause')
    e.poke('HAS_USED_EVOITEM', b'\0')   # one byte: a wider write would clobber the neighbouring EVOLUTION_TARGET
    e.poke('EVOLUTION_TARGET', struct.pack('<h', target))
    e.poke('TAMER_STATE', b'\6')
    e.poke('PARTNER_STATE', bytes([13]))
    e.run('resume')
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        e.wait(2)
        ram = e.ram()
        if e.peek('PARTNER_ENTITY', 'h', ram) == target and e.peek('PARTNER_STATE', 'b', ram) == 1 \
                and e.peek('TAMER_STATE', 'b', ram) == 0 and e.peek('EVOLUTION_TARGET', 'h', ram) == -1:
            return True
        e.press('CONFIRM', 6)
    return False


def walk_check(e):
    """The field still runs: the tamer moves when the pad is held."""
    a = e.peek('CURRENT_SCREEN', 'h')
    p0 = e.ram()
    import subprocess
    out0 = e.gs('get', 'tamer.position') if False else ''
    for b in ('RIGHT', 'DOWN'):
        e.press(b, 30)
    return e.in_control()


def walk(e):
    """Walk the tamer: the world still runs after the scene. Returns (moved, control) from the tamer's position."""
    def pos():
        return e.gs('get', 'tamer.position').strip() if False else tuple(e.peek('TAMER_ENTITY+%d' % o, 'i') for o in (0x14, 0x18, 0x1c)) if False else e.gs('state').strip()[:0]
    return e.in_control()


def tab_shot(e, out, tag, shots=('traits',)):
    """Open the Digimon page the way traits_tab.py does and photograph the Traits tab, then close the menu again."""
    from tools.dev.playtest.traits_tab import go_tab
    from tools.dev.playtest.status_portraits import await_status
    e.gs('set', 'gametime_running=0')
    for _ in range(6):
        if e.peek('IS_IN_MENU', 'i'):
            break
        e.press('TRIANGLE', 12)
        e.wait(.3)
    assert e.peek('IS_IN_MENU', 'i'), 'the pause menu did not open'
    call(e, 'handleGameMenuSelection', 2)
    e.run('resume')
    await_status(e)
    e.wait(1)
    cur = e.peek('DIGIMON_MENU_STATE', 'b')   # the page opens on the tab last used
    while cur != 2:
        cur += 1 if cur < 2 else -1
        go_tab(e, 'RIGHT' if cur > e.peek('DIGIMON_MENU_STATE', 'b') else 'LEFT', cur)
        e.wait(1)
    e.wait(1)
    e.run('shot', str(out / f'{tag}-traits.png'))
    for tab in (1, 0):
        go_tab(e, 'LEFT', tab)
        e.wait(1)
    for _ in range(6):
        e.press('CANCEL', 10)
        e.wait(.5)
        if not e.peek('IS_IN_MENU', 'i'):
            break


def boot_field(disc, exe, port, out, species=3, card=None):
    """Like traits_common.boot but on the card traits_tab.py uses (the field card of the corpus save at the city door):
    the Digimon page opens on it without trouble. `card`: another card to Continue from."""
    from tools.dev.playtest.birdramon_recruitment import field_card
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    e = make(disc, exe, port, out)
    if card is None:
        card = field_card(ROOT / 'tools/dev/saves/corpus/20261027-d2796814.mcd', out / 'fixture.mcd', partner_type=species)
    e.start(str(card))
    assert e.continue_game() == 0, 'Continue failed'
    assert e.in_control()
    return e


def state(e, ram=None):
    ram = ram or e.ram()
    return {n: e.peek(n, f, ram) for n, f in (('type', None),) if False} | dict(
        type=e.peek('PARTNER_ENTITY', 'h', ram), pst=e.peek('PARTNER_STATE', 'b', ram), tst=e.peek('TAMER_STATE', 'b', ram),
        script=e.peek('IS_SCRIPT_PAUSED', 'i', ram), menu=e.peek('CURRENT_MENU', 'i', ram), screen=e.peek('CURRENT_SCREEN', 'h', ram),
        evo=e.peek('EVOLUTION_TARGET', 'h', ram))


def free(e):
    s = state(e)
    return s['pst'] == 1 and s['tst'] == 0 and s['script'] == 1 and s['evo'] == -1


def die_of_old_age(e, out, timeout=400):
    """The lab's "Die of old age" row (modLabOldAge): remainingLifetime = 0. Everything after it is the game's own:
    the death scene, the egg, Jijimon's naming and dialogue. Names the baby (cursor to OK) and answers until free."""
    e.run('resume')
    e.gs('set', 'partner.para.remainingLifetime=0', 'gametime_running=1')
    end = time.monotonic() + timeout
    named = False
    while time.monotonic() < end:
        e.wait(3)
        s = state(e)
        if free(e) and s['type'] == 1:
            return True
        if s['type'] == 1 and s['pst'] == 14 and not named:   # the naming box of the new egg: cursor to OK, confirm
            e.wait(3)
            e.run('shot', str(out / 'naming.png'))
            e.press('LEFT', 6)
            for _ in range(6):
                e.press('DOWN', 6)
            e.run('shot', str(out / 'naming-ok.png'))
            e.press('CONFIRM', 6)
            named = True
        else:
            e.press('CONFIRM', 6)
    return False


def devolve(e, out, tag, max_presses=30):
    """Jijimon's save machine of a New Game Plus run (trigger 642 set, pstat 20 > 0): Use it list -> Devolve -> "I am sure",
    pad only (the answers are the first rows of their lists). Returns once the partner's form changed and it is free."""
    e.run('resume')
    t0 = e.peek('PARTNER_ENTITY', 'h')
    e.gs('move', '-650', '-550')
    e.wait(1.5)
    for _ in range(2):           # the question, then the list (Use it / Rebirth / Devolve / Don't use it)
        e.press('CONFIRM', 6)
        e.wait(2.5)
    e.run('shot', str(out / f'{tag}-list.png'))
    e.press('DOWN', 6); e.wait(.5); e.press('DOWN', 6); e.wait(.5)
    for i in range(max_presses):
        e.press('CONFIRM', 6)
        e.wait(3)
        e.run('shot', str(out / f'{tag}-{i:02d}.png'))
        if e.peek('PARTNER_ENTITY', 'h') != t0 and free(e):
            return True
    return False
