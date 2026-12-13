#!/usr/bin/env python3
"""The departed partner end to end (docs/mods/departed-partner.md), on an original-2-MB disc.

  xvfb-run -a python3 tools/dev/playtest/departed_partner.py DISC.cue --exe EXE --out DIR [--partner SPECIES]

Boots the release corpus card, notes the partner (species, stats, techniques, name) and ends its life as the Cheats'
Die of old age row does. After the egg hatches it requires: trigger 634 set, and exactly one registration marked as
departed and waiting (name byte 13 = 0xC0) holding that partner, every other registration untouched. By day Overdell
Cemetery has its wild Digimon and no spirit; at night only the spirit. Its talk starts a battle in which the enemy
becomes the departed species with the registration's stats and techniques and NORMAL's late step is off. The battle is
won by force: the trigger clears, the late step is back, the spirit leaves, and the next night the wild Digimon are
there again. Screenshots and result.json under --out.
"""
from pathlib import Path
import argparse
import json
import os
import struct
import sys
import time

ROOT = next(p for p in Path(__file__).resolve().parents if (p / 'tools').is_dir())
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from tools.dev.playtest.qol import test_card
from tools.dev.playtest.eggs import EggEmu, evolve, reach_box, choose, hatch
from tools.dev.playtest.birdramon_recruitment import call_section
from tools.langpatch import elf_symbols

CEMETERY = 35
MEDAL = 638                        # MEDAL_TRIGGER(28), Last Farewell (include/dw/ids.h)
TRIGGER = 634                      # DEPARTED_TRIGGER (include/dw/vs.h)
REGS = 0x700                       # REGISTERED_SAVE_OFFSET
LEFT = {0: 1500, 1: 2500, 2: 4000, 3: 6000}       # chips left by a Rookie, Champion, Ultimate, Mega -> their bits
MARK = 0xC0                        # REGISTERED_DEPARTED | REGISTERED_WAITING (the low 6 bits of that byte hold part of its life)
WREGS = 668                        # ScriptState.wregs; 9 the living partner's battles and cups, 59 the spirit is loaded, 60 the page shown
LIFE = dict(days=11, cups=2, battles=37)
CHALLENGER, CH_BAKEMON = 15, 36    # story/mods/what-the-island-forgot (save.lock, state.py)
JIJIMON_HOUSE = 218
ARMED = 239  # state.py CHALLENGE_ARMED
FROM_HP = 175                      # MOD_BT_NORMAL_FROM_HP in include/dw/mod_battle.h
BAKEMON = 37
NPC = 0x68                         # sizeof an NPC_ENTITIES record


def flag(e, n):
    return int(e.gs('trigger', str(n)).split('=')[1].split()[0])


def registrations(e, ram=None):
    return [e.raw(f'SAVE_FILE+{REGS + i * 0x40}', 0x40, ram or e.ram()) for i in range(40)]


def record(raw):
    hp, mp, off, de, spd, brn, disc = struct.unpack_from('<7h', raw, 0)
    wide, check, tag = struct.unpack_from('<HBB', raw, 0x20)
    return dict(hp=hp, mp=mp, off=off, **{'def': de}, speed=spd, brain=brn, discipline=disc,
                name=raw[14:28].hex(), species=wide if tag == 0xD7 and check == raw[28] and wide else raw[28],
                moves=list(raw[29:32]), mark=raw[27], life=life(raw))


def life(raw):
    """days, cups and battles of a departed registration (include/dw/vs.h departedLife)."""
    off, de, spd, brn, disc = struct.unpack_from('<5H', raw, 4)
    v = (raw[27] & 0x3F) | (disc >> 7) << 6 | (off >> 14) << 15 | (de >> 14) << 17 | (spd >> 14) << 19 | (brn >> 14) << 21
    return dict(days=v & 0x7F, cups=v >> 7 & 0x3F, battles=v >> 13 & 0x3FF)


def purse(e, ram=None):
    """the tamer's bits and how many of each chip the bag holds (items 23 to 28: offense, defense, brains, speed, HP, MP)."""
    ram = ram or e.ram()
    raw = e.raw('INVENTORY', 90, ram)
    kinds = struct.unpack_from('<30h', raw, 0)
    return e.peek('MONEY', 'i', ram), [sum(raw[60 + i] for i, k in enumerate(kinds) if k == 23 + c) for c in range(6)]


