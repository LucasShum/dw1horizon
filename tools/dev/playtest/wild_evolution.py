#!/usr/bin/env python3
"""Play real wild fights on an original-2-MB disc (or in the 8 MB mode, --ram8) and check the wild evolution
(battle_main.c weTick).

A controlled MetalEtemon partner (a Mega, so every wild Digimon is below it) fights the Factory's wild Digimon
(screen 153; screen 41's three for the three-enemy cases). Every fight is a wild fight as the field starts it: the
touched Digimon, the others joining as handleBattleStart decides, and the evolution on by itself (BTL_WE.on). The
harness:
  - sets the field as a touch leaves it (arrange()): the tamer beside the enemy, or several enemies in front of the
    tamer, with the joining chances (FLEE_CHANCES) at 100; the partner with Spinning Shot alone, at Offense 400
    (ranged());
  - sets the evolution chance in the loaded battle overlay (BTL_WILD_EVOLUTION: 100, or 0 for the control fights) so
    the roll is certain, instead of building a disc with other tables;
  - once, a calm tick after the start, lowers each enemy's HP to 45 % so the roll comes now (the control fights too, so
    they differ only in the chance);
  - for a flee, selects the Run command after the evolution (norow-flee: after the dropped roll, the same flight with
    nothing evolved); for a defeat, sets the partner's HP to 0 after it;
  - ceiling: the enemy's Speed at 999 and Brains at 1300 before the fight: Speed must evolve to the ceiling, not 1998,
    and Brains stay 1300; the partner's HP is kept full (the evolved enemy at that Speed would win);
  - full-3: every enemy drops its item, the partner comes out hurt and tired at 1 HP (an injury, 99 in 100) and its
    Brains cross 500 (a command learned), so the rewards fill the result box before the evolution's line;
  - noroom: as the rolls come, every free heap block is shrunk below the 0x4800 bytes the texture needs, so the probe
    finds no room: nothing may happen (no freeze, no change, no line); the blocks are put back once the roll is
    dropped; norow: the touched Digimon's row is taken out of BTL_WILD_EVOLVE: nothing may happen either;
  - control-2, control-3: two or three enemies and the chance at 0: the same fight without the evolution.
It checks: every enemy rolled, one enemy evolved (WE_EVOLVED) with every stat above its own, HP at hpPercent of the new
maximum and a technique of its own loaded; the freeze released (NO_AI_FLAG 0, FINISHING_ENTITY NULL); every enemy its
own species with its field stats again after the battle; (win) the bits against a control fight; the result box: at
most 13 rows, every row it counts typed, the evolution's three rows last and only while they fit. The result box is
photographed line by line (<case>-result-N.png), the evolution at the change and 1.5 s later.
With --cases heap it only reports the free heap at the ready point. --repeat N plays each case N times.
Every fight checks that malloc3's free list (every block and the free pointer) is the same after it as before.
Stalls (2026-12-06): with the fixture alone (Megaton Punch only, the tamer where the warp left it) the one-enemy fight
without quick battle start stalled in about 3 fights in 10, on a disc without the mid-battle change as on the new
disc: the partner walking for good after a wild Digimon that keeps away (moveRange 1, never in reach). The harness:
arrange() and ranged() leave none. A fight with several enemies can end with the field starting a new fight at once
(GAME_STATE 1, TAMER_STATE 6: another Digimon touches the tamer); the harness reports it as a failure.
"""
import argparse
import os
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from tools.dev.saves.releases import Emu
from tools.dev.playtest.birdramon_recruitment import field_card, free_heap
from tools.dev.playtest.damage_curve_battles import arm_call, fixture
from tools.langpatch import elf_symbols

FIGHTER = 360           # sizeof(FighterData)
ENTITY_IDS = 1644       # CombatData.player.entityIds
COMMAND = 1614          # CombatData.player.currentCommand[0] (1: Run); bufferedCommand[0] is 2 bytes on
EVOLVED = 2
SCREEN = 153


