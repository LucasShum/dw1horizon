# Jijimon's house (206): Monzaemon's home in the city.
from dw import *
from dw.text import text
from dw.base.jijimons_house_206 import house, monzaemon, botamon
from ..state import challenger, CH_MONZAEMON, CARD_RIVAL_MONZAEMON, CARD_RIVAL_BOTAMON

zipper = text.s139.sec81            # the Costume House's own scene: u1 finds the zipper, u3 sees the new form


# Resident challenges (content/tables/resident-challenges.json): the day Monzaemon is out waiting at its old spot,
# it is not here.
@house.on_enter(when=engine.game_beaten)
def challenger_out_monzaemon():
    if challenger == CH_MONZAEMON:
        monzaemon.leave()


# The costume stands here once Monzaemon has joined, and a Numemon can still get in: the Costume House's scene after
# the toy story (docs/mods/balance.md 6.2), with its lines. With any other partner it is the house's own line. (The
# costume is only here with Monzaemon in the city, so the guard always holds: the partner is tested as the line runs.)
@monzaemon.on_talk(when=recruited(Species.Monzaemon), scene=True)
def numemon_wears_it():
    # Card rival 7 (deck 23, docs/mods/card-duels.md): until it is beaten it offers its duel first; "Not now" goes on into
    # the talk below, and pstat 139 (card_duel_result, unsaved) = 4 keeps the offer away until the screen loads again.
    if pstat(162) != 0 and not trigger(CARD_RIVAL_MONZAEMON) and pstat(139) != 4:
        tamer.say(t("card_duel.offer"))
        if ask(yes=text.s219.sec51.m2.o0, no=text.s219.sec51.m0.o1):
            pstat(138).set(23)
            jump_to_script(219, 52)
        pstat(139).set(4)
    if partner.species != Species.Numemon:
        return monzaemon.base_talk()
    tamer.say(zipper.u1)
    hide_hud()
    engine.arg.set(14)
    raw.call_digimon_routine(DigimonRoutine.forced_evolution)
    wait(28500)
    tamer.say(zipper.u3)


@house.on_enter(when=pstat(139) == 4)
def card_duel_offer_again():
    pstat(139).set(0)


# Card rival (deck 26, docs/mods/card-duels.md): Botamon, in Monzaemon's room (the reset above serves it too). Until it is beaten it offers its duel first; "Not now" goes
# on into its own talk, and pstat 139 (card_duel_result, unsaved) = 4 keeps the offer away until the screen loads again.
@botamon.on_talk(when=pstat(162) != 0 and not trigger(CARD_RIVAL_BOTAMON) and pstat(139) != 4)
def card_duel_botamon():
    tamer.say(t("card_duel.offer"))
    if ask(yes=text.s219.sec51.m2.o0, no=text.s219.sec51.m0.o1):
        pstat(138).set(26)
        jump_to_script(219, 52)
    pstat(139).set(4)
    return botamon.talk()
