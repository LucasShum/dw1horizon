# Item Keeper 211: the game's residents here who go out as challengers after the ending.
from dw import *
from dw.text import text
from dw.base.item_keeper import keeper, nanimon, poyomon
from ..state import challenger, CH_NANIMON, CARD_RIVAL_POYOMON


# Resident challenges (content/tables/resident-challenges.json): the day Nanimon is out waiting at its old
# spot, it is not here.
@keeper.on_enter(when=engine.game_beaten)
def challenger_out_nanimon():
    if challenger == CH_NANIMON:
        nanimon.leave()


# Card rival (deck 27, docs/mods/card-duels.md): Poyomon, at the Item Keeper. Until it is beaten it offers its duel first; "Not now" goes
# on into its own talk, and pstat 139 (card_duel_result, unsaved) = 4 keeps the offer away until the screen loads again.
@poyomon.on_talk(when=pstat(162) != 0 and not trigger(CARD_RIVAL_POYOMON) and pstat(139) != 4)
def card_duel_poyomon():
    tamer.say(t("card_duel.offer"))
    if ask(yes=text.s219.sec51.m2.o0, no=text.s219.sec51.m0.o1):
        pstat(138).set(27)
        jump_to_script(219, 52)
    pstat(139).set(4)
    return poyomon.talk()


@keeper.on_enter(when=pstat(139) == 4)
def card_duel_offer_again():
    pstat(139).set(0)
