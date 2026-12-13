"""The finishers of the three Chaos Generals (ChaosGreymon, ChaosSeadramon, ChaosPiedmon), written and painted here:
black and blood-red darkness, each with its own choreography."""
import numpy as np

from tools.technique_effects.finishers_beam_a import across, muzzle_at, ray
from tools.technique_effects.finishers import column, diamond, fireball, puff
from tools.technique_effects.kit import FRAME, POS, Fx, at, clip, fbm, glow, grid, polar, ring, segment, star

CHAOS = ['#000000', '#240008', '#7c0818', '#e02818', '#ff9040', '#fff0c0']
ABYSS = ['#000000', '#08041c', '#20106c', '#5a30b8', '#a070f0', '#e8d8ff']
JOKER = ['#000000', '#240038', '#7010a0', '#e02060', '#ffd040', '#ffffff']


# ----------------------------------------------------------------- paintings
def twist(seed):
    """A band of dark fire whose strands wind about each other."""
    x, y = grid()
    wind = 0.5 + 0.5 * np.sin(x * 0.55 + (y - 16) * 0.5 + seed)
    return clip(1 - np.abs(y - 16) / 14.5) ** 0.7 * (0.35 + 0.65 * wind) * (0.7 + 0.3 * fbm(seed))


def cross(turn=np.pi / 4):
    """Two blades crossing: an X of light."""
    return clip(star(2, 1.4, 15, 15, turn) + 0.6 * glow(15, 2.5))


def swirl(arms=3, tight=0.35):
    """A whirlpool seen from above: arms winding into a dark eye."""
    r, ang = polar()
    arm = 0.5 + 0.5 * np.cos(arms * ang + r * tight * 3)
    return clip(clip((15 - r) / 2.0) * clip((r - 2.5) / 2.0) * (0.25 + 0.75 * arm))


