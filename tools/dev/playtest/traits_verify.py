#!/usr/bin/env python3
"""Emulator checks of four battle/raising traits that traits_battle.py cannot reach (docs/mods/traits.md):

  sharp    Sharp Eye (10): the crit threshold the real BTL_tickAttackHits compares the roll with, and forced rolls
  strike   First Strike (9): `struck` of BTL_TECH_RULES through the real BTL_tickAttackHits flow of a live fight
  steady   Steady (16): the flatten duration set by the real BTL_tickStatusEffects, off / on
  learn    Quick Learner (5): battleMoveLearning with the roll swept over 0..99, off / on

  python3 -m tools.dev.playtest.traits_verify sharp --out build/traits4-test --port 43102

The live-fight tools are Lua breakpoints (FLOW_LUA): randomLimit call sites inside BTL_tickAttackHits are told apart
by their return address (the hit roll and the crit roll both end in `slt v0, v0, s8`, s8 being the percent), and
their return value can be forced; BTL_getAttackTech's result can be replaced for the partner (Counter, finishers,
area techniques), which is a poked state and is reported as such.
"""
import argparse
import json
import struct
import sys
import time

from tools.dev.playtest.traits_common import *
from tools.dev.playtest.traits_battle import start_battle

FLOW_LUA = r'''
  if G then pcall(function() for _,b in ipairs(G.bps) do b:remove() end; if G.ls then G.ls:remove() end end) end
  G={bps={},log={},hitq={},critq={},crit={},hit=nil,dmgroll=nil,techov=nil,techn=0,mask=nil,struck=nil,
     side='?',nP=0,nE=0,hcP=0,keep=true,inject=nil,rearm=false}
  local m=PCSX.getMemPtr()
  local ET=@ET@ ; local TR=@TR@ ; local MT=@MT@
  local function u32(a) a=a&0x1fffff return m[a]+m[a+1]*256+m[a+2]*65536+m[a+3]*16777216 end
  local function u16(a) a=a&0x1fffff return m[a]+m[a+1]*256 end
  local function s16(a) local v=u16(a) if v>=32768 then v=v-65536 end return v end
  local function w16(a,v) a=a&0x1fffff v=v&0xffff m[a]=v&255 m[a+1]=v>>8 end
  local function w32(a,v) w16(a,v&0xffff) w16(a+2,(v>>16)&0xffff) end
  local function L(s) G.log[#G.log+1]=s end
  local function bp(addr,f) G.bps[#G.bps+1]=PCSX.addBreakpoint(addr,'Exec',4,'g',f) end
  local lo,hi=@TICK@,@TICKEND@
  local clo,chi=@CALC@,@CALCEND@
  local function side(e) if e==u32(ET+4) then return 'P' else return 'E' end end
  bp(@RL@,function()
    local r=PCSX.getRegisters(); local ra=r.GPR.n.ra; local g=r.GPR.n
    if ra>=lo and ra<hi then
      local kind=(ra==@HITRA@) and 'H' or ((ra==@CRITRA@) and 'C' or '?')
      local x=nil
      if kind=='H' then x=table.remove(G.hitq,1) or G.hit
      elseif kind=='C' then x=table.remove(G.critq,1) or G.crit[G.side] end
      L(string.format('%s side=%s thr=%d forced=%s struck=%02x',kind,G.side,g.s8,tostring(x),m[(TR+6)&0x1fffff]))
      if x then g.v0=x; r.pc=ra end
    elseif ra>=clo and ra<chi and G.dmgroll then
      local x=G.dmgroll; if g.a0<=x then x=g.a0-1 end
      g.v0=x; r.pc=ra
    end
  end)
  bp(@HC@,function() local g=PCSX.getRegisters().GPR.n
    if side(g.a0)=='P' then G.hcP=G.hcP+1 end
    L(string.format('HC att=%s def=%s tech=%x',side(g.a0),side(g.a1),g.a3&0xffff)) end)
  bp(@CALCF@,function() local g=PCSX.getRegisters().GPR.n
    if g.ra>=lo and g.ra<hi then
      G.side=side(g.a0)
      L(string.format('D att=%s def=%x tech=%x struck=%02x',G.side,g.a1,g.a2&0xffff,m[(TR+6)&0x1fffff]))
    end end)
  bp(@TH@,function() local v=m[(TR+6)&0x1fffff]; if v~=G.lastth then G.lastth=v; L(string.format('TH struck=%02x',v)) end
    if G.inject then
      -- poked state: copy a pending attack object of the partner onto the other enemy (an area technique's second victim)
      local AO=@AO@
      for k=0,15 do
        local o=AO+28*k
        if u32(o+24)==1 and u32(o+4)~=0xffffffff and u32(o)==G.inject[1] then
          for j=0,15 do
            local q=AO+28*j
            if u32(q+4)==0xffffffff then
              for b=0,27 do m[(q+b)&0x1fffff]=m[(o+b)&0x1fffff] end
              w32(q,G.inject[2]); w32(q+4,2); G.injected=(G.injected or 0)+1
              L(string.format('INJECT victim %d -> %d',G.inject[1],G.inject[2])); G.inject=nil
              return
            end
          end
        end
      end
    end end)
  bp(@ADD@,function()
    local r=PCSX.getRegisters(); local g=r.GPR.n; local sp=g.sp&0x1fffff
    local icon=m[sp+16]+m[sp+17]*256
    local dmg=g.a3; if dmg>=0x80000000 then dmg=dmg-0x100000000 end
    L(string.format('T vict=%d dmg=%d icon=%x struck=%02x',g.a1,dmg,icon,m[(TR+6)&0x1fffff]))
    if g.a1>0 then G.nP=G.nP+1; if G.rearm then G.struck=0 end else G.nE=G.nE+1 end
  end)
  bp(@GT@,function() local r=PCSX.getRegisters(); local g=r.GPR.n
    if g.ra>=lo and g.ra<hi then
      G.cur=u32(g.a0+24)
      if not G.retbp then
        G.retbp=PCSX.addBreakpoint(g.ra,'Exec',4,'gret',function()
          local r2=PCSX.getRegisters(); local g2=r2.GPR.n
          L(string.format('GT caster=%d tech=%x',G.cur,g2.v0&0xffff))
          if G.techov and G.cur==1 and G.techn>0 then
            G.techn=G.techn-1; L(string.format('OV tech %x -> %x',g2.v0&0xffff,G.techov)); g2.v0=G.techov
          end
        end)
        G.bps[#G.bps+1]=G.retbp
      end
    end end)
  G.ls=PCSX.Events.createEventListener('GPU::Vsync',function()
    if G.keep then
      for i=2,3 do local e=u32(ET+4*i); if e~=0 then w16(e+0x4c,9999) end end
      local p=u32(ET+4); if p~=0 then w16(p+0x4c,9999) end
    end
    if G.mask then w32(MT,G.mask) end
    if G.struck then m[(TR+6)&0x1fffff]=G.struck; G.struck=nil end
  end)
'''


