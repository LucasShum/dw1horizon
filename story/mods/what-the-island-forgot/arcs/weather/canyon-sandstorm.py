# Great Canyon Top Area (screen 37): a Golemon walks the canyon in a sandstorm.
from dw import *
from dw.base.great_canyon_top_area_37 import area

sandstorm_golemon = area.npc(Species.Golemon, at=(-450, 450), hp=2000, mp=2300, offense=450, defense=280, speed=100, brain=100, bits=600,
                              autotalk=True, still=True, when=weather.sandstorm)