def card():
    """A playing card: a bright edge, a patterned face, and a four-pointed jester star at its heart."""
    x, y = grid()
    edge = np.maximum(np.abs(x - 16) / 9.5, np.abs(y - 16) / 14.5) > 0.86
    face = (np.abs(x - 16) < 9.5) & (np.abs(y - 16) < 14.5)
    heart = clip(star(4, 1.0, 11, 3, 0.0) * 1.2) + 0.5 * clip(1 - (np.abs(x - 16) / 6 + np.abs(y - 16) / 10))
    check = 0.18 * (((x // 3 + y // 3) % 2) == 0)
    return np.where(face, np.where(edge, 1.0, 0.32 + check + 0.65 * heart), 0.0).clip(0, 1)


def streak():
    x, y = grid()
    return clip(1 - np.abs(y - 16) / 3.0) * clip(1 - np.abs(x - 16) / 15.0)


# ----------------------------------------------------------------- shared staging
def clamp(fx, v, hi):
    ok = fx.label()
    fx.br(v, '<', hi, ok); fx.set(v, hi)
    fx.label(ok)


def sigil():
    """A magic circle: a ring round a six-pointed star."""
    return clip(ring(14, 1.4) + 0.9 * star(6, 0.9, 12, 14) + 0.5 * ring(8, 1.2))


def stage(fx, dim_max, flash_at, flash_len, flash):
    """The label `draw`: the field darkens until flash_at, then a flash of that colour (r, g, b) fades over flash_len."""
    wash = fx.vec()
    fx.label('draw')
    fx.br(fx.NOW, '>=', flash_at, 'draw_flash')
    fx.lin(fx.T, fx.NOW, 7, 0); clamp(fx, fx.T, dim_max); fx.vset(wash, fx.T, fx.T, fx.T)
    fx.overlay(wash, blend='sub'); fx.ret()
    fx.label('draw_flash')
    fx.lin(fx.T, fx.NOW, -(128 // flash_len), 128 + flash_at * (128 // flash_len))
    fx.br(fx.T, '>', 0, 'draw_lit'); fx.ret()
    fx.label('draw_lit')
    fx.lin(fx.T2, fx.T, flash[1], 0, 128); fx.lin(fx.T3, fx.T, flash[2], 0, 128)
    fx.lin(fx.T, fx.T, flash[0], 0, 128)
    fx.vset(wash, fx.T, fx.T2, fx.T3); fx.overlay(wash, blend='add'); fx.ret()


def fading(fx, out, frame_from, ticks, rgb):
    """out = the colour rgb dimmed to black over `ticks` ticks from frame_from of the running instance."""
    fx.lin(fx.T, FRAME, -128 // ticks, 128 + frame_from * (128 // ticks))
    ok = fx.label()
    fx.br(fx.T, '>', 0, ok); fx.set(fx.T, 0)
    fx.label(ok)
    fx.lin(fx.T2, fx.T, rgb[1], 0, 128); fx.lin(fx.T3, fx.T, rgb[2], 0, 128); fx.lin(fx.T, fx.T, rgb[0], 0, 128)
    fx.vset(out, fx.T, fx.T2, fx.T3)


def ground(fx, base, dy):
    """base = the point of the target's feet moved by dy up."""
    fx.vcopy(base, fx.TGT); fx.add(at(base, 1), dy)


# ----------------------------------------------------------------- ChaosGreymon
def cross_calamity():
    """The field goes dark. A black magic circle burns open under ChaosGreymon and two hellfire suns swell at its
    shoulders, drawing embers in; then two twisting beams sweep in from either side and cross on the target, where a
    giant X of fire stands up in a column, three shock rings roll out and the screen flares red-white."""
    fx = Fx(delay=8, cast_sound=0, draw=True)
    fx.palette(CHAOS)
    fx.paint(0, twist(1)); fx.paint(1, twist(7)); fx.paint(2, glow(15, 1.2)); fx.paint(3, cross())
    fx.paint(4, ring(13, 1.6)); fx.paint(5, column(9)); fx.paint(6, sigil()); fx.paint(7, fireball(4))
    tint, edge, ember = fx.colour(128, 128, 128), fx.colour(110, 20, 20), fx.colour(128, 70, 30)
    nose, side, left, right, mid = fx.vec(), fx.vec(), fx.vec(), fx.vec(), fx.vec()
    col, base = fx.vec(), fx.vec()
    suns, seal, blast = fx.pool('suns', 1), fx.pool('seal', 1), fx.pool('blast', 1)
    charge, life, smite = 16, 18, 20
    fx.particle('gather', 8, 9, 5, (128, 60, 30), (40, 90), grow=-5, speed=60, lift=10, spread=300)
    fx.particle('flare', 3, 10, 3, (128, 128, 128), 500, grow=140, fade=True)
    fx.particle('ringout', 3, 12, 4, (128, 50, 40), 200, grow=150, fade=True)
    fx.particle('fireball', 6, 14, 7, (128, 90, 40), (260, 420), grow=-8, speed=50, lift=60, gravity=3, spread=160,
                fade=True)
    fx.particle('ember', 16, 18, 2, (128, 100, 50), (60, 120), grow=-3, speed=70, lift=70, gravity=5, spread=220)
    fx.label('main'); fx.when(0, 'begin')
    fx.br(fx.NOW, '>', charge - 2, 'no_gather'); fx.call('pull')
    fx.label('no_gather'); fx.when(charge, 'fire')
    fx.when(smite, 'smite'); fx.when(smite + 4, 'pulse'); fx.when(smite + 8, 'pulse')
    fx.end(smite + life + 6)
    stage(fx, 56, smite, 14, (128, 70, 40))
    fx.label('begin')
    muzzle_at(fx, nose, 8, 20); across(fx, side, 330)
    fx.vcopy(left, nose); fx.vadd(left, side); fx.vcopy(right, nose); fx.vsub(right, side)
    fx.vcopy(fx.AT, fx.SRC); fx.call('seal'); fx.call('suns'); fx.sound(-55); fx.ret()
    fx.label('pull'); fx.emit('gather', left); fx.emit('gather', right); fx.ret()
    fx.label('fire'); fx.sound(13); fx.call('rayL'); fx.call('rayR'); fx.ret()
    fx.label('smite')
    fx.sound(7); fx.aim(); fx.hit(); ground(fx, fx.AT, 0); fx.call('blast')
    fx.vcopy(fx.AT, fx.TCHEST); fx.emit('flare', fx.TCHEST, times=2); fx.emit('ringout', fx.TCHEST)
    fx.emit('fireball', fx.TGT, times=6); fx.emit('ember', fx.TCHEST, times=16); fx.ret()
    fx.label('pulse')
    fx.sound(48); fx.aim(); fx.emit('ringout', fx.TGT); fx.emit('ember', fx.TCHEST, times=10)
    fx.emit('fireball', fx.TGT, times=2); fx.ret()
    fx.begin('seal', seal, 'seal_render', inherit=False); fx.vcopy(POS, fx.AT); fx.ret()
    fx.label('seal_tick'); fx.life(charge + life); fx.ret()
    fx.label('seal_render')
    fx.lin(fx.T3, FRAME, 70, 150); clamp(fx, fx.T3, 800); fx.lin(fx.T2, FRAME, 90, 0)
    fx.flat(POS, fx.T3, edge, cell=6, angle=fx.T2)
    fx.lin(fx.T3, fx.T3, 2, 0, 3); fx.lin(fx.T2, FRAME, -140, 0); fx.flat(POS, fx.T3, tint, cell=6, angle=fx.T2); fx.ret()
    fx.begin('suns', suns, 'suns_render', inherit=False); fx.vcopy(POS, left); fx.ret()
    fx.label('suns_tick'); fx.life(charge + 2); fx.ret()
    fx.label('suns_render')
    fx.lin(fx.T3, FRAME, 42, 100); fx.lin(fx.T2, FRAME, 70, 0)
    fx.sprite(left, ember, fx.T3, cell=2); fx.sprite(left, tint, fx.T3, cell=7, rot=fx.T2)
    fx.sprite(right, ember, fx.T3, cell=2); fx.sprite(right, tint, fx.T3, cell=7, rot=fx.T2); fx.ret()
    fx.begin('blast', blast, 'blast_render', inherit=False); fx.vcopy(POS, fx.AT); fx.ret()
    fx.label('blast_tick'); fx.life(life); fx.ret()
    fx.label('blast_render')
    fading(fx, col, 6, life - 6, (128, 128, 128))
    fx.lin(fx.T3, FRAME, 200, 400); clamp(fx, fx.T3, 1500)
    fx.sprite(POS, col, fx.T3, cell=3, rot=45); fx.sprite(POS, col, fx.T3, cell=3, rot=0)
    fx.lin(fx.T2, FRAME, 90, 500); clamp(fx, fx.T2, 1000)
    fx.lin(fx.T3, FRAME, 200, 900); clamp(fx, fx.T3, 2700)
    fx.pillar(POS, fx.T2, fx.T3, col, cell=5)
    fx.lin(fx.T2, fx.T2, 1, 0, 2); fx.pillar(POS, fx.T2, fx.T3, tint, cell=5)
    fx.lin(fx.T3, FRAME, 160, 120); fx.flat(POS, fx.T3, col, cell=4)
    fx.lin(fx.T3, FRAME, 100, 60); fx.flat(POS, fx.T3, col, cell=6, angle=fx.T3); fx.ret()
    ray(fx, 'rayL', left, life, 420, 0, edge, tint, jitter=40, alt=1, tip=2)
    ray(fx, 'rayR', right, life, 420, 1, edge, tint, jitter=40, alt=0, tip=2)
    return fx


# ----------------------------------------------------------------- ChaosSeadramon
def abyss_vortex():
    """The field goes dark and the sea answers: a whirlpool opens under the target, two more turning against it, and
    drags everything down; six waterspouts climb round the rim, then a colossal pillar of black water bursts out of
    the eye, the screen whites out and a deluge of dark water and spray falls."""
    fx = Fx(delay=8, cast_sound=0, draw=True)
    fx.palette(ABYSS)
    fx.paint(0, swirl(3)); fx.paint(1, swirl(5, 0.25)); fx.paint(2, ring(13, 1.6)); fx.paint(3, glow(15, 1.3))
    fx.paint(4, column(5)); fx.paint(5, twist(3)); fx.paint(6, puff(11)); fx.paint(7, sigil())
    tint, soft, mid = fx.colour(128, 128, 128), fx.colour(80, 60, 128), fx.colour(60, 40, 110)
    col, base = fx.vec(), fx.vec()
    eye, spouts = fx.pool('eye', 1), fx.pool('spout', 6, 3)
    angle = fx.var()
    smite, life = 24, 22
    fx.particle('foam', 10, 14, 6, (80, 70, 128), (200, 360), grow=18, speed=40, lift=14, spread=300, fade=True)
    fx.particle('rain', 22, 16, 3, (90, 80, 128), (90, 170), speed=60, lift=130, gravity=16, spread=360)
    fx.particle('ripple', 4, 12, 2, (80, 70, 128), 200, grow=140, fade=True)
    fx.particle('flare', 2, 10, 3, (128, 128, 128), 700, grow=160, fade=True)
    fx.particle('bubble', 8, 14, 3, (70, 70, 128), (50, 90), grow=-2, speed=20, lift=60, spread=420, fade=True)
    fx.label('main'); fx.when(0, 'begin')
    fx.br(fx.NOW, '>', smite - 2, 'no_bubbles'); fx.aim(); fx.emit('bubble', fx.TGT, times=2)
    fx.label('no_bubbles')
    for k in range(6):
        fx.when(8 + 2 * k, 'rise')
    fx.when(smite, 'smite'); fx.when(smite + 5, 'pulse'); fx.when(smite + 10, 'pulse')
    fx.end(smite + life + 4)
    stage(fx, 60, smite, 16, (110, 120, 128))
    fx.label('begin'); fx.sound(-55); fx.aim(); fx.vcopy(fx.AT, fx.TGT); fx.call('eye'); fx.set(angle, 0); fx.ret()
    fx.label('rise')
    fx.sound(34); fx.aim(); fx.lin(fx.T, angle, 600, 0); fx.add(angle, 1)
    fx.cos(fx.T2, fx.T, 620); fx.sin(fx.T3, fx.T, 620)
    fx.vcopy(fx.AT, fx.TGT); fx.add(at(fx.AT, 0), fx.T2); fx.add(at(fx.AT, 2), fx.T3); fx.call('spout'); fx.ret()
    fx.label('smite')
    fx.sound(7); fx.aim(); fx.hit(); fx.emit('flare', fx.TCHEST, times=2); fx.emit('ripple', fx.TGT, times=2)
    fx.emit('foam', fx.TGT, times=8); fx.emit('rain', fx.TCHEST, times=30); fx.ret()
    fx.label('pulse')
    fx.sound(48); fx.aim(); fx.emit('ripple', fx.TGT); fx.emit('foam', fx.TGT, times=4)
    fx.emit('rain', fx.TCHEST, times=10); fx.ret()
    fx.begin('eye', eye, 'eye_render', inherit=False); fx.vcopy(POS, fx.AT); fx.ret()
    fx.label('eye_tick'); fx.life(smite + life); fx.ret()
    fx.label('eye_render')
    fx.lin(fx.T3, FRAME, 90, 120); clamp(fx, fx.T3, 1100); fx.lin(fx.T2, FRAME, 300, 0)
    fx.flat(POS, fx.T3, tint, cell=0, angle=fx.T2)
    fx.lin(fx.T2, FRAME, -220, 0); fx.lin(fx.T3, fx.T3, 3, 0, 4); fx.flat(POS, fx.T3, soft, cell=1, angle=fx.T2)
    fx.lin(fx.T3, fx.T3, 2, 0, 3); fx.lin(fx.T2, FRAME, 160, 0); fx.flat(POS, fx.T3, mid, cell=7, angle=fx.T2)
    fx.br(FRAME, '<', smite, 'eye_end')
    fading(fx, col, smite + 6, life - 6, (128, 128, 128))
    fx.lin(fx.T2, FRAME, -10, 900 + 10 * smite); fx.lin(fx.T3, FRAME, 120, -120 * smite + 200); clamp(fx, fx.T3, 3000)
    fx.pillar(POS, fx.T2, fx.T3, col, cell=4); fx.lin(fx.T2, fx.T2, 1, 0, 3); fx.pillar(POS, fx.T2, fx.T3, tint, cell=4)
    fx.lin(fx.T3, FRAME, 150, -150 * smite); fx.flat(POS, fx.T3, col, cell=2)
    fx.label('eye_end'); fx.ret()
    fx.begin('spout', spouts, 'spout_render', inherit=False); fx.vcopy(POS, fx.AT); fx.ret()
    fx.label('spout_tick'); fx.life(smite - 6); fx.ret()
    fx.label('spout_render')
    fx.lin(fx.T3, FRAME, 70, 60); clamp(fx, fx.T3, 900); fx.pillar(POS, 360, fx.T3, soft, cell=4)
    fx.lin(fx.T2, fx.T3, 1, 0, 2); fx.pillar(POS, 160, fx.T2, tint, cell=5); fx.ret()
    return fx


# ----------------------------------------------------------------- ChaosPiedmon
def black_joker():
    """The field goes dark and a fan of cards unfolds in the air above ChaosPiedmon; it sweeps them up into one
    huge Joker that spins over and over as it swoops, growing, onto the target and cuts into it. The card bursts
    into a storm of cards that fills the screen and a violet column of light stands up as the screen flashes."""
    fx = Fx(delay=8, cast_sound=1, draw=True)
    fx.palette(JOKER)
    fx.paint(0, card()); fx.paint(1, glow(15, 1.2)); fx.paint(2, star(4, 1.5, 13, 14, np.pi / 4))
    fx.paint(3, ring(13, 1.6)); fx.paint(4, streak()); fx.paint(5, column(9)); fx.paint(6, diamond())
    fx.paint(7, sigil())
    tint, pink, gold = fx.colour(128, 128, 128), fx.colour(128, 40, 100), fx.colour(128, 100, 20)
    col, hand = fx.vec(), fx.vec()
    fan, show, blast = fx.pool('fan', 1), fx.pool('seal', 1), fx.pool('blast', 1)
    flight, loose = 9, 14
    smite = loose + flight
    fx.particle('trail', 24, 8, 1, (128, 40, 100), 260, grow=-24, fade=True)
    fx.particle('burst', 4, 9, 2, (128, 128, 128), 500, grow=110, fade=True)
    fx.particle('ringout', 3, 12, 3, (128, 40, 100), 200, grow=150, fade=True)
    fx.particle('cards', 30, 18, 0, (128, 128, 128), (200, 320), grow=-6, speed=90, lift=50, gravity=7, spin=22,
                spread=120)
    fx.label('main'); fx.when(0, 'begin'); fx.when(loose, 'loose')
    fx.when(smite + 4, 'pulse'); fx.when(smite + 8, 'pulse'); fx.end(smite + 24)
    stage(fx, 56, smite, 14, (110, 50, 128))
    fx.label('begin')
    fx.vcopy(hand, fx.SRC); fx.lin(fx.T, at(fx.SSIZE, 1), 14, 0, 10); fx.sub_(at(hand, 1), fx.T)
    fx.vcopy(fx.AT, fx.SRC); fx.call('seal'); fx.vcopy(fx.AT, hand); fx.call('fan'); fx.sound(-55); fx.ret()
    fx.label('loose')
    fx.sound(13); fx.aim(); fx.vcopy(fx.AT, hand); fx.vcopy(fx.DEST, fx.TCHEST); fx.call('flown'); fx.ret()
    fx.travel('flown', 1, flight, 'flown_render', 'flown_arrive', every='flown_trail')
    fx.label('flown_trail'); fx.emit('trail', POS, times=2); fx.ret()
    fx.label('flown_render')
    fx.lin(fx.T, FRAME, 70, 0)
    fx.cos(fx.T2, fx.T, 100); fx.br(fx.T2, '>=', 0, 'face'); fx.lin(fx.T2, fx.T2, -1, 0)
    fx.label('face')
    fx.lin(fx.T3, FRAME, 90, 700)
    fx.lin(fx.T, fx.T3, 1, 0, 1)
    fx.lin(fx.T2, fx.T2, 8, 90)
    fx.sprite(POS, pink, fx.T3, cell=1); fx.lin(fx.T, FRAME, 40, 0)
    fx.sprite(POS, tint, fx.T2, fx.T3, cell=0, blend=None, rot=fx.T); fx.ret()
    fx.label('flown_arrive')
    fx.sound(20); fx.aim(); fx.hit(); fx.vcopy(POS, fx.TCHEST); fx.vcopy(fx.AT, fx.TCHEST); fx.call('blast')
    fx.emit('burst', POS, times=2); fx.emit('ringout', POS); fx.emit('cards', POS, times=24);
    fx.ret()
    fx.label('pulse')
    fx.sound(48); fx.aim(); fx.emit('ringout', fx.TCHEST); fx.emit('cards', fx.TCHEST, times=8)
    fx.ret()
    fx.begin('seal', show, 'seal_render', inherit=False); fx.vcopy(POS, fx.AT); fx.ret()
    fx.label('seal_tick'); fx.life(loose + 4); fx.ret()
    fx.label('seal_render')
    fx.lin(fx.T3, FRAME, 60, 120); clamp(fx, fx.T3, 760); fx.lin(fx.T2, FRAME, 110, 0)
    fx.flat(POS, fx.T3, pink, cell=7, angle=fx.T2); fx.lin(fx.T3, fx.T3, 2, 0, 3)
    fx.lin(fx.T2, FRAME, -150, 0); fx.flat(POS, fx.T3, gold, cell=7, angle=fx.T2); fx.ret()
    fx.begin('fan', fan, 'fan_render', inherit=False); fx.vcopy(POS, fx.AT); fx.ret()
    fx.label('fan_tick'); fx.life(loose); fx.ret()
    fx.label('fan_render')
    for k in range(3):
        fx.lin(fx.T, FRAME, 4, -60 + 60 * k)     # angle of the k-th card in the fan, spreading as it opens
        fx.vcopy(fx.TV, POS); fx.lin(fx.T2, fx.T, 7, 0); fx.add(at(fx.TV, 0), fx.T2)
        fx.sub_(at(fx.TV, 1), 200); fx.lin(fx.T3, FRAME, 18, 160); clamp(fx, fx.T3, 440)
        fx.sprite(fx.TV, tint, 300, fx.T3, cell=0, blend=None, rot=fx.T)
    fx.ret()
    fx.begin('blast', blast, 'blast_render', inherit=False); fx.vcopy(POS, fx.AT); fx.ret()
    fx.label('blast_tick'); fx.life(22); fx.ret()
    fx.label('blast_render')
    fading(fx, col, 6, 16, (128, 128, 128))
    fx.lin(fx.T3, FRAME, 220, 500); clamp(fx, fx.T3, 1700)
    fx.sprite(POS, col, fx.T3, cell=2, rot=45); fx.sprite(POS, col, fx.T3, cell=2)
    fx.lin(fx.T2, FRAME, 80, 500); clamp(fx, fx.T2, 900); fx.lin(fx.T3, FRAME, 220, 800); clamp(fx, fx.T3, 2800)
    fx.pillar(POS, fx.T2, fx.T3, col, cell=5); fx.lin(fx.T2, fx.T2, 1, 0, 2); fx.pillar(POS, fx.T2, fx.T3, tint, cell=5)
    fx.lin(fx.T3, FRAME, 170, 100); fx.flat(POS, fx.T3, col, cell=3); fx.flat(POS, fx.T3, col, cell=7, angle=fx.T3)
    fx.ret()
    return fx


# ----------------------------------------------------------------- Chaosdramon
def chaos_cannon():
    """The field goes dark. A black sigil burns under Chaosdramon and two suns of hellfire swell on its shoulder
    cannons, then fall together into one great sphere at the muzzle; a thick beam fires and the screen flares. Where it
    lands every enemy is hit at once, a crimson column standing on each, and chaos blasts keep tearing up the field."""
    fx = Fx(delay=8, cast_sound=0, draw=True)
    fx.palette(CHAOS)
    fx.paint(0, twist(1)); fx.paint(1, twist(7)); fx.paint(2, glow(15, 1.2)); fx.paint(3, star(4, 2, 9, 6))
    fx.paint(4, ring(13, 1.6)); fx.paint(5, column(9)); fx.paint(6, sigil()); fx.paint(7, fireball(4))
    tint, edge, ember = fx.colour(128, 128, 128), fx.colour(110, 20, 20), fx.colour(128, 70, 30)
    nose, side, left, right, aim = fx.vec(), fx.vec(), fx.vec(), fx.vec(), fx.vec()
    col = fx.vec()
    suns, orb, seal = fx.pool('suns', 1), fx.pool('orb', 1), fx.pool('seal', 1)
    blast, burst = fx.pool('blast', 3), fx.pool('burst', 4)
    charge, life = 18, 18
    fx.particle('gather', 5, 9, 5, (128, 60, 30), (40, 90), grow=-5, speed=60, lift=10, spread=300)
    fx.particle('flare', 3, 10, 3, (128, 128, 128), 500, grow=140, fade=True)
    fx.particle('ringout', 3, 12, 4, (128, 50, 40), 200, grow=150, fade=True)
    fx.particle('fireball', 6, 14, 7, (128, 90, 40), (260, 420), grow=-8, speed=50, lift=60, gravity=3, spread=160,
                fade=True)
    fx.particle('ember', 13, 18, 2, (128, 100, 50), (60, 120), grow=-3, speed=70, lift=70, gravity=5, spread=220)
    smite = charge + 2
    fx.label('main'); fx.when(0, 'begin')
    fx.br(fx.NOW, '>', charge - 2, 'no_gather'); fx.call('pull')
    fx.label('no_gather'); fx.when(charge, 'fire'); fx.when(smite, 'smite'); fx.when(smite + 1, 'sure')
    for k in range(4):
        fx.when(smite + 4 + 3 * k, 'rubble')
    fx.end(smite + life + 6)
    stage(fx, 56, smite, 14, (128, 70, 40))
    fx.label('begin')
    muzzle_at(fx, nose, 8, 20); across(fx, side, 330); fx.vcopy(aim, fx.TCHEST)
    fx.vcopy(left, nose); fx.vadd(left, side); fx.vcopy(right, nose); fx.vsub(right, side)
    fx.vcopy(fx.AT, fx.SRC); fx.call('seal'); fx.call('suns'); fx.call('orb'); fx.sound(-55); fx.ret()
    fx.label('pull'); fx.emit('gather', left); fx.emit('gather', right); fx.emit('gather', nose); fx.ret()
    fx.label('fire'); fx.sound(13); fx.sound(3); fx.call('beam'); fx.ret()
    fx.label('smite'); fx.sound(7)

    def each():
        fx.hit(); ground(fx, fx.AT, 0); fx.call('blast')
        fx.vcopy(fx.AT, fx.TCHEST); fx.emit('flare', fx.TCHEST); fx.emit('ringout', fx.TCHEST)
        fx.emit('fireball', fx.TGT, times=3); fx.emit('ember', fx.TCHEST, times=8)
    fx.each_target(each); fx.ret()
    fx.label('sure'); fx.strike(fx.SRC, 8000); fx.ret()
    fx.label('rubble')
    fx.sound(48); fx.vcopy(fx.AT, aim); fx.scatter(fx.AT, 1700); fx.set(at(fx.AT, 1), at(aim, 1))
    fx.call('burst'); fx.emit('ringout', fx.AT); fx.emit('ember', fx.AT, times=6)
    fx.emit('fireball', fx.AT, times=2); fx.ret()
    fx.begin('seal', seal, 'seal_render', inherit=False); fx.vcopy(POS, fx.AT); fx.ret()
    fx.label('seal_tick'); fx.life(charge + life); fx.ret()
    fx.label('seal_render')
    fx.lin(fx.T3, FRAME, 70, 150); clamp(fx, fx.T3, 800); fx.lin(fx.T2, FRAME, 90, 0)
    fx.flat(POS, fx.T3, edge, cell=6, angle=fx.T2)
    fx.lin(fx.T3, fx.T3, 2, 0, 3); fx.lin(fx.T2, FRAME, -140, 0); fx.flat(POS, fx.T3, tint, cell=6, angle=fx.T2); fx.ret()
    fx.begin('suns', suns, 'suns_render', inherit=False); fx.vcopy(POS, left); fx.ret()
    fx.label('suns_tick'); fx.life(charge); fx.ret()
    fx.label('suns_render')
    fx.lin(fx.T3, FRAME, 22, 60); fx.lin(fx.T2, FRAME, 70, 0)
    fx.sprite(left, ember, fx.T3, cell=2); fx.sprite(left, tint, fx.T3, cell=7, rot=fx.T2)
    fx.sprite(right, ember, fx.T3, cell=2); fx.sprite(right, tint, fx.T3, cell=7, rot=fx.T2); fx.ret()
    fx.begin('orb', orb, 'orb_render', inherit=False); fx.vcopy(POS, nose); fx.ret()
    fx.label('orb_tick'); fx.life(charge + 2); fx.ret()
    fx.label('orb_render')
    fx.br(FRAME, '<', 6, 'orb_end')
    fx.lin(fx.T3, FRAME, 36, -180); clamp(fx, fx.T3, 700); fx.lin(fx.T2, FRAME, 90, 0)
    fx.sprite(POS, ember, fx.T3, cell=2); fx.lin(fx.T3, fx.T3, 3, 0, 4)
    fx.sprite(POS, tint, fx.T3, cell=7, rot=fx.T2); fx.sprite(POS, tint, fx.T3, cell=3, rot=fx.T2)
    fx.label('orb_end'); fx.ret()
    fx.begin('blast', blast, 'blast_render', inherit=False); fx.vcopy(POS, fx.AT); fx.ret()
    fx.label('blast_tick'); fx.life(life); fx.ret()
    fx.label('blast_render')
    fading(fx, col, 6, life - 6, (128, 128, 128))
    fx.lin(fx.T3, FRAME, 200, 400); clamp(fx, fx.T3, 1500)
    fx.sprite(POS, col, fx.T3, cell=3, rot=45); fx.sprite(POS, col, fx.T3, cell=3, rot=0)
    fx.lin(fx.T2, FRAME, 90, 500); clamp(fx, fx.T2, 1000)
    fx.lin(fx.T3, FRAME, 200, 900); clamp(fx, fx.T3, 2700)
    fx.pillar(POS, fx.T2, fx.T3, col, cell=5)
    fx.lin(fx.T2, fx.T2, 1, 0, 2); fx.pillar(POS, fx.T2, fx.T3, tint, cell=5)
    fx.lin(fx.T3, FRAME, 160, 120); fx.flat(POS, fx.T3, col, cell=4)
    fx.lin(fx.T3, FRAME, 100, 60); fx.flat(POS, fx.T3, col, cell=6, angle=fx.T3); fx.ret()
    fx.begin('burst', burst, 'burst_render', inherit=False); fx.vcopy(POS, fx.AT); fx.ret()
    fx.label('burst_tick'); fx.life(10); fx.ret()
    fx.label('burst_render')
    fading(fx, col, 2, 8, (128, 128, 128))
    fx.lin(fx.T3, FRAME, 110, 260); clamp(fx, fx.T3, 900)
    fx.sprite(POS, col, fx.T3, cell=7); fx.sprite(POS, col, fx.T3, cell=3, rot=45)
    fx.lin(fx.T2, FRAME, 50, 260); clamp(fx, fx.T2, 600); fx.lin(fx.T3, FRAME, 140, 500); clamp(fx, fx.T3, 1700)
    fx.pillar(POS, fx.T2, fx.T3, col, cell=5)
    fx.lin(fx.T3, FRAME, 130, 100); fx.flat(POS, fx.T3, col, cell=4); fx.ret()
    ray(fx, 'beam', nose, life, 620, 0, edge, tint, jitter=50, alt=1, tip=2)
    return fx


EFFECTS = {289: chaos_cannon, 478: cross_calamity, 479: abyss_vortex, 480: black_joker}
