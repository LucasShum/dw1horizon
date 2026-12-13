# Green Gym 112: the game's residents here who go out as challengers after the ending.
from dw import *
from dw.text import text
from dw.base.green_gym import gym, kabuterimon, kuwagamon, koromon
from ..state import challenger, CH_KABUTERIMON, CH_KUWAGAMON, CARD_RIVAL_KOROMON


# Resident challenges (content/tables/resident-challenges.json): the day one of them is out waiting at its old
# spot, it is not here.
@gym.on_enter(when=engine.game_beaten)
def challenger_out_kabuterimon_kuwagamon():
    if challenger == CH_KABUTERIMON:
        kabuterimon.leave()
    if challenger == CH_KUWAGAMON:
        kuwagamon.leave()


# Card rival (deck 29, docs/mods/card-duels.md): Koromon, at the Green Gym. Until it is beaten it offers its duel first; "Not now" goes
# on into its own talk, and pstat 139 (card_duel_result, unsaved) = 4 keeps the offer away until the screen loads again.
@koromon.on_talk(when=pstat(162) != 0 and not trigger(CARD_RIVAL_KOROMON) and pstat(139) != 4)
def card_duel_koromon():
    tamer.say(t("card_duel.offer"))
    if ask(yes=text.s219.sec51.m2.o0, no=text.s219.sec51.m0.o1):
        pstat(138).set(29)
        jump_to_script(219, 52)
    pstat(139).set(4)
    return koromon.talk()


@gym.on_enter(when=pstat(139) == 4)
def card_duel_offer_again():
    pstat(139).set(0)