def install(e, case, chance, flee=False, name='', low=0):
    a = e.A
    has = e.has('BTL_WE')   # a disc without the wild evolution: the same fight, nothing of it read or set
    A = lambda n: a(n) if has else 0
    data = Path(e.exe).with_name('BTL_REL.BIN').read_bytes()
    words = struct.unpack_from('<8I', data, a('BTL_isBattleFinished') - a('btl_START'))
    loaded = ' and '.join(f'u32({a("BTL_isBattleFinished") + 4 * i})=={w}' for i, w in enumerate(words))
    e.run('lua', f"""
if WS then for _, b in ipairs(WS.bp) do b:remove() end end
WS={{bp={{}},events={{}},ticks=0,poked=false,lowered=false,held=0,minhp=32767,mark=0,low=false,evolved={{}},before={{}},after={{}},freeze=0,act=false,ended=false,box={{}},rows=0,flags={{}}}}
local HAS={1 if has else 0}
local NAME='{name}'
local LETHAL=NAME:sub(1,6)=='lethal'
local m=PCSX.getMemPtr()
local function u8(x) return tonumber(m[x-0x80000000]) end
local function u16(x) return u8(x)+256*u8(x+1) end
local function s16(x) local v=u16(x) if v>=32768 then v=v-65536 end return v end
local function u32(x) return u16(x)+65536*u16(x+2) end
local function w8(x,v) m[x-0x80000000]=v%256 end
local function w16(x,v) if v<0 then v=v+65536 end w8(x,v);w8(x+1,math.floor(v/256)) end
local function event(s) WS.events[#WS.events+1]=s end
local function stats(ent) if ent<0x80000000 or ent>=0x80200000 then return {{0,0,0,0,0,0}} end return {{s16(ent+0x38),s16(ent+0x3a),s16(ent+0x3c),s16(ent+0x3e),s16(ent+0x48),s16(ent+0x4c)}} end
local function enemy(c,i) return u32({a('ENTITY_TABLE')}+4*u8(c+{ENTITY_IDS}+i)) end
for _,fn in ipairs({{ {{'readFile',{a('readFile')}}}, {{'readFileSectors',{a('readFileSectors')}}}, {{'readVHBFileSectors',{a('readVHBFileSectors')}}} }}) do   -- a read that waits for the disc (the hitch): when, in the fight
 WS.bp[#WS.bp+1]=PCSX.addBreakpoint(fn[2],'Exec',4,'sync-'..fn[1],function()
  if WS.ticks and WS.ticks>0 then event('sync read '..fn[1]..' at tick '..WS.ticks..' active '..u8({A('BTL_WE')}+3)) end
 end)
end
WS.bp[#WS.bp+1]=PCSX.addBreakpoint({a('BTL_isBattleFinished')},'Exec',4,'wild-evolution',function()
 if not ({loaded}) then return end
 local c=u32({a('COMBAT_DATA_PTR')})
 if c<0x80000000 then return end
 local we={A('BTL_WE')}
 local n=u16({a('ENEMY_COUNT')})
 WS.ticks=WS.ticks+1;WS.count=n
 WS.aura=WS.aura or {{-1,-1}}
 for k=0,1 do local x={a('BTL_FINISHER_AURAS')}+8*k;local fr=s16(x)   -- the finisher aura's two slots: whose, how long
  if (fr>=0)~=(WS.aura[k+1]>=0) then local ent=u32(x+4);local who=(ent=={a('PARTNER_ENTITY')}) and 'partner' or 'other'
   for i=1,n do if ent==enemy(c,i) then who='enemy '..i end end
   event('aura '..k..(fr>=0 and ' on ' or ' off ')..who..' duration '..s16(x+2)..' at tick '..WS.ticks..' active '..u8(we+3)) end
  WS.aura[k+1]=fr
 end
 if not WS.poked then
  WS.poked=true
  if HAS==1 then
   WS.on=u8(we)
   w16({A('BTL_WILD_EVOLUTION')}+0,{chance});w16({A('BTL_WILD_EVOLUTION')}+2,{chance})
   -- the low-HP battle roll (lowHpBattleChance, slot 11) at {low}, rolled again on the next tick (the first one can be past)
   w16({A('BTL_WILD_EVOLUTION')}+22,{low});w8(we+14,0);w8(we+15,0)
   if NAME=='lowhp-weak' then w16({a('INITIAL_COMBAT_STATS')},0);event('partner strength 0') end   -- far below any enemy's
   if LETHAL then w16({A('BTL_WILD_EVOLUTION')}+6,1) end   -- roll.hpPercent 1: the roll only at 1 % HP or less, so the killing hit brings it
   if '{case}'=='norow' or NAME=='lethal-norow' then   -- the touched Digimon's row out of the table: it has no target
    local t=u32(enemy(c,1))
    for k=0,{224 - 1} do local r={A('BTL_WILD_EVOLVE')}+6*k if s16(r)==t then w16(r,32766);event('row of '..t..' removed') end end
   end
   for _,x in ipairs({{{os.environ.get('WE_ROW', '')}}}) do   -- WE_ROW=from,to,...: another target for a row (trying a target)
    if _%2==1 then local f=x;local t=({{{os.environ.get('WE_ROW', '')}}})[_+1]
     for k=0,{224 - 1} do local r={A('BTL_WILD_EVOLVE')}+6*k if s16(r)==f then w16(r+2,t);w16(r+4,t);event('row of '..f..' set to '..t) end end end
   end
  end
  for i=1,n do WS.before[i]=stats(enemy(c,i));WS.types=(WS.types or '')..u32(enemy(c,i))..' ' end
  event('start on='..WS.on..' enemies='..n)
 end
 if HAS==0 then return end
 if u8(we+3)~=0 then WS.freeze=WS.freeze+1 end
 if not WS.lowered and WS.ticks>30 and u32({a('NO_AI_FLAG')})==0 and u8({a('MOD_BATTLE_LOADING')})==0 then
  WS.lowered=true
  if LETHAL then   -- 6 % HP, above that 1 %: a Spinning Shot (some 150-220 on Guardromon) kills, and the roll comes with it
   for i=1,n do local ent=enemy(c,i);w16(ent+0x4c,math.floor(s16(ent+0x48)*6/100)) end
   event('enemies at 6 % at tick '..WS.ticks)
  else
   for i=1,n do local ent=enemy(c,i);if ent>=0x80000000 and ent<0x80200000 then local hp=s16(ent+0x48);w16(ent+0x4c,math.floor(hp*45/100)) end end
   event('enemies at 45 % at tick '..WS.ticks)
  end
 end
 -- the target loads ahead, in the first ticks of the fight (weAhead): the heap is shrunk from tick 1, before the load
 if ('{case}'=='noroom' or NAME=='lethal-noroom') and not WS.shrunkOnce and WS.ticks>=1 then
  WS.shrunkOnce=true   -- every free block below the 0x4800 bytes the texture needs: the probe finds no room
  WS.shrunk={{}};local f=u32({a('_freep')});local b=u32(f)
  for k=1,256 do if u32(b+4)>0x8ff then WS.shrunk[#WS.shrunk+1]={{b,u32(b+4)}};w16(b+4,0x8ff);w16(b+6,0) end if b==f then break end b=u32(b) end
  event('heap shrunk '..#WS.shrunk)
 end
 local settled=n>0   -- every enemy rolled and none waiting
 for i=1,n do if u8(we+10+i)%2==0 or u8(we+10+i)%8>=4 then settled=false end end
 if WS.shrunk and settled then
  for _,x in ipairs(WS.shrunk) do if u32(x[1]+4)==0x8ff then w16(x[1]+4,x[2]%65536);w16(x[1]+6,math.floor(x[2]/65536)) end end
  WS.shrunk=nil;event('heap restored')
 end
 for i=1,n do
  if WS.flags[i]~=u8(we+10+i) then
   local room=''
   if WS.flags[i]~=nil and WS.flags[i]%8>=4 and u8(we+10+i)%8<4 and s16(enemy(c,i)+0x4c)>0 and u8(we+3)==0 then   -- the roll dropped: why
    local efe=0 for k=0,15 do if s16({a('EFE_LOADED_MOVE_DATA')}+2*k)==-1 then efe=efe+1 end end
    local f=u32({a('_freep')});local b=u32(f);local big=0
    for k=1,256 do if u32(b+4)>big then big=u32(b+4) end if b==f then break end b=u32(b) end
    local nm={{}} for k=0,4 do local x={a('NPC_MODELS')}+28*k;nm[#nm+1]=s16(x+24)..'/'..u32(x)..'/'..u32({a('NPC_MODEL_TAKEN')}+4*k) end
    local uf,ut=0,0 for k=0,15 do if u32({a('UNKNOWN_MODEL')}+28*k)==0 then uf=uf+1 end if u32({a('UNKNOWN_MODEL_TAKEN')}+4*k)==0 then ut=ut+1 end end
    room=' dropped: npc models (type/uses/taken) '..table.concat(nm,' ')..' unknown models free '..uf..' untaken '..ut..' efe pointer '..string.format('%x',u32({a('EFE_HEAP_POINTER')}))..' efe free '..efe..' efe used '..(u32({a('EFE_HEAP_POINTER')})-u32({a('EFE_HEAP_BASE')}))..' largest '..(8*big)
   end
   WS.flags[i]=u8(we+10+i);if WS.flags[i]%16>=8 then WS.low=true end
   event('enemy '..i..' flags '..WS.flags[i]..' at tick '..WS.ticks..' hp '..s16(enemy(c,i)+0x4c)..' pct '..math.floor((s16(enemy(c,i)+0x4c)-s16(c+{FIGHTER}*i+46))*100/s16(enemy(c,i)+0x48))..room)
  end
 end
 if u8(we+14)~=0 and WS.mark==0 then WS.mark=u8(we+14);event('marked '..WS.mark..' at tick '..WS.ticks) end
 if NAME=='lowhp-hurt' then local p={a('PARTNER_ENTITY')};w16(p+0x4c,math.floor(s16(p+0x48)/4)) end   -- the partner under partnerHpPercent
 for i=1,n do
  if s16(we+18+2*i)>WS.held then WS.held=s16(we+18+2*i) end
  if WS.evolved[i]==nil and s16(enemy(c,i)+0x4c)<WS.minhp and WS.lowered then WS.minhp=s16(enemy(c,i)+0x4c) end
 end
 for i=1,n do
  if WS.evolved[i]==nil and u8(we+10+i)%4>=2 then
   WS.evolved[i]=WS.ticks;WS.after[i]=stats(enemy(c,i))
   WS.changed=(WS.changed or '')..i..'='..u32(enemy(c,i))..':evolved '
   local o={{}} for k=0,3 do o[#o+1]=u8(enemy(c,i)+0x44+k) end WS.moves=table.concat(o,',')
   event('enemy '..i..' evolved at tick '..WS.ticks)
  end
 end
 for i,at in pairs(WS.evolved) do   -- the evolved enemy after the change: its clip and its fighter state, every 30 ticks
  if (WS.ticks-at)%30==0 then local ent=enemy(c,i);local f=c+{FIGHTER}*i
   event('evolved '..i..' t+'..(WS.ticks-at)..' anim '..u8(ent+46)..' frame '..s16(ent+28)..'/'..s16(ent+30)..' animFlag '..u8(ent+48)..' flags '..u16(f+52)..' invuln '..s16(f+38)..' hp '..s16(ent+0x4c)) end
 end
 WS.started=u8(we+2)
 if next(WS.evolved)~=nil and u8(we+3)==0 and WS.released==nil then WS.released=u32({a('NO_AI_FLAG')})..','..u32({a('FINISHING_ENTITY')}) end
 local done=next(WS.evolved)~=nil and u8(we+3)==0
 if '{case}'=='noroom' or '{case}'=='norow' then done=settled and WS.shrunk==nil end
 if done and not WS.act then
  WS.act=true
  if {'true' if flee else 'false'} then w8(c+{COMMAND},1);w8(c+{COMMAND}+2,1);event('run selected') end
  if '{case}'=='lose' then w16({a('PARTNER_ENTITY')}+0x4c,0);event('partner at 0 HP') end
 end
 if '{case}'=='ceiling' then w16({a('PARTNER_ENTITY')}+0x4c,s16({a('PARTNER_ENTITY')}+0x48)) end   -- a Speed-1200 Champion would win
 if WS.act and {'true' if flee else 'false'} then w8(c+{COMMAND},1);w8(c+{COMMAND}+2,1) end
end)
WS.bp[#WS.bp+1]=PCSX.addBreakpoint({a('BTL_deinitializeCombat')},'Exec',4,'wild-evolution-end',function()
 WS.ended=true;event('teardown')
 local o={{}} for k=2,4 do local x=u32({a('ENTITY_TABLE')}+4*k) if x>=0x80000000 and x<0x80200000 then o[#o+1]=k..':'..u32(x)..' map '..u8(x+52)..' screen '..u8(x+53) end end
 event('npcs '..table.concat(o,', '))
end)
WS.bp[#WS.bp+1]=PCSX.addBreakpoint({a('stopBGM')},'Exec',4,'wild-evolution-npcs',function()   -- after the enemies left the map or not
 if not WS.ended or WS.npcs2 then return end
 WS.npcs2=true
 local o={{}} for k=2,4 do local x=u32({a('ENTITY_TABLE')}+4*k) if x>=0x80000000 and x<0x80200000 then o[#o+1]=k..':'..u32(x)..' map '..u8(x+52)..' screen '..u8(x+53) end end
 event('npcs after '..table.concat(o,', '))
end)
-- the result box (main exe): the line count as each kind of line is added, and the rows it typed
local lines={a('BATTLE_END_BOX_LINE_COUNT')}
for _,f in ipairs({{{{'drop',{a('BTL_appendItemDroppedText')}}},{{'injury',{a('BTL_appendInjuredText')}}},{{'command',{a('BTL_appendCommandLearnedText')}}},
                   {{'mp',{a('BTL_appendMPBonusText')}}},{{'evolve',{A('BTL_appendWildEvolveText') if has else a('BTL_appendMPBonusText')}}},{{'shown',{a('createPostBattleStatsBox')}}}}}) do
 WS.bp[#WS.bp+1]=PCSX.addBreakpoint(f[2],'Exec',4,'we-box-'..f[1],function()
  if WS.ticks==0 then return end
  WS.box[#WS.box+1]=f[1]..'='..s16(lines)
  if '{case}'=='full' and f[1]=='command' then   -- a command learned: Brains 499 + 1
   w16({a('INITIAL_COMBAT_STATS')}+10,499);w16({a('STATS_GAINS')}+10,1)
  end
 end)
end
WS.bp[#WS.bp+1]=PCSX.addBreakpoint({a('setFleeBubble')},'Exec',4,'we-join',function()
 local r=PCSX.getRegisters().GPR.n;local ent=u32({a('ENTITY_TABLE')}+4*r.a0)
 WS.joins=(WS.joins or '')..r.a0..(r.a1==0 and '+' or '-')..'('..u8(ent+0x34)..u8(ent+0x35)..') '
end)
WS.bp[#WS.bp+1]=PCSX.addBreakpoint({a('handleBattleEndBox')},'Exec',4,'we-box-open',function()
 if WS.ticks==0 or '{case}'~='full' then return end
 -- an injury: hurt, tired out and at 1 HP, so its roll (tiredness - HP %) is 99 in 100
 w16({a('PARTNER_PARA')}+34,100);w8({a('PARTNER_PARA')},u8({a('PARTNER_PARA')})%32+math.floor(u8({a('PARTNER_PARA')})/64)*64)
 w8({a('HAS_TAKEN_DAMAGE')},1);w16({a('PARTNER_ENTITY')}+0x4c,1)
end)
WS.bp[#WS.bp+1]=PCSX.addBreakpoint({a('BTL_isEndBoxTextFinished')},'Exec',4,'we-box-rows',function()
 local r=s16({a('BATTLE_END_ROWS_DRAWN')});if r>WS.rows then WS.rows=r end
end)
return 'installed'
""")