def talk(e, slot, out, label, until, shots=4, presses=60):
    """talk to the NPC in `slot`, CONFIRM through the boxes until `until()` holds; a picture of each of the first boxes"""
    e.poke('TALKED_TO_ENTITY', bytes([5 + slot])); call_section(e, e.peek('CURRENT_SCRIPT_ID', 'H'), 5 + slot)
    e.wait(1.5); e.run('shot', str(out / f'{label}-0.png'))
    for n in range(presses):
        if until(): return True
        e.press('CONFIRM', 6)
        for _ in range(15):
            if until(): return True
            e.wait(.1)
        if n < shots: e.run('shot', str(out / f'{label}-{n + 1}.png'))
    return until()


def fighter(e, address, ram=None):
    """type, base stats and techniques of the entity at `address` (DigimonEntity: stats.base at +0x38)."""
    ram = ram or e.ram(); o = address - 0x80000000
    off, de, spd, brn = struct.unpack_from('<4h', ram, o + 0x38)
    hp, mp = struct.unpack_from('<2h', ram, o + 0x48)
    return dict(type=struct.unpack_from('<i', ram, o)[0], hp=hp, mp=mp, off=off, **{'def': de}, speed=spd, brain=brn,
                moves=list(ram[o + 0x44:o + 0x48]))


def present(e, ram=None):
    ram = ram or e.ram(); base = e.A('NPC_ENTITIES')
    return {s for s in range(8) if e.peek(f'ENTITY_TABLE+{4 * (2 + s)}', 'I', ram) == base + s * NPC}


def go(e, hour, label, out, minute=0):
    e.gs('set', f'hour={hour}', f'minute={minute}', 'gametime_running=0')
    assert e.warp(CEMETERY), f'{label}: the cemetery did not load'
    e.wait(3); assert e.in_control(8), f'{label}: no control'
    e.run('shot', str(out / f'{label}.png'))
    return sorted(present(e))