def tpl(s, **kw):
    for k, v in kw.items():
        s = s.replace(f'@{k}@', str(v))
    return s


def lua_install(e):
    A = e.A
    e.run('pause')
    # the return addresses of the two randomLimit calls inside BTL_tickAttackHits are filled in by find_sites
    e.run('lua', tpl(FLOW_LUA, ET=A('ENTITY_TABLE'), TR=A('BTL_TECH_RULES'), MT=A('MOD_TRAITS'),
                     TICK=A('BTL_tickAttackHits'), TICKEND=A('BTL_tickFighterStates'), CALC=A('BTL_calculateHitChance'),
                     CALCEND=A('BTL_getAttackTech'), RL=A('randomLimit'), HC=A('BTL_calculateHitChance'),
                     CALCF=A('BTL_calculateDamage'), TH=A('BTL_tickAttackHits'), ADD=A('addEntityText'),
                     GT=A('BTL_getAttackTech'), AO=A('ATTACK_OBJECTS'), HITRA=SITES['hit'], CRITRA=SITES['crit']))
    e.run('resume')


# return addresses of the hit roll (`randomLimit(100) < hit`) and of the crit roll (modRollCrit) in this build; both
# are found from the build's own code below (check_sites) and not assumed
SITES = {'hit': 0x80063258, 'crit': 0x800632dc}