def lua_table(e, expr):
    text = e.run('lua', f"local t={expr} local o={{}} for i=1,4 do if t[i] then o[#o+1]=i..':'..table.concat(t[i],',') end end return table.concat(o,';')").strip()
    return {int(k): list(map(int, v.split(','))) for k, v in (part.split(':') for part in text.split(';') if part)}


def report(e):
    def value(code):
        return e.run('lua', f'return tostring({code})').strip()
    return dict(joins=value('WS.joins'), box=value("table.concat(WS.box,' ')").split(), rows=int(value('WS.rows')), on=value('WS.on'), changed=value('WS.changed'), moves=value('WS.moves'), count=value('WS.count'), types=value('WS.types'), freeze_ticks=int(value('WS.freeze')),
                released=value('WS.released'), ended=value('WS.ended') == 'true', started=value('WS.started'),
                held=int(value('WS.held')), minhp=int(value('WS.minhp')), mark=int(value('WS.mark')), low=value('WS.low') == 'true',
                evolved_at={int(k): int(v) for k, v in (p.split('=') for p in value(
                    "(function() local o={} for i=1,4 do if WS.evolved[i] then o[#o+1]=i..'='..WS.evolved[i] end end return table.concat(o,' ') end)()").split() if p)},
                before=lua_table(e, 'WS.before'), after=lua_table(e, 'WS.after'),
                events=e.run('lua', "return table.concat(WS.events,'|')").strip().split('|'))


