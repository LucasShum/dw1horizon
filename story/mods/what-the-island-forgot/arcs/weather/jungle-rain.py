# Tropical Jungle (screen 11): a Gekomon comes out to sing while it rains.
from dw import *
from dw.base.tropical_jungle_11 import jungle

rain_gekomon = jungle.npc(Species.Gekomon, at=(350, -1150), hp=1800, mp=2200, offense=400, defense=220, speed=100, brain=150, bits=500,
                            autotalk=True, still=True, when=weather.rain)
