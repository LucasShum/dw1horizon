"""A new species that wears a native Digimon's model, rig and clips unchanged, with a recoloured texture.

`build` reads the donor's model file and ALLTIM entry from the player's own extraction and returns (MMD, TIM); only the
palette of the texture changes (`recolour`, one module per species), so nothing of the game is stored in the repository.
Standard library only, so the browser patcher runs it too.
"""
import colorsys
import importlib
from pathlib import Path


def donor_model(extracted, name):
    """The bytes of a native model file (CHDAT/MMD0..5/<name>.MMD)."""
    for folder in sorted((Path(extracted) / 'CHDAT').glob('MMD*')):
        path = folder / (name + '.MMD')
        if path.is_file():
            return path.read_bytes()
    raise FileNotFoundError(name + '.MMD')


def build(extracted, module):
    """(MMD, TIM) of a species described by `module` (DONOR type, MODEL file name, recolour(tim))."""
    import mmd
    spec = importlib.import_module(module)
    texture = mmd.load_tim(str(Path(extracted) / 'CHDAT' / 'ALLTIM.TIM'), spec.DONOR)
    spec.recolour(texture)
    return donor_model(extracted, spec.MODEL), texture.to_bytes()


def hsv(colour):
    """Palette entry (BGR 5:5:5) -> (hue, saturation, value) in 0..1."""
    return colorsys.rgb_to_hsv((colour & 31) / 31, (colour >> 5 & 31) / 31, (colour >> 10 & 31) / 31)


def pack(colour, r, g, b):
    """Palette entry with the colour (0..1 floats) and the stp bit of `colour`."""
    r, g, b = (min(31, max(0, round(x * 31))) for x in (r, g, b))
    return (colour & 0x8000) | (b << 10) | (g << 5) | r


def grey(colour, value):
    """The entry as a neutral grey of the given value (0..1)."""
    return pack(colour, value, value, value)
