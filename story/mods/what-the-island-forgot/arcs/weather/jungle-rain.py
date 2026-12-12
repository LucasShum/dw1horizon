# Tropical Jungle (screen 11): a Crabmon comes out of the water while it rains.
from dw import *
from dw.base.tropical_jungle_11 import jungle

rain_crabmon = jungle.npc(Species.Crabmon, at=(350, -1150), hp=1500, mp=2300, offense=420, defense=220, speed=100, brain=150, bits=500,
                            autotalk=True, still=True, when=weather.rain)
