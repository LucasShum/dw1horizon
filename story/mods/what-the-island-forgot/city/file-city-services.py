# File City's top map (script 162): two residents who had nothing to do. Sukamon, at night, sweeps the island's poop for
# 1000 bits; Andromon, on the days it comes by, remodels a Mamemon as the Guardromon of Factorial Town do, in their words.
# Palmon and Andromon are card rivals too (docs/mods/card-duels.md): each offers its duel here until it is beaten.
from dw import *
from dw.names import *
from dw.text import text
from dw.base.file_city_168 import andromon, sukamon, city_168, kokatorimon, slot6
from ..state import challenger, CH_KOKATORIMON, CARD_RIVAL_PALMON, CARD_RIVAL_ANDROMON

t5 = text.s156.sec5

@sukamon.on_talk(when=recruited(Species.Sukamon))
def sweep():
    say("Poop, poop, everywhere! For 1000 Bits I'll clean up the whole island.")
    if not ask(yes="Clean it up", no="No thanks"):
        return
    if bits < 1000:
        say(t5.u2)
        return
    take(bits=1000)
    raw.call_digimon_routine(DigimonRoutine.clear_poop)
    say("All gone! Not a single pile left on the island.")

@andromon.on_talk(when=recruited(Species.Andromon))
def remodel():
    # as the Guardromon's (arcs/factory/remodelling.py): a change of form, one per life, 3000 bits, 40 in 100 MetalMamemon
    # and 10 in 100 Giromon
    if partner.species != Species.Mamemon:
        say(text.s162.sec7.u0)
        # card rival 6 (deck 22), until it is beaten: the offer, in the dispenser's library (script 219 section 53,
        # city/card-duel-offer.py: script 162 has no room for its words)
        if pstat(162) != 0 and not trigger(CARD_RIVAL_ANDROMON):
            pstat(138).set(22)
            jump_to_script(219, 53)
        return
    raw.set_wreg(w61, 27)    # MetalMamemon
    engine.arg.set(0)
    raw.call_digimon_routine(DigimonRoutine.remodel)        # only asks
    if engine.arg == 2:
        say(t("remodel.once"))
        return
    say(t("remodel.fee3000"))
    match choose(a=t5.m0.o0, b=t5.m0.o1):
        case "a":
            if bits < 3000:
                say(t5.u2)
                return
            take(bits=3000)
            say(t5.u3)
            roll = random.roll(99)
            if roll <= 9:
                say(t5.u4)
                hide_hud()
                raw.set_wreg(w61, 41)    # Giromon
                engine.arg.set(1)
                raw.call_digimon_routine(DigimonRoutine.remodel)
                wait(28500)
                tamer.say(t5.u5)
                return
            if roll <= 49:
                say(t5.u6)
                hide_hud()
                engine.arg.set(1)
                raw.call_digimon_routine(DigimonRoutine.remodel)
                wait(28500)
                tamer.say(t5.u7)
                return
            say(t5.u8)
            tamer.say(t5.u9)
            say(t5.u10)


# Resident challenges (content/tables/resident-challenges.json): the day Kokatorimon is out waiting at its old
# spot, it is not here.
@city_168.on_enter(when=engine.game_beaten)
def challenger_out_kokatorimon():
    if challenger == CH_KOKATORIMON:
        kokatorimon.leave()


# Card rival 0, the farm seat (docs/mods/card-duels.md): whoever keeps the meat farm, Palmon (deck 16) until Vegiemon comes,
# then Vegiemon (deck 25; slot 6 is Vegiemon's on screens 170/173/176/179). Both share bit 0: beating either counts. Until it
# is beaten it offers its duel first, in the dispenser's library (script 219 section 53, city/card-duel-offer.py: script 162
# has no room for the words, and section 53 picks Vegiemon's deck); "Not now" sets pstat 139 (card_duel_result, unsaved) = 4
# and jumps back to this talk (section 11), which then goes on into the farmer's own, and the offer stays away until the
# screen loads again.
@slot6.on_talk(when=(recruited(Species.Palmon) or recruited(Species.Vegiemon)) and pstat(162) != 0
                     and not trigger(CARD_RIVAL_PALMON) and pstat(139) != 4)
def card_duel_palmon():
    pstat(138).set(16)
    jump_to_script(219, 53)


@city_168.on_enter(when=pstat(139) == 4)
def card_duel_offer_again():
    pstat(139).set(0)
