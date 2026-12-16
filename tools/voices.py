#!/usr/bin/env python3
"""New Digimon voices made from the disc's own cries, by recipe (content/sound/voices.json).

Usage:
  voices.py build VBALL.VHB [-o OUT.VHB] [--recipes FILE]    appends the recipe voices as new chunks of an indexed VBALL
  voices.py preview OUTDIR [NAME ...] [--recipes FILE]       WAVs to listen to: NAME-now.wav (the bank the species uses
                                                             today, `replaces`) and NAME-new.wav, three cries each
  voices.py list [--recipes FILE]                            every recipe voice: chunk id, cries, layers, bytes

A voice is a VBALL chunk: program 0 with one tone per cry (sound ids 53, 54, 55; the animations play them on
bank 4, the entity's own voice bank). A recipe builds each cry from one or more layers; the game starts every tone
whose key is the sound id, so layers sound together. A layer is a cry of the disc

  {"from": [chunk, sound id], "tape": sixteenths of a semitone, "vol": 0..127, "ops": [...]}

played faster or slower (`tape`: only the tone's tuning changes, as the console itself re-pitches a sample) and,
with `ops`, reworked sample by sample:

  ["ring", period, mix]       multiplied by a triangle wave of `period` samples, `mix` percent of it (metal)
  ["growl", period, depth]    its loudness beaten every `period` samples by `depth` percent (a rough roar)
  ["bend", a, b]              a glide from `a` to `b` sixteenths of a semitone over the cry
  ["lowpass", k] / ["highpass", k]   one pole, k of 256 per sample
  ["reverse"]   ["cut", first, last]   ["fade", samples in, samples out]   ["gain", percent]

A layer without ops reuses the disc's sample bytes untouched, and two layers with the same `from` and `ops` share
one sample, whatever their `tape`: a cry under itself a fifth lower costs no memory. A voice has 0x2800 bytes of
samples, as the disc's. Everything here is integer arithmetic: the patcher
on the player's machine and the browser make the same bytes (docs/derive.md). No audio of the game is committed:
the recipes are ours, the cries come from the player's disc.

Reference: docs/mods/sound.md, "New voices".
"""
import argparse, copy, json, os, struct, sys, wave

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sound
progress = sound.progress

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RECIPES = os.path.join(ROOT, 'content/sound/voices.json')
DISC_CHUNKS = 71                 # the disc's VBALL: a recipe takes its cries from chunks below this
CRY_IDS = (53, 54, 55)           # what every species' clips may play (species.py lint)
PEAK = 30474                     # 0.93 of full scale: where the disc's cries peak (median)
MAX_LAYERS = 16                  # tones of program 0
MAX_BODY = 0x2800                # the sound memory a voice gets: with four at once (partner and three enemies) a
#                                  bigger one leaves no room for the battle music on some screens (spu-budget)


class VoiceError(Exception):
    pass


# ------------------------------------------------------------------------------------------ exact arithmetic
_RATIO = {}


def ratio_q16(n):
    """floor(2^(n/192) · 65536): the rate ratio of n sixteenths of a semitone, by integer root (no libm)."""
    if n not in _RATIO:
        if not -768 <= n <= 768:
            raise VoiceError(f'bend of {n} sixteenths is beyond four octaves')
        target = 1 << (16 * 192 + n); lo, hi = 1, 1 << 21
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if mid ** 192 <= target: lo = mid
            else: hi = mid - 1
        _RATIO[n] = lo
    return _RATIO[n]


def triangle(i, period):
    """-256..256, one cycle every `period` samples."""
    u = (i % period) * 1024 // period
    return u - 256 if u < 512 else 768 - u


