# Freezeland (screen 89): a Sorcermon is out in the blizzard.
from dw import *
from dw.base.freezeland_89 import freezeland

blizzard_sorcermon = freezeland.npc(Species.Sorcermon, at=(-150, -150), hp=2600, mp=3600, offense=600, defense=300, speed=205, brain=180, bits=700,
                                    autotalk=True, still=True, when=weather.blizzard)
