# Beetle Land (108): the Kuwagamon in slot 1 (not the recruit, which is slot 0).
# A card rival (deck 36, docs/mods/card-duels.md), whatever the story stage.
# Until it is beaten it offers its duel first; "Not now" goes on into its own talk, and pstat 139 (card_duel_result,
# unsaved) = 4 keeps the offer from coming back until the screen loads again.
from dw import *
from dw.text import text
from dw.base.beetle_land_108 import land, kuwagamon1
from ...state import CARD_RIVAL_KUWAGAMON


@kuwagamon1.on_talk(when=pstat(162) != 0 and not trigger(CARD_RIVAL_KUWAGAMON) and pstat(139) != 4)
def card_duel_kuwagamon():
    tamer.say(t("card_duel.offer"))
    if ask(yes=text.s219.sec51.m2.o0, no=text.s219.sec51.m0.o1):
        pstat(138).set(36)
        jump_to_script(219, 52)
    pstat(139).set(4)
    return kuwagamon1.talk()


@land.on_enter(when=pstat(139) == 4)
def card_duel_offer_again():
    pstat(139).set(0)
