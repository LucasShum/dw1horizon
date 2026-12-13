# A card rival's offer of its duel (docs/mods/card-duels.md), for the rivals of File City's top map (the farm seat, Palmon
# or Vegiemon, and Andromon):
# script 162 has no room for the words in every language, so their talks set pstat 138 (card_duel_rival) and jump here, to
# the dispenser's library (script 219, its duel in section 52). A library costs no memory while the screen runs.
from dw import *
from dw.text import text

lib = script(219)


@lib.section(53, when=pstat(138) >= 16)    # set by the rival's talk that jumps here
def card_duel_offer():
    if pstat(138) == 16 and recruited(Species.Vegiemon):    # Vegiemon keeps the farm now: its deck (25)
        pstat(138).set(25)
    tamer.say(t("card_duel.offer"))
    if ask(yes=text.s219.sec51.m2.o0, no=text.s219.sec51.m0.o1):
        jump_to_script(219, 52)
    # "Not now": the offer stays away until the screen loads again (pstat 139, card_duel_result, unsaved); the farmer's talk
    # (script 162 section 11) goes on into its own, Andromon's had already ended
    pstat(139).set(4)
    if pstat(138) == 16 or pstat(138) == 25:
        jump_to_script(162, 11)