def book(e, out, result, raw, rec):
    """Jijimon's book: a second departed partner is written in a free slot, then every page is read."""
    free = next(i for i, r in enumerate(registrations(e)) if r[28] == 0)
    other = bytearray(raw); other[14:27] = b'OLDFRIENDXYZ\0'; other[27] = 0x80 | 5; other[12:14] = struct.pack('<H', 50 | 3 << 7)
    e.poke(f'SAVE_FILE+{REGS + free * 0x40}', bytes(other)); result['second'] = life(bytes(other))
    assert e.warp(JIJIMON_HOUSE), 'the house did not load'
    e.wait(3); assert e.in_control(8)
    pages = []
    def page():
        ram = e.ram(); n = e.peek(f'SCRIPT_STATE+{WREGS + 2 * 60}', 'H', ram)
        if n and (not pages or pages[-1][0] != n):
            pages.append([n, e.peek('SCRIPT_STATE+457', 'B', ram), e.peek('SCRIPT_STATE+458', 'B', ram), e.peek('SHOP_VARIABLE', 'i', ram), e.peek('SCRIPT_STATE+459', 'B', ram)])
            e.wait(1.2); e.run('shot', str(out / f'book-page-{len(pages)}.png'))
        return False
    for attempt in range(3):  # Jijimon's first words after Agumon's arrival come once, before the talk the book hooks
        e.poke('TALKED_TO_ENTITY', bytes([5])); call_section(e, e.peek('CURRENT_SCRIPT_ID', 'H'), 5)
        e.wait(1.5); e.run('shot', str(out / f'book-{attempt}-0.png'))
        for n in range(40):
            page()
            ram = e.ram()
            if n > 3 and e.peek('IS_SCRIPT_PAUSED', 'i', ram) == 1 and e.peek('TAMER_STATE', 'b', ram) == 0: break
            e.press('CONFIRM', 6); e.wait(1.2); page()
            if n < 8: e.run('shot', str(out / f'book-{attempt}-{n + 1}.png'))
        if pages: break
        e.wait(1)
    result['pages'] = pages
    # the last number: 1 a name the player typed (two bytes a letter), 0 never named (the second one's is ASCII, as a species')
    want = sorted([[i + 1, v['days'], v['cups'], v['battles'], named] for i, v, named in ((free, result['second'], 0), (result['keptSlots'][0], rec['life'], 1))])
    assert sorted(pages) == want, (pages, want)
    assert e.peek(f'SCRIPT_STATE+{WREGS + 2 * 60}', 'H') == 0, 'the book was left open'


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('disc'); p.add_argument('--exe', required=True); p.add_argument('--out', required=True)
    p.add_argument('--partner', type=int, help='evolve the partner into this species before it dies')
    p.add_argument('--full-bag', action='store_true', help='fill the bag before the fight: bits instead of the chips')
    p.add_argument('--egg', type=int, default=0)
    p.add_argument('--port', type=int, default=int(os.environ.get('EMU_PORT', 39271)))
    a = p.parse_args(); out = Path(a.out).resolve(); out.mkdir(parents=True, exist_ok=True)
    e = EggEmu(a.disc, a.exe, a.port, str(out / 'emu')); e.ram_mb = 2; e.env['EMU_ARGS'] = '-interpreter -debugger'; e.out = out
    for name, (address, _, _) in elf_symbols(a.exe + '.elf').items(): e.table.setdefault(name, address)
    e.table['SEQ'] = e.table['DOOA_REINCARNATION_SEQ']
    result = {}

    def write():
        (out / 'result.json').write_text(json.dumps(result, indent=2) + '\n')

    try:
        e.start(test_card(out)); assert e.continue_game() == 0, 'Continue failed'
        e.wait(5); assert e.in_control()
        if a.partner is not None: evolve(e, a.partner)
        ram = e.ram()
        before = fighter(e, e.A('PARTNER_ENTITY'), ram); before['name'] = e.raw('PARTNER_ENTITY+0x68', 14, ram).hex()
        result['partner'] = before
        regs0 = registrations(e, ram)
        result['flagBefore'] = flag(e, TRIGGER)
        result['fromHpNormal'] = normal = e.peek(f'MOD_BATTLE+{2 * FROM_HP}', 'h', ram)
        assert result['flagBefore'] == 0 and not any(r[28] and r[27] & 0x80 for r in regs0), 'the card already has a departed partner'
        # its life so far: the days it lived, and the battles and cups the engine counted for it
        e.gs('set', f"partner.para.age={LIFE['days']}"); e.poke(f'SCRIPT_STATE+{WREGS + 2 * 9}', struct.pack('<H', LIFE['battles'] | LIFE['cups'] << 10))

        # the death, the egg and the hatch (tools/dev/playtest/eggs.py)
        e.gs('set', 'partner.para.remainingLifetime=0'); e.poke('HAS_IMMORTAL_HOUR', b'\0')
        for _ in range(60):
            if e.peek('IS_NATURAL_DEATH', 'i') == 1: break
            e.wait(.5)
        assert e.peek('IS_NATURAL_DEATH', 'i') == 1, 'old-age death did not start'
        reach_box(e, out); e.wait(1); choose(e, a.egg, 8)
        result['hatch'] = hatch(e, out, a.egg); assert result['hatch']['control'], 'no control after the hatch'
        ram = e.ram()
        result['baby'] = e.peek('PARTNER_ENTITY', 'i', ram)
        regs1 = registrations(e, ram)
        kept = [i for i, r in enumerate(regs1) if r[28] and r[27] & MARK == MARK]
        result['flagAfter'] = flag(e, TRIGGER); result['keptSlots'] = kept
        assert result['flagAfter'] == 1, 'trigger 634 is not set after the rebirth'
        assert len(kept) == 1, kept
        rec = record(regs1[kept[0]]); result['record'] = rec
        assert regs0[kept[0]][28] == 0, 'the record went over a registration'
        assert all(regs0[i] == regs1[i] for i in range(40) if i != kept[0]), 'another registration changed'
        assert regs0[kept[0]][0x24:] == regs1[kept[0]][0x24:], 'the spare bytes of the slot changed'
        for k in ('off', 'def', 'speed', 'brain'): rec[k] &= 0x3FFF          # their two top bits hold part of its life
        for k in ('hp', 'mp', 'off', 'def', 'speed', 'brain'): assert rec[k] == before[k], (k, rec, before)
        assert rec['life'] == LIFE, rec['life']
        assert e.peek(f'SCRIPT_STATE+{WREGS + 2 * 9}', 'H', ram) == 0, 'the count of the new partner does not start at 0'
        assert rec['species'] == before['type'], (rec, before)      # (the card's technique row is filled by the game later)
        name = bytes.fromhex(rec['name']).split(b'\0')[0]
        assert name and len(name) <= 12 and bytes.fromhex(before['name']).startswith(name), rec
        write()

        # the newborn must outlast the fight's first seconds
        e.gs('set', 'partner.stats.hp=9999', 'partner.stats.currentHP=9999', 'partner.para.condition=0',
             'partner.para.foodLevel=100', 'partner.para.tiredness=0', 'partner.para.remainingLifetime=1000')
        e.run('save', str(out / 'reborn.state'))

        day = go(e, 12, 'day', out); result['day'] = day
        slot = 7; pd = e.A('NPC_ENTITIES') + slot * NPC
        kind = lambda: e.peek(f'NPC_ENTITIES+{slot * NPC}', 'i')
        # the night is 20:00 to 5:00; (slot 0 is the Bakemon of the original recruit, there until it joins the city)
        result['hours'] = hours = {}
        for hour, minute in ((19, 50), (20, 0), (0, 0), (4, 50), (5, 0)):   # (ten minutes clear: the clock runs through the load)
            here = go(e, hour, f'hour-{hour:02}{minute:02}', out, minute); hours[f'{hour}:{minute:02}'] = [here, kind() if slot in here else None]
            if hour >= 20 or hour < 5: assert slot in here and not set(here) - {0, slot} and kind() == rec['species'], (hour, here, kind())
            else: assert slot not in here and set(here) - {0}, (hour, here)
        # a day Bakemon is the challenger: Bakemon by day, the spirit at night
        old = int(e.gs('pstat', str(CHALLENGER)).split('=')[1].split()[0]); e.gs('pstat', str(CHALLENGER), str(CH_BAKEMON))
        here = go(e, 12, 'challenger-day', out); result['challengerDay'] = [here, kind()]
        assert slot in here and kind() == BAKEMON, result['challengerDay']
        here = go(e, 22, 'challenger-night', out); result['challengerNight'] = [here, kind()]
        assert slot in here and kind() == rec['species'], result['challengerNight']
        e.gs('pstat', str(CHALLENGER), str(old))
        write()

        night = go(e, 22, 'night', out); result['night'] = night
        assert slot in night and kind() == rec['species'], (night, kind())
        e.gs('approach', str(slot)); e.wait(1); e.run('shot', str(out / 'spirit.png'))
        assert flag(e, MEDAL) == 0, 'the medal is there before the fight'
        if a.full_bag:      # every free slot holds something else (items 40 and on, one each)
            size = e.peek('INVENTORY+120', 'B')
            kinds = list(struct.unpack_from('<30h', e.raw('INVENTORY', 60, e.ram()), 0))
            for i in range(size):
                if kinds[i] == -1:
                    e.run('poke', hex(e.table['INVENTORY'] + 2 * i), struct.pack('<h', 40 + i).hex())
                    e.run('poke', hex(e.table['INVENTORY'] + 60 + i), '01')
            kinds = struct.unpack_from('<30h', e.raw('INVENTORY', 60, e.ram()), 0)
            assert -1 not in kinds[:size], kinds     # (a chip the bag already holds stacks: the test partner's best stat is not one)
        bits0, chips0 = purse(e)
        assert talk(e, slot, out, 'talk', lambda: e.peek('GAME_STATE', 'H') == 1, shots=6), 'the talk started no battle'
        result['fromHpBattle'] = e.peek(f'MOD_BATTLE+{2 * FROM_HP}', 'h')
        e.run('shot', str(out / 'battle-start.png'))
        result['enemies'] = e.peek('ENEMY_COUNT', 'h'); assert result['enemies'] == 1, result['enemies']
        for _ in range(60):  # the battle's own start disarms it (modChallengeBattle)
            if int(e.gs('pstat', str(ARMED)).split('=')[1].split()[0]) == 0: break
            e.wait(.5)
        else: raise AssertionError('the battle never started')
        e.wait(3); got = fighter(e, pd); result['enemy'] = got; result['changes'] = e.peek('BTL_WE', 'b')
        e.run('shot', str(out / 'battle-form.png'))
        result['noBag'] = e.peek('MOD_CHALLENGE_NO_BAG', 'B'); assert result['noBag'] == 1, 'the fight has its bag'
        write()
        assert got['type'] == rec['species'], f"the spirit is not {rec['species']}: {got}"
        for k in ('hp', 'mp', 'off', 'def', 'speed', 'brain'): assert got[k] == rec[k], (k, got, rec)
        # its techniques: the ones the registration holds (animation ids 0x2e..0x3d), or the species' own when none of them deals damage
        mine = sorted(m for m in rec['moves'] if 0x2e <= m < 0x3e); result['techniques'] = [sorted(m for m in got['moves'] if m != 0xff), mine]
        assert result['techniques'][0], got
        if result['techniques'][0] != mine: result['movesNote'] = 'the species default techniques'
        # (fromHpBattle is read after the battle's setup, which lifts the late-step rule only while it places the enemy)
        e.wait(8); e.run('shot', str(out / 'battle-later.png'))

        deadline = time.monotonic() + 300
        while time.monotonic() < deadline and e.peek('GAME_STATE', 'H') == 1:
            e.run('poke', hex(pd + 0x4c), '0000'); e.wait(2)
        assert e.peek('GAME_STATE', 'H') != 1, 'the battle did not end'
        e.run('shot', str(out / 'won.png'))
        for n in range(40):
            ram = e.ram()
            if e.peek('IS_SCRIPT_PAUSED', 'i', ram) == 1 and e.peek('TAMER_STATE', 'b', ram) == 0: break
            if n < 7: e.run('shot', str(out / f'won-{n}.png'))
            e.press('CONFIRM', 6); e.wait(1.5)
        e.wait(2); e.run('shot', str(out / 'after.png'))
        e.run('save', str(out / 'rested.state'))
        ram = e.ram()
        result['after'] = dict(flag=flag(e, TRIGGER), fromHp=e.peek(f'MOD_BATTLE+{2 * FROM_HP}', 'h', ram),
                               present=sorted(present(e, ram)), type=e.peek(f'NPC_ENTITIES+{slot * NPC}', 'i', ram),
                               record=record(registrations(e, ram)[kept[0]])['mark'],
                               medal=flag(e, MEDAL), noBag=e.peek('MOD_CHALLENGE_NO_BAG', 'B', ram))
        # what the spirit leaves (arcs/challenges/bakemon.py): bits by the level it had, and chips of its highest stat
        bits1, chips1 = purse(e, ram)
        gained = [b - a for a, b in zip(chips0, chips1)]
        stats = [rec['off'], rec['def'], rec['brain'], rec['speed'], rec['hp'] // 10, rec['mp'] // 10]
        result['left'] = dict(bits=bits1 - bits0, chips=gained, stats=stats)
        write()
        count = sum(gained)
        if a.full_bag:      # no room: 1000 bits a chip on top of the level's bits
            more = bits1 - bits0
            assert count == 0 and any(LEFT[n] + 1000 * n <= more < LEFT[n] + 1000 * n + 1000 for n in (1, 2, 3)), result['left']
            count = None
        assert count is None or count in LEFT and LEFT[count] <= bits1 - bits0 < LEFT[count] + 1000 or count == 0 and bits1 - bits0 < 1000, result['left']
        assert not count or gained[stats.index(max(stats))] == count, result['left']
        if a.partner == 1 and not a.full_bag: assert count == 0 and bits1 - bits0 < 1000, result['left']       # a Baby leaves nothing
        assert result['after']['flag'] == 0 and result['after']['fromHp'] == normal, result['after']
        assert slot not in result['after']['present'], result['after']
        assert result['after']['medal'] == 1 and result['after']['noBag'] == 0, result['after']
        again = go(e, 23, 'night-after', out); result['nightAfter'] = again
        assert again == day, (again, day)
        book(e, out, result, regs1[kept[0]], rec)
        result['ok'] = True; write()
        print(json.dumps(result, indent=2))
    finally:
        write(); e.stop()


if __name__ == '__main__':
    main()
