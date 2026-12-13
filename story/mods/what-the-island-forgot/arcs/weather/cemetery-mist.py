# Overdell Cemetery (screen 35): a Kyukimon drifts among the graves while it is misty. The screen has no free slot, so it
# takes the third Soulmon's: in the mist the Kyukimon stands there, in any other weather nobody does. The other two Soulmon
# keep their own coming and going, and recruit as in the original game. It stays away while the departed partner's spirit
# (trigger 635, at night) or the resident challenger Bakemon waits here (arcs/challenges/bakemon.py): that meeting is one
# against one, and the screen's heap has no room for both models.
from dw import *
from dw.base.overdell_cemetery import soulmon6
from ...state import challenger, CH_BAKEMON

mist_kyukimon = take_over(soulmon6, species=Species.Kyukimon, at=(2300, 1900), hp=1500, mp=2400, offense=400, defense=200, speed=200,
                          brain=250, bits=450, autotalk=True, flees=True, still=True,
                          when=weather.mist and not trigger(635) and challenger != CH_BAKEMON)


@mist_kyukimon.on_talk
def visitor_fight():
    fight()       # the open battle every wild Digimon fights; no item after it
