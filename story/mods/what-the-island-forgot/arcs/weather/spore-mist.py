# Mt. Panorama Spore Area (screen 21): a Soulmon drifts through the mist.
from dw import *
from dw.base.mt_panorama_spore_area_21 import area

mist_soulmon = area.npc(Species.Soulmon, at=(1350, 150), hp=2200, mp=2400, offense=450, defense=240, speed=200, brain=250, bits=600,
                        autotalk=True, still=True, when=weather.mist)