def check_sites(e):
    """The two sites must be `jal randomLimit; li a0,100` then `slt v0,v0,s8` (hit roll, crit roll after the call of
    BTL_calculateDamage); print the words so the report can show them."""
    ram = e.ram()
    rl = e.A('randomLimit')
    for name, ra in SITES.items():
        w = [struct.unpack_from('<I', ram, (ra - 8 + 4 * k) & 0x1fffff)[0] for k in range(3)]
        jal = (0x0c000000 | ((rl >> 2) & 0x3ffffff))
        assert w[0] == jal and (w[2] & 0xffff07ff) == 0x005e002a, (name, [hex(x) for x in w])
        print(f'site {name} {ra:#x}: jal randomLimit / {w[1]:08x} / {w[2]:08x} (slt vX, v0, s8)')


def lua(e, code):
    return e.run('lua', code)


def log(e):
    out = e.run('lua', 'return table.concat(G.log,"\\n")')
    return [x for x in out.split('\n') if x.strip()]


def setcfg(e, **kw):
    """Python value -> G.<k>: ints, None, dict (crit={'P':15}) or a list (queues)."""
    parts = []
    for k, v in kw.items():
        if isinstance(v, dict):
            v = '{' + ','.join(f"{a}={b}" for a, b in v.items()) + '}'
        elif isinstance(v, (list, tuple)):
            v = '{' + ','.join(str(x) for x in v) + '}'
        elif v is None:
            v = 'nil'
        elif isinstance(v, bool):
            v = 'true' if v else 'false'
        parts.append(f'G.{k}={v}')
    lua(e, '; '.join(parts))


def reset_log(e):
    lua(e, 'G.log={}; G.nP=0; G.nE=0; G.lastth=nil')


def wait_hits(e, nP, timeout=240, press=True):
    t0 = time.monotonic()
    last = 0
    while time.monotonic() - t0 < timeout:
        cur = int(lua(e, 'return G.nP').strip() or 0)
        if cur >= nP:
            return cur
        if press:
            e.press('CONFIRM', 8)
        time.sleep(.2)
    return int(lua(e, 'return G.nP').strip() or 0)


def open_battle(a):
    start_display()
    e = boot(a.disc, a.exe, a.port, a.out, species=5)
    start_battle(e)
    assert e.peek('GAME_STATE', 'B'), 'not in a battle'
    check_sites(e)
    lua_install(e)
    return e


def parse(lines):
    ev = []
    for l in lines:
        k, _, rest = l.partition(' ')
        d = dict(kv.split('=') for kv in rest.split() if '=' in kv)
        d['k'] = k
        ev.append(d)
    return ev


# ---------------------------------------------------------------- Sharp Eye
def sharp(a):
    e = open_battle(a)
    res = {}
    cases = [('off', 0), ('on', bit('sharp_eye'))]
    for label, mask in cases:
        for forced in (None, 9, 10, 19, 20, 0, 99):
            setcfg(e, mask=mask, crit={'P': forced, 'E': forced} if forced is not None else {}, hit=0, dmgroll=50)
            reset_log(e)
            n = wait_hits(e, 4 if forced is None else 3)
            ev = parse(log(e))
            print(f'--- Sharp Eye {label}, crit roll forced {forced}: {n} partner hits')
            rows = []
            cur = None
            for x in ev:
                if x['k'] == 'D':
                    cur = x
                if x['k'] == 'C':
                    rows.append(('C', x['side'], int(x['thr']), x['forced']))
                if x['k'] == 'T':
                    rows.append(('T', 'P' if int(x['vict']) > 0 else 'E', int(x['dmg']), int(x['icon'], 16) & 0x40 != 0))
            print(' ', rows[:40])
            res[(label, forced)] = rows
    e.stop()
    return res