def place(e, ram, entity, x, y, z):
    """Moves a field Digimon or the tamer (its location and its model's position, as fixture() moves the partner)."""
    pd = struct.unpack_from('<I', ram, entity - 0x80000000 + 4)[0]
    e.run('poke', hex(pd + 0x78), struct.pack('<3i', x, y, z).hex())
    e.run('poke', hex(entity + 0x10), struct.pack('<3i', x << 15, y << 15, z << 15).hex())


def arrange(e, count):
    """The field as a touch starts the fight, before fixture() brings the partner beside the touched Digimon. The
    harness used to leave the tamer where the warp left it, and the partner, which walks back to the tamer, then began
    the fight up to 1500 units from the enemy. One enemy: the tamer beside it. Several: they come to the tamer, where
    the camera looks (the camera does not follow a moved tamer at once, and a Digimon off the screen does not join),
    and the fight's joining chances (FLEE_CHANCES) are 100."""
    ram = e.ram()
    t = e.A('TAMER_ENTITY')
    x, y, z = struct.unpack_from('<3i', ram, struct.unpack_from('<I', ram, t - 0x80000000 + 4)[0] - 0x80000000 + 0x78)
    npcs = [e.peek(f'ENTITY_TABLE+{4 * (2 + k)}', 'I', ram) for k in range(count)]
    e.run('pause')
    try:
        if count == 1:
            nx, ny, nz = struct.unpack_from('<3i', ram, struct.unpack_from('<I', ram, npcs[0] - 0x80000000 + 4)[0] - 0x80000000 + 0x78)
            place(e, ram, t, nx + 450, ny, nz + 200)
        else:
            for k, npc in enumerate(npcs):
                place(e, ram, npc, x + (0, -300, 300)[k], y, z + (450, 350, 350)[k])
    finally:
        e.run('resume')
    if count > 1:
        e.poke('FLEE_CHANCES', bytes([100] * 12))
    return npcs


def ranged(e):
    """Spinning Shot instead of the fixture's Megaton Punch, and Offense 400 instead of its 4000. With a melee technique
    the partner can walk after a wild Digimon that keeps away for good (moveRange 1, never in reach) and the fight never
    ends, with or without the wild evolution; and an evolution waits for a calm moment, which at 4000 (or 1000) the next
    shot did not leave before it took a wild Digimon at 45 %."""
    ram = e.ram()
    para = e.A('DIGIMON_DATA') - 0x80000000 + 65 * 52
    moves = list(ram[para + 35:para + 51])
    e.poke('PARTNER_ENTITY+0x44', bytes([0x2e + moves.index(9), 255, 255, 255]))
    e.poke('PARTNER_ENTITY+0x58', struct.pack('<4I', 1 << 9, 0, 0, 0))
    e.poke('PARTNER_ENTITY+0x38', struct.pack('<h', 400))


def fighter_state(e, ram, c, k):
    b = c + FIGHTER * k
    entity = e.peek(f'ENTITY_TABLE+{4 * ram[c + ENTITY_IDS + k]}', 'I', ram) - 0x80000000
    return (struct.unpack_from('<h', ram, b + 34) + struct.unpack_from('<3h', ram, b + 40) + struct.unpack_from('<hHbBB', ram, b + 50)
            + (ram[entity + 0x2e],))


