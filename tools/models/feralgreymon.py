"""FeralGreymon (483) is Greymon (5) in VirusGreymon's body colour: the same model, rig and clips, a recoloured palette.

`recolour` rewrites palette entries of Greymon's own texture and reads VirusGreymon's (12) for the body hue:
the yellow body takes VirusGreymon's body colour, the blue stripes turn near black, the brown helmet and horn turn dark
grey and the red eyes turn yellow. Palette row 1 (eyes, teeth, claws) is left alone but for its red entries, and the
mouth (row 5) stays red. Pixels, polygons and clip programs are Greymon's.
"""
import colorsys
from pathlib import Path

from tools.models import nativecopy

DONOR = 5
MODEL = 'GREY'
BODY = 12                       # VirusGreymon: the body colour
EYE_ROW, MOUTH_ROW = 1, 5
KEEP = {3, 6, 15}               # row 1 entries that keep their colour (eyes)
FLAPS = {5, 7, 8, 9, 11, 12, 13}   # row 1 entries of the cheek flaps beside the face: dark grey like the helmet
RED_ROWS = (1, 4)
STRAY_BROWN = ((5, 11), (1, 2))  # two brown entries of the flaps the rules above miss: dark grey


def body_colour(alltim):
    """(hue, saturation, brightness) of VirusGreymon's body and the mean brightness of Greymon's yellow, from ALLTIM."""
    import mmd
    purple = [nativecopy.hsv(c) for row in mmd.load_tim(alltim, BODY).pal for c in row
              if c and 0.6 < nativecopy.hsv(c)[0] < 0.8 and nativecopy.hsv(c)[1] > 0.25 and nativecopy.hsv(c)[2] > 0.2]
    yellow = [nativecopy.hsv(c)[2] for row in mmd.load_tim(alltim, DONOR).pal for c in row
              if c and 0.1 < nativecopy.hsv(c)[0] < 0.2 and nativecopy.hsv(c)[1] > 0.35 and nativecopy.hsv(c)[2] > 0.45]
    mean = lambda values: sum(values) / len(values)
    return mean([p[0] for p in purple]), mean([p[1] for p in purple]), mean([p[2] for p in purple]), mean(yellow)


def recolour(tim, body):
    """Greymon's TIM (mmd.Tim4), changed in place; `body` is body_colour()."""
    hue, sat, val, yellow = body
    for r, row in enumerate(tim.pal):
        for i, colour in enumerate(row):
            if colour == 0 or (r == EYE_ROW and i in KEEP):
                continue
            h, s, v = nativecopy.hsv(colour)
            if 0.1 < h < 0.2 and s > 0.35 and v > 0.45:                       # yellow body
                rgb = colorsys.hsv_to_rgb(hue, min(1, sat * 1.3), min(1, v / yellow * val * 0.88))
                row[i] = nativecopy.pack(colour, *rgb)
            elif (h < 0.04 or h > 0.94) and s > 0.5 and v > 0.2 and r in RED_ROWS:     # red eyes turn yellow
                row[i] = nativecopy.pack(colour, *colorsys.hsv_to_rgb(0.14, 0.95, min(1, v + 0.3)))
            elif 0.45 < h < 0.8 and s > 0.12 and v > 0.12:                    # blue stripes
                row[i] = nativecopy.grey(colour, v * 0.22)
            elif r == EYE_ROW and i in FLAPS:                                 # cheek flaps
                row[i] = nativecopy.grey(colour, v * 0.62)
            elif r not in (EYE_ROW, MOUTH_ROW) and (h < 0.2 or h > 0.95) and s > 0.15 and 0.08 < v < 0.7:  # helmet, horn
                row[i] = nativecopy.grey(colour, v * 0.62)
    for r, i in STRAY_BROWN:
        tim.pal[r][i] = nativecopy.grey(tim.pal[r][i], 0.3)


def build(extracted):
    """(MMD, TIM) from the player's DW1 extraction."""
    import mmd
    path = str(Path(extracted) / 'CHDAT' / 'ALLTIM.TIM')
    texture = mmd.load_tim(path, DONOR)
    recolour(texture, body_colour(path))
    return nativecopy.donor_model(extracted, MODEL), texture.to_bytes()
