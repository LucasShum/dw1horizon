# Great Canyon Top Area (screen 37): a Mummymon walks the canyon in a sandstorm.
from dw import *
from dw.base.great_canyon_top_area_37 import area

sandstorm_mummymon = area.npc(Species.Mummymon, at=(-450, 450), hp=3000, mp=3000, offense=450, defense=300, speed=150, brain=150, bits=900,
                                autotalk=True, still=True, when=weather.sandstorm)
