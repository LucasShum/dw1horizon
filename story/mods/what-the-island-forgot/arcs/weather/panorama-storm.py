# Mt. Panorama Plains (screen 19): a Thundermon rides in with the storm.
from dw import *
from dw.base.mt_panorama_plains import plains

storm_thundermon = plains.npc(Species.Thundermon, at=(3550, -50), hp=1700, mp=2400, offense=420, defense=200, speed=185, brain=175, bits=450,
                                autotalk=True, still=True, when=weather.storm)
