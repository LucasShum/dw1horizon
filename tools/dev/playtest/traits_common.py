"""Shared harness of the traits_*.py playtests (docs/mods/traits.md): boot a native partner on a 2 MB emulator, switch
trait bits with MOD_TRAITS, call game functions at a frame boundary and read the partner's care values.

A script can start its own emulator (boot) or attach to one that is already running on a port (attach), which makes
exploring cheap: the boot takes about a minute.
"""
import os
from pathlib import Path
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT), str(ROOT / 'tools')]
from tools.dev.playtest.food_sickness import emulator
from tools.dev.playtest.load_camera import card_fixture
from tools.dev.playtest.training_evolution import call as _call

# PartnerPara fields by name (int16 each, game_state.py names them partner.para.<name>)
TRAITS = {n: i for i, n in enumerate((
    '', 'light_eater', 'tireless', 'hardy', 'night_owl', 'quick_learner', 'tidy', 'cheerful', 'guts', 'first_strike',
    'sharp_eye', 'afflicter', 'brawler', 'marksman', 'sweeper', 'thick_hide', 'steady', 'pure', 'frugal', 'nimble'))}
ALL = 0xFFFFE


def bit(*names):
    return sum(1 << TRAITS[n] for n in names)


def start_display():
    if not os.environ.get('DISPLAY'):
        os.environ['DISPLAY'] = ':298'
        return subprocess.Popen(['Xvfb', ':298', '-screen', '0', '1024x768x24', '-nolisten', 'tcp'],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def make(disc, exe, port, out):
    return emulator(str(Path(disc).resolve()), str(Path(exe).resolve()), port, Path(out).resolve())


def boot(disc, exe, port, out, species=3, quick=1, language=0, screen=168):
    """A running emulator with the Continue of a card whose partner is native `species`, in control on the field."""
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    e = make(disc, exe, port, out)
    card = card_fixture(out, screen, [0, 0, 0], species, False, quick, language)
    e.start(str(card))
    assert e.continue_game() == 0, 'Continue failed'
    assert e.in_control()
    e.poke('MOD_OPT_QUICK_BATTLE', quick.to_bytes(4, 'little'))
    return e


def attach(disc, exe, port, out):
    return make(disc, exe, port, out)


def call(e, name, *args):
    r = _call(e, name, *args)
    e.run('resume')
    return r


def callp(e, name, *args):
    """Call and leave the emulator paused (for reading RAM at the same instant)."""
    return _call(e, name, *args)


def s16(e, sym, off=0, ram=None):
    return e.peek(f'{sym}+{off}', 'h', ram)


def para(e, name, ram=None):
    """A PartnerPara field by name (int16)."""
    return e.peek(f'PARTNER_PARA+{FIELD[name]}', 'h', ram)


def setpara(e, **kv):
    e.gs('set', *[f'partner.para.{k}={v}' for k, v in kv.items()])


def traits(e, mask):
    e.poke('MOD_TRAITS', struct.pack('<I', mask))


def get_traits(e):
    return e.peek('MOD_TRAITS', 'I')


def _fields():
    import re
    src = (ROOT / 'build/decomp-int/include/dw/params.h').read_text()
    body = src[:src.index('} PartnerPara;')]
    body = body[body.rindex('typedef struct'):]
    off, out = 0, {}
    for m in re.finditer(r'(u?int(8|16|32)_t)\s+(\w+)(?:\[(\d+)\])?;', body):
        size = int(m.group(2)) // 8
        n = int(m.group(4) or 1)
        if size > 1 and off % size:
            off += size - off % size
        out[m.group(3)] = off
        off += size * n
    return out


FIELD = _fields()


def batch(e, name, items, timeout=600, pre='', extra=None, hook='gameLoop'):
    """Call game function `name` once per item inside one breakpoint session (about 0.05 s a call instead of 0.7 s).

    item: dict(args=[ints], pokes=[(address, bytes)] written just before the call, rand=X (randomLimit returns
    min(X, limit - 1) during the call, None: the real one), reads=[(address, n)] read just after it).
    pre: Lua run once before the first call (extra breakpoints, counters); extra: a Lua expression whose value
    (tostring) is appended to every result as item['extra'].
    `hook`: a function the running loop calls with no arguments (VS_tickFrame inside a VS battle). Returns [dict(v0=int, reads=[bytes])]. The emulator is paused at the end, as call() leaves it; resumed here.
    """
    import time
    gl, fn, rl = e.A(hook), e.A(name), e.A('randomLimit')
    lua_items = []
    for it in items:
        args = it.get('args', [])
        regs = ','.join(str(a & 0xffffffff) for a in args) or ''
        pokes = ','.join('{%d,"%s"}' % (a & 0x1fffff, b.hex()) for a, b in it.get('pokes', []))
        reads = ','.join('{%d,%d}' % (a & 0x1fffff, n) for a, n in it.get('reads', []))
        rand = 'false' if it.get('rand') is None else str(it['rand'])
        lua_items.append('{a={%s},p={%s},r={%s},x=%s}' % (regs, pokes, reads, rand))
    lua = f'''
      if CB then pcall(function() if CB.bp then CB.bp:remove() end end); pcall(function() if CB.rbp then CB.rbp:remove() end end) end
      {pre}
      CB={{items={{{','.join(lua_items)}}},i=0,res={{}},done=false,x=false}}
      local function hex(s) local t={{}} for i=1,#s,2 do t[#t+1]=tonumber(s:sub(i,i+1),16) end return t end
      CB.rbp=PCSX.addBreakpoint({rl},'Exec',4,'cb-rand',function()
        if CB.x==false then return end
        local r=PCSX.getRegisters(); local lim=r.GPR.n.a0
        local v=CB.x; if lim<=v then v=lim-1 end
        r.GPR.n.v0=v; r.pc=r.GPR.n.ra
      end)
      CB.bp=PCSX.addBreakpoint({gl},'Exec',4,'cb-call',function()
        local r=PCSX.getRegisters(); local m=PCSX.getMemPtr()
        if CB.i>0 then
          local it=CB.items[CB.i]; local rd={{}}
          for _,q in ipairs(it.r) do local s={{}} for k=0,q[2]-1 do s[#s+1]=string.format('%02x',m[q[1]+k]) end rd[#rd+1]=table.concat(s) end
          CB.res[#CB.res+1]=tostring(r.GPR.n.v0)..':'..table.concat(rd,',')..'#'..tostring({extra or 'nil'})
        end
        CB.i=CB.i+1
        if CB.i>#CB.items then
          r.GPR.n.ra=CB.ra; CB.done=true; CB.bp:remove(); CB.rbp:remove(); CB.x=false; PCSX.pauseEmulator(); return
        end
        if CB.i==1 then CB.ra=r.GPR.n.ra end
        local it=CB.items[CB.i]
        for _,p in ipairs(it.p) do local b=hex(p[2]) for k=1,#b do m[p[1]+k-1]=b[k] end end
        CB.x=it.x
        for k,v in ipairs(it.a) do r.GPR.n['a'..(k-1)]=v end
        r.GPR.n.ra={gl}; r.pc={fn}
      end)
      PCSX.resumeEmulator()
    '''
    e.run('lua', lua)
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if e.run('lua', 'return CB.done').strip() == 'true':
            break
        time.sleep(.2)
    else:
        raise AssertionError(f'{name}: batch did not finish')
    out = []
    for row in e.run('lua', 'return table.concat(CB.res,"|")').strip().split('|'):
        v0, _, reads = row.partition(':')
        reads, _, ex = reads.partition('#')
        out.append(dict(v0=int(v0) & 0xffffffff, reads=[bytes.fromhex(x) for x in reads.split(',')] if reads else [],
                        extra=ex))
    e.run('resume')
    assert len(out) == len(items), (len(out), len(items))
    return out


def addr(e, expr):
    return e.A(expr)


def u(v, fmt='H'):
    return struct.pack('<' + fmt, v & {'H': 0xffff, 'h': 0xffff, 'I': 0xffffffff, 'i': 0xffffffff, 'B': 0xff}[fmt])