# ---------------------------------------------------------------- First Strike
def partner_hits(lines):
    """[(tech, struck at the damage calculation, final damage, icon)] of the partner's hits in a log."""
    rows, d = [], None
    for x in parse(lines):
        if x['k'] == 'D':
            d = x
        if x['k'] == 'T' and int(x['vict']) > 0 and d is not None and d['att'] == 'P':
            rows.append((int(d['tech'], 16), int(d['struck'], 16), int(x['dmg']), int(x['icon'], 16)))
            d = None
    return rows


def strike(a):
    e = open_battle(a)
    fs = bit('first_strike')
    out = {}
    base = dict(hit=0, crit={'P': 99, 'E': 99}, dmgroll=50, techov=None, techn=0, inject=None)

    def phase(name, nP=None, hc=None, timeout=240, **cfg):
        c = dict(base)
        c.update(cfg)
        setcfg(e, **c)
        reset_log(e)
        lua(e, 'G.hcP=0')
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout:
            e.press('CONFIRM', 8)
            if nP is not None and int(lua(e, 'return G.nP').strip() or 0) >= nP:
                break
            if hc is not None and int(lua(e, 'return G.hcP').strip() or 0) >= hc:
                break
        lines = log(e)
        print(f'=== {name}: {len(lines)} events, partner hits {lua(e, "return G.nP").strip()}, partner attacks started {lua(e, "return G.hcP").strip()}')
        for l in lines:
            print('   ', l)
        print('    partner hits (tech, struck at calc, dmg, icon):', partner_hits(lines))
        out[name] = lines
        return lines

    phase('a_off', nP=4, mask=0, struck=0)
    phase('a_on', nP=5, mask=fs, struck=0)
    phase('b_miss_then_hit', hc=3, mask=fs, struck=0, hit=99)
    phase('b_after_misses', nP=3, mask=fs, hit=0)
    phase('c_counter', nP=2, mask=fs, struck=0, techov=0x2d, techn=2)
    phase('c_finisher_3a', nP=2, mask=fs, techov=0x3a, techn=2)
    phase('c_finisher_60', nP=2, mask=fs, techov=0x60, techn=2)
    phase('c_then_normal', nP=3, mask=fs)
    e.stop()
    return out


def strike_more(a):
    """First Strike: (b) forced misses do not spend it; (d) two hits of the partner in one tick (POKED: a copy of the
    partner's pending attack object is put on the partner itself, which is the only other fighter: the fight has one
    enemy), with a range 3 technique id substituted for the partner's attack."""
    e = open_battle(a)
    fs = bit('first_strike')
    base = dict(hit=0, crit={'P': 99, 'E': 99}, dmgroll=50, techov=None, techn=0, inject=None, rearm=False)

    def phase(name, nP=None, hc=None, inj=False, timeout=240, **cfg):
        c = dict(base)
        c.update(cfg)
        setcfg(e, **c)
        reset_log(e)
        lua(e, 'G.hcP=0; G.injected=0')
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout:
            e.press('CONFIRM', 8)
            if nP is not None and int(lua(e, 'return G.nP').strip() or 0) >= nP:
                break
            if hc is not None and int(lua(e, 'return G.hcP').strip() or 0) >= hc:
                break
            if inj and int(lua(e, 'return G.injected').strip() or 0) >= 1:
                time.sleep(3)
                break
        lines = log(e)
        print(f'=== {name}: {len(lines)} events, partner hits {lua(e, "return G.nP").strip()}, partner attacks started {lua(e, "return G.hcP").strip()}')
        for l in lines:
            print('   ', l)
        print('    partner hits (tech, struck at calc, dmg, icon):', partner_hits(lines))
        return lines

    # (b) every partner attack is forced to miss (roll 99, rolls under 100 percent); a hit that still lands (percent 100)
    # re-arms First Strike by a poke so the next attack starts from "unspent"
    lines = phase('b_miss', hc=6, mask=fs, struck=0, hit=99, rearm=True)
    ev = parse(lines)
    misses = 0
    for i, x in enumerate(ev):
        if x['k'] == 'H' and x['forced'] == '99' and int(x['thr']) < 100 and i and ev[i - 1]['k'] == 'HC' and ev[i - 1]['att'] == 'P':
            nxt = ev[i + 1] if i + 1 < len(ev) else {}
            if nxt.get('k') != 'D':
                misses += 1
    print('partner attacks that missed (HC att=P, roll 99 < percent < 100... no damage calculation after):', misses)
    phase('b_then_hit', nP=3, mask=fs, hit=0, rearm=False)
    # (d) area: two hits of the partner in one tick
    for name, mask in (('d_off', 0), ('d_on', fs)):
        phase(name, inj=True, mask=mask, struck=0, techov=3, techn=2, inject=[2, 1])
    e.stop()


