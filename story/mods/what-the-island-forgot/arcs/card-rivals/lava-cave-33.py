# Lava Cave (33): the first DemiMeramon.
# A card rival (deck 31, docs/mods/card-duels.md), whatever the story stage.
# Until it is beaten it offers its duel first; "Not now" goes on into its own talk, and pstat 139 (card_duel_result,
# unsaved) = 4 keeps the offer from coming back until the screen loads again.
from dw import *
from dw.text import text
from dw.base.lava_cave_33 import cave, demimeramon0
from ...state import CARD_RIVAL_DEMIMERAMON


@demimeramon0.on_talk(when=pstat(162) != 0 and not trigger(CARD_RIVAL_DEMIMERAMON) and pstat(139) != 4)
def card_duel_demimeramon():
    tamer.say(t("card_duel.offer"))
    if ask(yes=text.s219.sec51.m2.o0, no=text.s219.sec51.m0.o1):
        pstat(138).set(31)
        jump_to_script(219, 52)
    pstat(139).set(4)
    return demimeramon0.talk()


@cave.on_enter(when=pstat(139) == 4)
def card_duel_offer_again():
    pstat(139).set(0)
