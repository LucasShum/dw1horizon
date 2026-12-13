# Trash Mountain (165): one of the Sukamon.
# A card rival (deck 32, docs/mods/card-duels.md), whatever the story stage.
# Until it is beaten it offers its duel first; "Not now" goes on into its own talk, and pstat 139 (card_duel_result,
# unsaved) = 4 keeps the offer from coming back until the screen loads again.
from dw import *
from dw.text import text
from dw.base.trash_mountain_165 import mountain, sukamon3
from ...state import CARD_RIVAL_SUKAMON


@sukamon3.on_talk(when=pstat(162) != 0 and not trigger(CARD_RIVAL_SUKAMON) and pstat(139) != 4)
def card_duel_sukamon():
    tamer.say(t("card_duel.offer"))
    if ask(yes=text.s219.sec51.m2.o0, no=text.s219.sec51.m0.o1):
        pstat(138).set(32)
        jump_to_script(219, 52)
    pstat(139).set(4)
    return sukamon3.talk()


@mountain.on_enter(when=pstat(139) == 4)
def card_duel_offer_again():
    pstat(139).set(0)
