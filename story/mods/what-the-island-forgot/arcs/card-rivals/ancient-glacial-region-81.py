# Ancient Glacial Region (81): Monochromon and Saberdramon, card rivals once the game is beaten (decks 37 and 38, the
# hardest; docs/mods/card-duels.md).
# Until it is beaten it offers its duel first; "Not now" goes on into its own talk, and pstat 139 (card_duel_result,
# unsaved) = 4 keeps the offer from coming back until the screen loads again.
from dw import *
from dw.text import text
from dw.base.ancient_glacial_region_81 import region, monochromon, saberdramon
from ...state import CARD_RIVAL_MONOCHROMON, CARD_RIVAL_SABERDRAMON


@monochromon.on_talk(when=engine.game_beaten and pstat(162) != 0 and not trigger(CARD_RIVAL_MONOCHROMON) and pstat(139) != 4)
def card_duel_monochromon():
    tamer.say(t("card_duel.offer"))
    if ask(yes=text.s219.sec51.m2.o0, no=text.s219.sec51.m0.o1):
        pstat(138).set(37)
        jump_to_script(219, 52)
    pstat(139).set(4)
    return monochromon.talk()


@saberdramon.on_talk(when=engine.game_beaten and pstat(162) != 0 and not trigger(CARD_RIVAL_SABERDRAMON) and pstat(139) != 4)
def card_duel_saberdramon():
    tamer.say(t("card_duel.offer"))
    if ask(yes=text.s219.sec51.m2.o0, no=text.s219.sec51.m0.o1):
        pstat(138).set(38)
        jump_to_script(219, 52)
    pstat(139).set(4)
    return saberdramon.talk()


@region.on_enter(when=pstat(139) == 4)
def card_duel_offer_again():
    pstat(139).set(0)
