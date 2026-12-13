# Mt. Panorama Spore Area (screen 21): a Soulmon drifts through the mist.
from dw import *
from dw.base.mt_panorama_spore_area_21 import area

mist_soulmon = area.npc(Species.Soulmon, at=(1350, 150), hp=1500, mp=2400, offense=400, defense=200, speed=200, brain=250, bits=450,
                        autotalk=True, flees=True, still=True, when=weather.mist)
