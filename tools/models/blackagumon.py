"""BlackAgumon (482) is Agumon (3) with a black body: the same model, rig, clips and shading, a recoloured palette.

`recolour` turns the yellow palette entries of Agumon's own texture into a dark grey at 0.22 of their brightness, so the
shading survives; every other entry (belly, claws, eyes, mouth) is untouched. Pixels, polygons and clip programs are
Agumon's.
"""
from tools.models import nativecopy

DONOR = 3
MODEL = 'AGUM'
BRIGHTNESS = 0.22


def recolour(tim):
    """Agumon's TIM (mmd.Tim4), changed in place."""
    for row in tim.pal:
        for i, colour in enumerate(row):
            if colour == 0:
                continue
            hue, sat, val = nativecopy.hsv(colour)
            if 0.07 < hue < 0.2 and sat > 0.35:
                row[i] = nativecopy.grey(colour, val * BRIGHTNESS)


def build(extracted):
    """(MMD, TIM) from the player's DW1 extraction."""
    return nativecopy.build(extracted, __name__)