# ---------------------------------------------------------------- Steady
def battle_only(a):
    start_display()
    e = boot(a.disc, a.exe, a.port, a.out, species=5)
    start_battle(e)
    assert e.peek('GAME_STATE', 'B'), 'not in a battle'
    return e


def fighters(e):
    ram = e.ram()
    cd = struct.unpack_from('<I', ram, e.A('COMBAT_DATA_PTR') & 0x1fffff)[0]
    sl = [r['v0'] for r in batch(e, 'BTL_getFighterSlot', [dict(args=[i]) for i in (1, 2, 3)])]
    return cd, sl


FIGHTER, FLAGS, FLAT = 360, 52, 34


def steady(a):
    e = battle_only(a)
    cd, sl = fighters(e)
    print('combat data', hex(cd), 'slots of entities 1,2,3', sl)
    fp, fe = cd + sl[0] * FIGHTER, cd + sl[1] * FIGHTER
    MT = e.A('MOD_TRAITS')
    pk = lambda mask: [(MT, struct.pack('<I', mask)), (fp + FLAGS, b'\0\0'), (fp + FLAT, struct.pack('<h', 1)),
                      (fe + FLAGS, b'\0\0'), (fe + FLAT, struct.pack('<h', 1))]
    res = {}
    for label, mask in (('off', 0), ('on', bit('steady'))):
        items = [dict(args=[], pokes=pk(mask), rand=X, reads=[(fp + FLAT, 2), (fe + FLAT, 2)]) for X in range(100)]
        r = batch(e, 'BTL_tickStatusEffects', items)
        res[label] = [(struct.unpack('<h', x['reads'][0])[0], struct.unpack('<h', x['reads'][1])[0]) for x in r]
    for label in res:
        part = [x[0] for x in res[label]]
        enem = [x[1] for x in res[label]]
        print(label, 'partner flatten timer set, X=0..99: min', min(part), 'max', max(part), 'sum', sum(part),
              '| enemy min', min(enem), 'max', max(enem), 'sum', sum(enem))
        print('  first 12 partner', part[:12], 'enemy', enem[:12])
    ok = all(on[0] == off[0] // 2 and on[1] == off[1] for off, on in zip(res['off'], res['on']))
    print('partner on == off // 2 for every X, enemy on == off for every X:', ok)
    e.stop()


# ---------------------------------------------------------------- Quick Learner
def learn(a):
    e = battle_only(a)
    cd, sl = fighters(e)
    used = cd + 1440 + 213
    ram = e.ram()
    print('usedMoves bytes now', ram[used & 0x1fffff:(used & 0x1fffff) + 12].hex())
    pre = tpl("""
      if CB_L then CB_L:remove(); CB_T:remove() end
      LN={n=0,last=-1}
      CB_L=PCSX.addBreakpoint(@LM@,'Exec',4,'ln-learn',function() local r=PCSX.getRegisters(); LN.n=LN.n+1; LN.last=r.GPR.n.a0; r.pc=r.GPR.n.ra end)
      CB_T=PCSX.addBreakpoint(@TX@,'Exec',4,'ln-text',function() local r=PCSX.getRegisters(); r.pc=r.GPR.n.ra end)
    """, LM=e.A('learnMove'), TX=e.A('BTL_appendMoveLearnedText'))
    MT = e.A('MOD_TRAITS')

    MLC = e.A('MOVE_LEARN_CHANCES')

    def sweep(move, mask, xs=range(100), table=None):
        pk = [(MT, struct.pack('<I', mask)), (used, bytes([move, 0xff]))]
        if table is not None:
            pk.append((MLC, bytes([table]) * (98 * 3)))  # POKED: every chance of the table
        items = [dict(args=[], pokes=pk, rand=X) for X in xs]
        r = batch(e, 'battleMoveLearning', items, pre=pre, extra='LN.n')
        return [int(x['extra']) for x in r]

    # candidates: moves the partner could learn (rand 0 learns any with a chance above 0)
    cands = []
    for mv in ([a.move] if a.move is not None else range(0x2e, 0x80)):
        c = sweep(mv, bit('quick_learner'), [0])  # chance 0 + 15 > 0: also the moves whose own chance is 0
        if c[0] > 0:
            cands.append(mv)
    print('learnable candidates (not owned, special matches, in the species list):', [hex(x) for x in cands])
    q = bit('quick_learner')
    for mv in cands[:8]:
        res = {}
        for label, mask in (('off', 0), ('on', q)):
            c = sweep(mv, mask)
            # c is cumulative: learnMove calls up to each item; the roll X learned when the counter rose
            learned = [1 if c[0] > 0 else 0] + [1 if c[i] > c[i - 1] else 0 for i in range(1, len(c))]
            res[label] = learned
        off, on = res['off'], res['on']
        print(f'move {mv:#x} (the table as the game has it): learned for X in 0..99 off {sum(off)} on {sum(on)}  (X where learned off: <{max([i for i, v in enumerate(off) if v], default=-1) + 1}, on: <{max([i for i, v in enumerate(on) if v], default=-1) + 1})')
    print('--- poked table: every MOVE_LEARN_CHANCES entry set to v, move', hex(cands[0]) if cands else None)
    for v in (0, 50, 84, 85, 86, 100):
        res = {}
        for label, mask in (('off', 0), ('on', q)):
            c = sweep(cands[0], mask, table=v)
            res[label] = sum([1 if c[0] > 0 else 0] + [1 if c[i] > c[i - 1] else 0 for i in range(1, len(c))])
        print(f'table value {v}: rolls X in 0..99 that learn: off {res["off"]} on {res["on"]}')
    e.stop()


def probe(a):
    e = battle_only(a)
    ram = e.ram()
    print('ENEMY_COUNT', e.peek('ENEMY_COUNT', 'i', ram) if True else '', 'entity table',
          [hex(x) for x in struct.unpack_from('<8I', ram, e.A('ENTITY_TABLE') & 0x1fffff)])
    cd = struct.unpack_from('<I', ram, e.A('COMBAT_DATA_PTR') & 0x1fffff)[0]
    print('entityIds', ram[(cd + 1440 + 0x5c) & 0x1fffff:(cd + 1440 + 0x5c) & 0x1fffff + 4].hex() if False else '')
    e.stop()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('what')
    ap.add_argument('--disc', default='build/traits.cue')
    ap.add_argument('--exe', default='build/traits/exe/SLUS_010.32')
    ap.add_argument('--out', default='build/traits4-test')
    ap.add_argument('--port', type=int, default=43102)
    ap.add_argument('--move', type=lambda x: int(x, 0), default=None)
    a = ap.parse_args()
    {'sharp': sharp, 'strike': strike, 'steady': steady, 'strike_more': strike_more, 'probe': probe, 'learn': learn}[a.what](a)


if __name__ == '__main__':
    main()
