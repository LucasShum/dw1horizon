# Digimon Curling (235, script 191): Penguinmon, at the rink, is card rival 1 (deck 17, docs/mods/card-duels.md). Until it is
# beaten it offers its duel first; "Not now" goes on into its own talk (the match, the cups), and pstat 139
# (card_duel_result, unsaved) = 4 keeps the offer from coming back until the screen loads again. Slot 0 is Penguinmon while
# curling_opponent is 0 (1 is the other team).
from dw import *
from dw.names import *
from dw.text import text
from dw.base.digimon_curling import curling, slot1
from ..state import CARD_RIVAL_PENGUINMON


@slot1.on_talk(when=curling_opponent == 0 and recruited(Species.Penguinmon) and pstat(162) != 0
                     and not trigger(CARD_RIVAL_PENGUINMON) and pstat(139) != 4)
def card_duel_penguinmon():
    tamer.say(t("card_duel.offer"))
    if ask(yes=text.s219.sec51.m2.o0, no=text.s219.sec51.m0.o1):
        pstat(138).set(17)
        jump_to_script(219, 52)
    pstat(139).set(4)
    return slot1.talk()


@curling.on_enter(when=pstat(139) == 4)
def card_duel_offer_again():
    pstat(139).set(0)