def vram_check(e, exe, vram, ram):
    """each field model slot in use (NPC_MODELS): is its texture and palette in VRAM the species' own, as the disc has
    it? [(type, slot, differing texture words, of, palette same)]. The texture is ALLTIM.TIM's entry or DIGI.DAT's."""
    sys.path.insert(0, str(ROOT / 'tools'))
    import species
    build = Path(exe).parent.parent
    digi, _, rows = species.read_archive(build / 'DIGI.DAT')
    alltim = (build / 'ALLTIM.TIM').read_bytes()
    out = []
    for k in range(5):
        use, _, _, _, page, clut, ox, oy, mid, t = struct.unpack_from('<IIIIHHBBhh', ram, e.A('NPC_MODELS') - 0x80000000 + 28 * k)
        if not use or t < 0:
            continue
        r = rows[t]
        b = (alltim if r['texFile'] == 0 else digi)[r['texSector'] * 2048:(r['texSector'] + r['texSectors']) * 2048]
        o = 8
        if struct.unpack_from('<I', b, 4)[0] & 8:
            n, _, _, cw, ch = struct.unpack_from('<IHHHH', b, o); pal = b[o + 12:o + 12 + 2 * cw * ch]; o += n
        n, _, _, pw, ph = struct.unpack_from('<IHHHH', b, o); pix = b[o + 12:o + 12 + 2 * pw * ph]
        x, y, cx, cy = (page % 16) * 64 + ox, (page // 16) * 256 + oy, (clut & 0x3f) * 16, clut >> 6
        row = lambda x0, y0, w, j: vram[(y0 + j) * 2048 + 2 * x0:(y0 + j) * 2048 + 2 * (x0 + w)]
        diff = sum(a != c for j in range(ph) for a, c in zip(struct.iter_unpack('<H', row(x, y, pw, j)), struct.iter_unpack('<H', pix[2 * pw * j:2 * pw * (j + 1)])))
        out.append((t, k, diff, pw * ph, b''.join(row(cx, cy, cw, j) for j in range(ch)) == pal))
    return out


def voice_header(exe, t):
    """species t's sound bank header as VBALL.VHB has it (readVBALLSection's chunk), and the DIGI.DAT rows"""
    sys.path.insert(0, str(ROOT / 'tools'))
    import species, sound
    build = Path(exe).parent.parent
    _, _, rows = species.read_archive(build / 'DIGI.DAT')
    path = build / 'sound' / 'VBALL.VHB'
    _, ent = sound.VhbFile(str(path)).index()
    sec, n = ent[rows[t]['vball']]
    chunk = path.read_bytes()[sec * 2048:(sec + n) * 2048]
    w0, w1 = struct.unpack_from('<II', chunk)
    return chunk[w0 & ~3:w1], rows


def voices(e, exe, ram, pairs):
    """{enemy: (share of the target's voices, share of the old species', their VBALL ids)} for 'k=t:evolved' pairs: enemy
    k's bank header (bank 4 + k, VHB_HEADER_VBALL_k) against both species' headers, counted only where those two differ
    (libsnd rewrites part of a header it opens, and two banks share most of their layout)"""
    out = {}
    for x in pairs.split():
        if not x.endswith(':evolved'):
            continue
        k, t = (int(v) for v in x.split(':')[0].split('='))
        f = int(e.run('lua', 'return tostring(WS.types)').split()[k - 1])
        ht, rows = voice_header(exe, t)
        hf, _ = voice_header(exe, f)
        have = ram[e.A(f'VHB_HEADER_VBALL_{k}') - 0x80000000:][:max(len(ht), len(hf))]
        at = [j for j in range(min(len(ht), len(hf))) if ht[j] != hf[j]]
        share = lambda h: round(sum(have[j] == h[j] for j in at) / len(at), 3) if at else 1.0
        out[k] = (share(ht), share(hf), rows[t]['vball'], rows[f]['vball'])
    return out


def heap_blocks(e, ram8):
    """malloc3's free list as (address, bytes) in address order, and the free pointer: the same before and after a
    fight means the heap is exactly as it was (in the 8 MB mode the heap is above the low 2 MB: the whole RAM is read)"""
    ram = subprocess.run([sys.executable, str(ROOT / 'tools/dev/emulator.py'), 'ramdump'], env=e.env, capture_output=True,
                         check=True).stdout if ram8 else e.ram()
    freep = pointer = e.peek('_freep', 'I', ram[:0x200000])
    blocks = {}
    while pointer not in blocks:
        assert 0x80000000 <= pointer < 0x80000000 + len(ram)
        following, units = struct.unpack_from('<II', ram, pointer - 0x80000000)
        blocks[pointer] = units * 8
        assert len(blocks) < 4096
        pointer = following
    return dict(freep=freep, blocks=sorted(blocks.items()))


def run_case(e, a, case, base, out):
    name, quick, mode, count = case
    e.run('load', base); e.wait(1)
    screen = 41 if count > 2 else a.screen   # the Factory loads two Digimon; screen 41 has three
    assert e.warp(screen), 'warp failed'
    e.wait(2); npcs = arrange(e, count)
    fixture(e, close=True, enemy_slot=0); ranged(e)
    kind = name.split('-')[0]
    if kind == 'ceiling':   # the touched Digimon's Speed at the original's 999 and Brains at 1300, above any ceiling
        e.run('poke', hex(npcs[0] + 0x3c), struct.pack('<2h', 999, 1300).hex())
    if name == 'optoff':   # the WILD EVOLUTION row at OFF
        e.poke('MOD_OPT_WILD_EVO', struct.pack('<i', 0))
    level = None
    if name in ('lowhp-equal', 'lowhp-cap'):   # the partner's stage (its DIGIMON_DATA level) at the enemy's, or one below
        ram = e.ram()
        t = struct.unpack_from('<I', ram, npcs[0] - 0x80000000)[0]
        assert t < 180, t
        level = ram[e.A('DIGIMON_DATA') - 0x80000000 + 52 * t + 29] - (name == 'lowhp-cap')
        e.poke(f'DIGIMON_DATA+{52 * 65 + 29}', bytes([level]))
    e.poke('MOD_OPT_DIFFICULTY', struct.pack('<i', mode))
    e.poke('MOD_OPT_QUICK_BATTLE', struct.pack('<i', quick))
    ram = e.ram()
    try:
        heap = free_heap(e, ram)
    except AssertionError:   # 8 MB: the heap is above the 2 MB the harness reads
        heap = None
    if a.fast:   # battle speed x2 (R2), kept until the console resets
        e.poke('MOD_BATTLE_FAST', b'\x01')
    row = dict(case=name, partner_level=level, quick=quick, mode=mode, heap=heap, money_before=e.peek('MONEY', 'i', ram), expected=count,
               expect=a.expect, fast=a.fast, efe_no_room_before=e.peek('MOD_FPS_EFE_NO_ROOM', 'I', ram),
               ceiling=1200 if e.peek('MOD_OPT_NEW_DIGIMON', 'i', ram) else 999)
    if name == 'heap':
        return row
    blocks = heap_blocks(e, a.ram8)
    parts = name.split('-')
    kind = parts[1] if parts[0] == 'evolve' and len(parts) > 1 and not parts[1].isdigit() else parts[0]   # evolve-flee runs away
    if kind == 'full':   # every enemy drops its item
        for npc in npcs:
            t = struct.unpack_from('<I', ram, npc - 0x80000000)[0]
            d = e.A('DIGIMON_DATA') + t * 52
            item = ram[d - 0x80000000 + 33]
            e.run('poke', hex(d + 33), bytes([item if item != 255 else 0, 100]).hex())
    # the evolution certain, but in the control fights and the low-HP ones; the low-HP battle roll certain in the low-HP and
    # both fights, 0 in the others (its 10 % would make them random)
    chance = 0 if kind in ('control', 'lowhp') or name == 'lethal-0' else 100
    low = 100 if kind in ('lowhp', 'both') and name != 'lowhp-0' else 0
    install(e, kind, chance, flee=parts[-1] == 'flee', name=name, low=low)
    e.gs('pstat', '250', '0')   # a wild fight as the field starts it: the touched Digimon and whoever joins
    e.gs('trigger', '1', '0')
    entities = [e.peek(f'ENTITY_TABLE+{4 * (2 + k)}', 'I', ram) for k in range(3)]
    field = [list(struct.unpack_from('<4h', ram, p - 0x80000000 + 0x38)) + list(struct.unpack_from('<h', ram, p - 0x80000000 + 0x48))
             for p in entities if p >= 0x80000000]
    arm_call(e, 'startBattle', [2])
    start = time.monotonic(); seen = False; shot = False; boxed = False; trail = []; vram = None; voice_change = {}
    while time.monotonic() - start < a.seconds:
        ram = e.ram(); gs = e.peek('GAME_STATE', 'H', ram)
        seen = seen or gs == 1
        if gs == 1:
            c = e.peek('COMBAT_DATA_PTR', 'I', ram) - 0x80000000
            foe = e.peek(f'ENTITY_TABLE+{4 * ram[c + ENTITY_IDS + 1]}', 'I', ram) - 0x80000000
            trail.append((round(time.monotonic() - start), e.peek('PARTNER_ENTITY+0x4c', 'h', ram), struct.unpack_from('<h', ram, foe + 0x4c)[0],
                          ram[c + COMMAND], struct.unpack_from('<H', ram, c + 52)[0], struct.unpack_from('<H', ram, c + FIGHTER + 52)[0],
                          struct.unpack_from('<h', ram, c + FIGHTER + 46)[0]))
        if seen and a.frames and not shot and e.run('lua', 'return tostring(WS.freeze > 0)').strip() == 'true':
            for k in range(a.frames):   # the change frame by frame from the freeze: freeze, glow, pieces, reveal
                e.run('shot', str(out / f'{name}-frame-{k:02d}.png')); time.sleep(.2)
        if seen and not shot and e.run('lua', 'return tostring(next(WS.evolved) ~= nil)').strip() == 'true':
            e.run('shot', str(out / f'{name}-evolve.png')); shot = time.monotonic()
        elif shot and shot is not True and time.monotonic() > shot + 1.5:   # the new model or the aura after the reveal
            e.run('shot', str(out / f'{name}-reveal.png')); shot = True
            voice_change = voices(e, a.exe, e.ram(), e.run('lua', 'return tostring(WS.changed)'))
            if e.has('BTL_WE'):   # the voices' state: lateVoice, vrun, vstate (BTL_WE + 88..90), the queue
                _r = e.ram(); _w = e.A('BTL_WE') - 0x80000000; a_exe_map = a.exe + '.elf.map'
                _sz = int(next(l.split()[2] for l in open(a.exe + '.elf.map') if l.strip().startswith('.data.BTL_WE ')), 16)
                row['vdbg'] = _r[_w:_w + _sz].hex()
            if os.environ.get('WE_VRAM'):   # the VRAM and RAM after the change: the new model's texture and palette
                subprocess.run([sys.executable, str(ROOT / 'tools/dev/emulator.py'), 'vram', str(out / f'{name}-vram.bin')], env=e.env, check=True)
                (out / f'{name}-ram.bin').write_bytes(e.ram())
                vram = (vram_check(e, a.exe, (out / f'{name}-vram.bin').read_bytes(), (out / f'{name}-ram.bin').read_bytes()))
        if seen and gs == 0:
            break
        # the result box (GAME_STATE 2 after the fight; the battle's intro is GAME_STATE 2 too) types on its own: a picture
        # of each line
        if seen and gs == 2 and not boxed and e.run('lua', 'return tostring(WS.ticks > 60)').strip() == 'true':
            boxed = True
            for k in range(10):   # the box opens some 6 s later, then types a row a second
                e.wait(1.5); e.run('shot', str(out / f'{name}-result-{k}.png'))
        if gs != 1:
            if seen and e.peek('GAME_STATE', 'H', e.ram()) == 0: break   # the box closed meanwhile: a CONFIRM now would talk to a wild Digimon
            e.press('CONFIRM', 6)
        elif kind not in ('lose', 'flee') and parts[-1] != 'flee':
            e.press('CONFIRM', 3)
        e.wait(.4)
    else:
        ram = e.ram(); c = e.peek('COMBAT_DATA_PTR', 'I', ram) - 0x80000000
        we = e.A('BTL_WE') - 0x80000000 if e.has('BTL_WE') else 0
        regs = [e.run('lua', f'return string.format("%08x", PCSX.getRegisters().{r})').strip() for r in ('pc', 'GPR.n.ra')]
        raise AssertionError(f'{name}: the battle did not end: PC/RA {regs} {trail[::max(1, len(trail) // 15)]} {report(e)} BTL_WE={ram[we:we + 120].hex() if we else None} '
                             f'LOADING={e.peek("MOD_BATTLE_LOADING", "b", ram)} NO_AI={e.peek("NO_AI_FLAG", "i", ram)} FIN={e.peek("FINISHING_ENTITY", "I", ram):#x} '
                             f'fighters (flatTimer, cooldown, senile, hpBuffer, speedBuffer, flags, moveRange, target, anim, animId)='
                             f'{[fighter_state(e, ram, c, k) for k in range(1 + ram[e.A("ENEMY_COUNT") - 0x80000000])]}')
    for _ in range(30):   # first just wait: a CONFIRM next to a wild Digimon (screen 41's three) talks to it and starts another fight
        _r = e.ram()
        if e.peek('IS_SCRIPT_PAUSED', 'i', _r) == 1 and e.peek('TAMER_STATE', 'b', _r) == 0: break
        trail.append(f'wait {_}s GS {e.peek("GAME_STATE", "H", _r)} TS {e.peek("TAMER_STATE", "b", _r)} SP {e.peek("IS_SCRIPT_PAUSED", "i", _r)} scr {e.peek("CURRENT_SCREEN", "h", _r)}')
        e.wait(1)
    if not e.in_control():   # a CONFIRM pressed as the box closed can open the partner's menu in the field: close it
        for _ in range(3):
            e.press('CANCEL', 6); e.wait(.6)
            if e.in_control(): break
    if not e.in_control():
        ram = e.ram()
        state = {k: e.peek(k, f, ram) for k, f in (('GAME_STATE', 'H'), ('TAMER_STATE', 'b'), ('IS_SCRIPT_PAUSED', 'i'))}
        types = [(hex(p), struct.unpack_from('<I', ram, p - 0x80000000)[0]) for p in
                 (e.peek(f'ENTITY_TABLE+{4 * k}', 'I', ram) for k in range(2, 5)) if p >= 0x80000000]
        e.run('shot', str(out / f'{name}-nocontrol.png'))
        state['wait'] = [x for x in trail if str(x).startswith('wait')][::6]
        state['PC/RA/LOADING'] = [e.run('lua', f'return string.format("%08x", PCSX.getRegisters().{r})').strip() for r in ('pc', 'GPR.n.ra')] + [e.peek('MOD_BATTLE_LOADING', 'b', ram)]
        raise AssertionError(f'{name}: the field did not get control back: {state} entities {types} '
                             f'BTL_WE={ram[e.A("BTL_WE") - 0x80000000:e.A("BTL_WE") - 0x80000000 + 26].hex()} {report(e)}'[:1900])
    e.wait(3); e.run('shot', str(out / f'{name}-after.png'))   # the field after the fight, past a flight's fade-in: the old species back where it stood
    ram = e.ram()
    row.update(report(e), vram=vram, voice_change=voice_change, voice_after=voices(e, a.exe, ram, report(e)['changed'] or ''),
               money_after=e.peek('MONEY', 'i', ram),
               outcome=ram[e.A('SCRIPT_STATE') - 0x80000000 + 345 + 255])
    row['field_after'] = [list(struct.unpack_from('<4h', ram, p - 0x80000000 + 0x38)) + list(struct.unpack_from('<h', ram, p - 0x80000000 + 0x48))
                          for p in entities if p >= 0x80000000]
    row['field_before'] = field
    row['types_after'] = ' '.join(str(struct.unpack_from('<I', ram, p - 0x80000000)[0]) for p in entities if p >= 0x80000000)
    row['heap_same'] = heap_blocks(e, a.ram8) == blocks
    top = e.peek('_stack_addr', 'I', ram); bottom = (top - (e.peek('_stack_size', 'I', ram) << 10)) & ~0xF
    stack = ram[bottom - 0x80000000 + 16:top - 0x80000000]   # the deepest the stack has been since the saved state
    row['stack_used'] = len(stack) - next((k for k in range(0, len(stack), 4) if stack[k:k + 4] != bytes(4)), len(stack))
    row['efe_no_room'] = e.peek('MOD_FPS_EFE_NO_ROOM', 'I', ram) - row['efe_no_room_before']
    row['to_level'] = [ram[e.A('DIGIMON_DATA') - 0x80000000 + 52 * int(x.split('=')[1].split(':')[0]) + 29]
                       for x in (row.get('changed') or '').split() if x.endswith(':evolved') and int(x.split('=')[1].split(':')[0]) < 180]
    return row


def check(row, rules):
    name = row['case']
    if name in ('heap',):
        return
    kind = name.split('-')[1] if name.startswith('evolve-') and not name.split('-')[1].isdigit() else name.split('-')[0]
    assert row['ended'], row
    assert row['heap_same'], row                              # the heap exactly as before the fight
    if 'types' in row:                                        # every fighter its own species again
        assert set(row['types'].split()) <= set(row['types_after'].split()), row
    evolved = {int(x.split('=')[0]) for x in (row.get('changed') or '').split() if x.endswith(':evolved')}
    assert int(row['count']) == row['expected'], row          # the others joined the fight as the field decides
    if row['on'] != 'nil':
        assert row['on'] == ('0' if name == 'optoff' else '1'), row   # a wild fight: the evolution is on by itself, unless the row is OFF
    box = [x.split('=') for x in row['box']]
    lines = {k: int(v) for k, v in box}
    if box:   # the result box: never past its 13 rows, every row typed, the evolution's three rows last, only if they fit
        assert lines['shown'] <= 13 and row['rows'] == lines['shown'], row
        if 'evolve' in lines and row['on'] == '1':
            rows = lines['evolve'] + (3 if evolved and lines['evolve'] + 3 <= 13 else 0)
            assert lines['shown'] == rows, row
    assert row['field_after'] == row['field_before'], (row['field_before'], row['field_after'])
    for k, (new, old, t, f) in row.get('voice_change', {}).items():   # the evolved enemy cries with the target's voices
        assert t == f or new > old, row
    for k, (new, old, t, f) in row.get('voice_after', {}).items():    # and its own ones are back after the fight
        assert t == f or old > new, row
    for x in row.get('events', []):   # no blocking disc read while an evolution plays (that was the hitch)
        assert not (x.startswith('sync read') and not x.endswith('active 0')), (x, row)
    if name.split('-')[-1] in ('flee', 'lose'):
        assert row['money_after'] == row['money_before'], row
        assert any(x in ' '.join(row['events']) for x in ('run selected', 'partner at 0 HP')), row
    else:
        assert row['money_after'] > row['money_before'], row
    nothing = (kind in ('control', 'noroom', 'norow', 'optoff') or name in ('lethal-0', 'lethal-norow', 'lethal-noroom', 'lowhp-0', 'lowhp-cap', 'lowhp-hurt')
               or row['on'] == 'nil' or row.get('expect') == 'none')
    if nothing:   # no evolution, no freeze, no line
        assert not evolved and row['freeze_ticks'] == 0 and row['started'] in ('0', 'nil'), row
        if kind == 'optoff':   # the row OFF: not even a roll
            assert all(int(e.split(' flags ')[1].split()[0]) == 0 for e in row['events'] if ' flags ' in e) and row['mark'] == 0, row
        if kind == 'lethal':   # the killing hit rolled, and killed at once: nothing held back
            rolled = [e for e in row['events'] if ' flags ' in e and int(e.split(' flags ')[1].split()[0]) % 2 == 1]
            assert 1 in {int(e.split()[1]) for e in rolled} and row['held'] == 0, row
        if name in ('lowhp-0', 'lowhp-cap'):   # no enemy marked (lowhp-cap: none at or below the partner's stage)
            assert row['mark'] == 0, row
        if name == 'lowhp-hurt':   # marked, but the partner under partnerHpPercent when its HP came down
            assert row['mark'] != 0 and not row['low'], row
        if kind in ('noroom', 'norow'):
            rolled = [e for e in row['events'] if ' flags ' in e and int(e.split(' flags ')[1].split()[0]) % 2 == 1]
            assert 1 in {int(e.split()[1]) for e in rolled}, row
        if kind == 'norow':
            assert any(e.startswith('row of ') for e in row['events']), row
        return
    n = int(row['count'])
    # every enemy rolled at 45 % in the same tick; one evolves (one a battle), when a calm moment comes
    rolled = [e for e in row['events'] if ' flags ' in e and int(e.split(' flags ')[1].split()[0]) % 2 == 1]
    assert {int(e.split()[1]) for e in rolled} == set(range(1, n + 1)), row
    assert row['started'] == '1' and len(evolved) == 1, row
    assert any(int(m) != 255 for m in row['moves'].split(',')), row   # a technique of its own, its effect loaded
    for i in evolved:
        b, s = row['before'][i], row['after'][i]
        assert abs(s[5] - s[4] * rules['hpPercent'] // 100) <= 1, (i, b, s)   # HP at hpPercent of its new maximum
        if kind == 'ceiling':   # Speed 999 up to the ceiling, not twice; Brains 1300, above it, kept
            assert b[2:4] == [999, 1300] and s[2:4] == [row['ceiling'], 1300], row
            assert all(s[k] > b[k] for k in (0, 1, 4)), (i, b, s)
            continue
        assert all(s[k] > b[k] for k in range(5)), (i, b, s)   # stronger than before
        assert all(s[k] <= max(row['ceiling'], b[k]) for k in range(4)), (i, b, s)   # under the enemy buff ceiling
    if kind == 'full':
        kinds = [k for k, _ in box]
        assert kinds.count('drop') == row['expected'] and 'injury' in kinds, row
        assert lines['mp'] - lines['command'] == 2, row                    # the command learned
        assert lines['evolve'] >= 2 * row['expected'] + 4, row
    assert row['released'] in ('0,0', '0,0.0'), row
    assert row['freeze_ticks'] >= 35 - 2, row
    if kind == 'lethal':   # the killing hit rolled: the enemy kept 1 HP, the rest held back, until the change
        assert row['held'] > 0 and row['minhp'] == 1, row
    if kind == 'lowhp':   # the marked enemy, at or below lowHpThreshold; lowhp-equal: one stage past the partner's
        low = [e for e in row['events'] if ' flags ' in e and int(e.split(' flags ')[1].split()[0]) & 8]
        assert row['mark'] in evolved and low and int(low[0].split(' pct ')[1].split()[0]) <= rules['lowHpThreshold'], row
        if name == 'lowhp-equal':
            assert row['to_level'] == [row['partner_level'] + 1], row


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('disc'); ap.add_argument('--exe', required=True)
    ap.add_argument('--card', default='tools/dev/saves/corpus/20261027-d2796814.mcd')
    ap.add_argument('--out', type=Path, default=Path('build/wild-evolution-proof'))
    ap.add_argument('--port', type=int, default=44411); ap.add_argument('--seconds', type=int, default=240)
    ap.add_argument('--cases', default='heap,control,evolve,evolve-quick,evolve-hard,evolve-easy,evolve-flee,evolve-lose,'
                                       'evolve-2,evolve-3,full-3,ceiling,noroom,norow,control-2')
    ap.add_argument('--repeat', type=int, default=1, help='play each case this many times (the stall counts)')
    ap.add_argument('--ram8', action='store_true', help='the 8 MB mode (the emulator\'s -8mb; the harness reads the low 2 MB)')
    ap.add_argument('--screen', type=int, default=SCREEN, help='the one- and two-enemy fights\' screen (48 OGRE03, '
                    '143 OGRE11, 15 TROP04: the tightest heaps)')
    ap.add_argument('--hour', type=int, default=10)
    ap.add_argument('--expect', choices=('evolve', 'none'), default='evolve',
                    help='evolve cases: what the screen\'s heap allows (wild_evolve.py heap)')
    ap.add_argument('--fast', action='store_true', help='battle speed x2')
    ap.add_argument('--frames', type=int, default=0, help='pictures of the change, one every 0.2 s from the freeze')
    a = ap.parse_args(); a.out = a.out.resolve(); a.out.mkdir(parents=True, exist_ok=True)
    rules = json.loads((ROOT / 'content/tables/battle-rules.json').read_text())['wildEvolution']
    table = {'heap': (0, 0, 1), 'control': (0, 0, 1), 'control-2': (1, 0, 2), 'control-3': (0, 2, 3),
             'evolve': (0, 0, 1), 'evolve-quick': (1, 0, 1), 'evolve-hard': (0, 2, 1), 'evolve-easy': (0, 1, 1),
             'evolve-flee': (0, 0, 1), 'evolve-lose': (0, 0, 1), 'evolve-2': (1, 0, 2), 'evolve-3': (0, 2, 3), 'full-3': (1, 0, 3),
             'ceiling': (0, 0, 1), 'noroom': (0, 0, 1), 'norow': (0, 0, 1), 'norow-flee': (0, 0, 1),
             'lethal': (0, 0, 1), 'lethal-0': (0, 0, 1), 'lethal-norow': (0, 0, 1), 'lethal-noroom': (0, 0, 1), 'optoff': (0, 0, 1),
             'lowhp': (0, 0, 1), 'lowhp-weak': (0, 0, 1), 'lowhp-equal': (0, 0, 1), 'lowhp-cap': (0, 0, 1), 'lowhp-0': (0, 0, 1),
             'lowhp-hurt': (0, 0, 1), 'both': (0, 0, 1), 'both-2': (1, 0, 2)}
    e = Emu(a.disc, a.exe, a.port, str(a.out / 'emu'))
    for n, (address, _, _) in elf_symbols(a.exe + '.elf').items(): e.table.setdefault(n, address)
    e.env['EMU_ARGS'] = '-interpreter -debugger' + (' -8mb' if a.ram8 else '')
    if a.ram8:
        e.ram = lambda: subprocess.run([sys.executable, str(ROOT / 'tools/dev/emulator.py'), 'ramdump'], env=e.env,
                                       capture_output=True, check=True).stdout[:0x200000]
    results = []
    try:
        e.start(field_card(a.card, str(a.out / 'test.mcd'), partner_type=65))
        assert e.continue_game() == 0, 'Continue failed'
        assert e.peek('MOD_OPT_WILD_EVO', 'i') == 1, 'a save from before the WILD EVOLUTION row: ON'
        e.gs('set', 'gametime_running=0', f'hour={a.hour}', 'minute=0')
        base = str(a.out / 'base.state'); e.run('save', base)
        assert len(e.ram()) == 0x200000
        for name in [n for n in a.cases.split(',') for _ in range(a.repeat)]:
            print('START', name, flush=True)
            row = None
            try:
                row = run_case(e, a, (name,) + table[name], base, a.out)
                check(row, rules)
                row['ok'] = True
            except AssertionError as error:
                row = row or dict(case=name)
                row.update(ok=False, error=str(error)[:300] + " ... " + str(error)[-2200:])
                (a.out / f'{name}-failure.txt').write_text(str(error))   # whole, the log above keeps head and tail
                try: e.run('shot', str(a.out / f'{name}-failure.png'))
                except Exception: pass
            results.append(row)
            print(json.dumps({**{k: v for k, v in row.items() if k not in ('events',)}, 'sync': [x[10:] for x in row.get('events', []) if x.startswith('sync read')]}), flush=True)
            (a.out / 'results.json').write_text(json.dumps(results, indent=1) + '\n')
    finally:
        e.stop()
    if a.repeat > 1:
        for name in a.cases.split(','):
            rs = [r for r in results if r['case'] == name]
            print(name, 'ended', sum(bool(r.get('ended')) for r in rs), 'of', len(rs), 'passed', sum(bool(r.get('ok')) for r in rs), flush=True)
    wins = {r['case']: r['money_after'] - r['money_before'] for r in results if r.get('ok') and r['case'] in ('control', 'evolve')}
    if len(wins) == 2:
        print('bits: control', wins['control'], 'evolved', wins['evolve'], flush=True)
    print('PASS' if all(r.get('ok') for r in results) else 'FAIL', flush=True)


if __name__ == '__main__':
    main()