# ------------------------------------------------------------------------------------------ the ops
def op_ring(x, period, mix):
    return [(v * (100 - mix) * 256 + v * triangle(i, period) * mix) // 25600 for i, v in enumerate(x)]


def op_growl(x, period, depth):
    return [v * (25600 - depth * (256 - abs(triangle(i, period)))) // 25600 for i, v in enumerate(x)]


def op_bend(x, a, b):
    n = len(x); out = []; pos = 0; last = (n - 1) << 16
    while pos < last:
        i = pos >> 16; f = pos & 0xFFFF
        out.append((x[i] * (65536 - f) + x[i + 1] * f) >> 16)
        pos += ratio_q16(a + (b - a) * i // n)
    return out


def op_lowpass(x, k):
    out = []; s = 0
    for v in x:
        s += (v * 256 - s) * k // 256; out.append(s >> 8)
    return out


def op_highpass(x, k):
    return [v - l for v, l in zip(x, op_lowpass(x, k))]


def op_reverse(x):
    return x[::-1]


def op_cut(x, first, last):
    return x[first:last]


def op_fade(x, n_in, n_out):
    x = list(x); n = len(x)
    for i in range(min(n_in, n)): x[i] = x[i] * i // n_in
    for i in range(min(n_out, n)): x[n - 1 - i] = x[n - 1 - i] * i // n_out
    return x


def op_gain(x, percent):
    return [v * percent // 100 for v in x]


OPS = dict(ring=(op_ring, 2), growl=(op_growl, 2), bend=(op_bend, 2), lowpass=(op_lowpass, 1), highpass=(op_highpass, 1),
           reverse=(op_reverse, 0), cut=(op_cut, 2), fade=(op_fade, 2), gain=(op_gain, 1))


def rework(pcm, ops):
    for op in ops:
        name, args = op[0], op[1:]
        if name not in OPS or len(args) != OPS[name][1] or not all(isinstance(a, int) for a in args):
            raise VoiceError(f'op {op}: one of {", ".join(OPS)} with its integer arguments')
        pcm = OPS[name][0](pcm, *args)
        if len(pcm) < 28:
            raise VoiceError(f'op {op} leaves no sound')
    peak = max(abs(v) for v in pcm)
    if not peak:
        raise VoiceError('the ops leave silence')
    return [v * PEAK // peak for v in pcm]


# ------------------------------------------------------------------------------------------ recipes
def load_recipes(path=None):
    d = json.load(open(path or RECIPES))
    if d.get('format') != 1:
        raise VoiceError('voices.json: format 1 expected')
    ids = [v['id'] for v in d['voices']]
    if ids != list(range(DISC_CHUNKS, DISC_CHUNKS + len(ids))):
        raise VoiceError(f'voices.json: ids must count up from {DISC_CHUNKS} in file order (a species points to one by '
                         'number, so a voice is never removed or reordered: add at the end)')
    if ids and ids[-1] > 0xFFFF:
        raise VoiceError('a species holds its voice in 16 bits')
    return d['voices']


def recipe_ids(path=None):
    """{chunk id: the sound ids its cries answer} for species.py (no disc needed)."""
    return {v['id']: {int(k) for k in v['cries']} for v in load_recipes(path)}


def disc_tone(disc, chunk, key):
    if not 0 <= chunk < DISC_CHUNKS:
        raise VoiceError(f'from chunk {chunk}: a disc voice is 0..{DISC_CHUNKS - 1}')
    v = disc.chunks[chunk].vab
    t = next((t for t in v.tones[0] if t['vag'] and t['min'] <= key <= t['max']), None)
    if t is None:
        raise VoiceError(f'disc voice {chunk} has no sound id {key}')
    vags = list(v.vags)
    if v.extra and b'' in vags:                 # the 13 chunks whose last sample is listed with size 0
        vags[vags.index(b'')] = v.extra
    return t, vags[t['vag'] - 1]


def make_voice(disc, recipe):
    """A Chunk for one recipe voice, from the disc's VBALL (a VhbFile)."""
    c = copy.deepcopy(disc.chunks[1]); v = c.vab         # Botamon's: one program, no stray sample
    blank = dict(v.tones[0][15]); v.tones[0] = [dict(blank) for _ in range(16)]
    v.vags = []; v.extra = b''; v.sizes = [0] * 256; v.touched = True
    samples = {}; n = 0
    cries = {int(k): layers for k, layers in recipe['cries'].items()}
    if not set(CRY_IDS) <= set(cries):
        raise VoiceError(f'{recipe["name"]}: cries {sorted(cries)} must include {CRY_IDS} (every clip may play them)')
    for key in sorted(cries):
        progress.say(f'cry {key}')
        for layer in cries[key]:
            if n == MAX_LAYERS:
                raise VoiceError(f'{recipe["name"]}: more than {MAX_LAYERS} layers in all')
            chunk, src_key = layer['from']
            src, vag = disc_tone(disc, chunk, src_key)
            ops = layer.get('ops') or []
            ident = (chunk, src['vag'], json.dumps(ops))
            if ident not in samples:
                if ops:
                    pcm = sound.adpcm_decode(vag)
                    if vag[:16] == bytes(16): pcm = pcm[28:]
                    vag = sound.adpcm_encode(rework(pcm, ops))
                v.vags.append(vag); samples[ident] = len(v.vags)
            # the source tone plays its sample at src_key; here it plays `tape` sixteenths higher at `key`
            p16 = src['center'] * 16 - int(src['shift'] / 8) - (src_key - key) * 16 - int(layer.get('tape', 0))
            center = -(-p16 // 16); shift = (center * 16 - p16) * 8
            if not 0 <= center <= 127:
                raise VoiceError(f'{recipe["name"]} cry {key}: tape {layer.get("tape")} is out of the tuning range')
            t = dict(src); t.update(min=key, max=key, center=center, shift=shift, vag=samples[ident],
                                    vol=int(layer.get('vol', src['vol'])), prog=0)
            if 'adsr' in layer:
                t['adsr1'], t['adsr2'] = (int(a, 16) for a in layer['adsr'])
            v.tones[0][n] = t; n += 1
    v.progs[0]['tones'] = n
    return c


def build(disc_path, out, recipes=None):
    f = sound.VhbFile(disc_path)
    if not f.indexed:
        raise VoiceError('the recipe voices go into an indexed VBALL (sound.py index VBALL -o ...)')
    if len(f.chunks) != DISC_CHUNKS:
        raise VoiceError(f'{disc_path}: {len(f.chunks)} voices, the disc\'s {DISC_CHUNKS} expected (already built?)')
    rows = []
    for r in progress.items(load_recipes(recipes), 'voice', name=lambda r: r['name']):
        c = make_voice(f, r)
        errs = sound.check_chunk('VBALL', r['id'], c, indexed=True)
        if len(c.vab.vb()) > MAX_BODY:
            errs.append(f'{len(c.vab.vb()):#x} bytes of samples > {MAX_BODY:#x}: share a sample between layers or cries '
                        '(the same `from` and `ops` cost nothing twice), or `cut` one')
        if errs:
            raise VoiceError(f'{r["name"]}: ' + '; '.join(errs))
        f.chunks.append(c); rows.append((r, c))
    progress.say('building the bank')
    with open(out, 'wb') as fh:
        fh.write(f.build())
    return rows


# ------------------------------------------------------------------------------------------ listening
def spu_wave(pcm, rate):
    """Roughly what the SPU puts out at 44.1 kHz: a smooth 4-point interpolation (listening only)."""
    n = int(len(pcm) * 44100 / rate); p = [0] + list(pcm) + [0, 0, 0]; out = []
    for j in range(n):
        t = j * rate / 44100; i = int(t); a = t - i
        out.append(((1 - a) ** 3 * p[i] + (3 * a ** 3 - 6 * a ** 2 + 4) * p[i + 1]
                    + (-3 * a ** 3 + 3 * a ** 2 + 3 * a + 1) * p[i + 2] + a ** 3 * p[i + 3]) / 6)
    return out


def render_cry(vab, key):
    """Every tone of the cry mixed, as startSound keys them (tone volume only; no envelope, no reverb)."""
    vags = list(vab.vags)
    if vab.extra and b'' in vags: vags[vags.index(b'')] = vab.extra
    mix = []
    for t in vab.tones[0]:
        if not t['vag'] or t['max'] != key: continue
        w = spu_wave(sound.adpcm_decode(vags[t['vag'] - 1]), sound.note_rate(t, key))
        mix += [0.0] * (len(w) - len(mix))
        for i, s in enumerate(w): mix[i] += s * t['vol'] / 127
    return mix


def write_cries(path, vab, keys=CRY_IDS, gap=0.45):
    out = []
    for k in keys:
        out += render_cry(vab, k) + [0.0] * int(gap * 44100)
    with wave.open(path, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(44100)
        w.writeframes(struct.pack(f'<{len(out)}h', *[max(-32768, min(32767, int(s))) for s in out]))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    b = sub.add_parser('build'); b.add_argument('vball'); b.add_argument('-o', '--out'); b.add_argument('--recipes')
    p = sub.add_parser('preview'); p.add_argument('outdir'); p.add_argument('names', nargs='*'); p.add_argument('--recipes')
    l = sub.add_parser('list'); l.add_argument('--recipes')
    a = ap.parse_args()
    try:
        if a.cmd == 'build':
            for r, c in build(a.vball, a.out or a.vball, a.recipes):
                print(f'voice {r["id"]} {r["name"]}: {c.vab.progs[0]["tones"]} layers, {len(c.vab.vags)} samples, '
                      f'{len(c.vab.vb()):#x} bytes')
            return 0
        disc = sound.VhbFile(sound.resolve('VBALL'))
        for r in load_recipes(a.recipes):
            c = make_voice(disc, r)
            if a.cmd == 'list':
                print(f'{r["id"]:3d} {r["name"]:20} cries {sorted(int(k) for k in r["cries"])} layers '
                      f'{c.vab.progs[0]["tones"]} samples {len(c.vab.vags)} body {len(c.vab.vb()):#x}'
                      + (f'  (replaces disc voice {r["replaces"]})' if 'replaces' in r else ''))
            elif not a.names or r['name'] in a.names:
                os.makedirs(a.outdir, exist_ok=True)
                write_cries(os.path.join(a.outdir, f'{r["name"]}-new.wav'), c.vab)
                if 'replaces' in r:
                    write_cries(os.path.join(a.outdir, f'{r["name"]}-now.wav'), disc.chunks[r['replaces']].vab)
                print(f'{r["name"]}: written to {a.outdir}')
    except (VoiceError, sound.SoundError) as e:
        print(f'voices.py: {e}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
