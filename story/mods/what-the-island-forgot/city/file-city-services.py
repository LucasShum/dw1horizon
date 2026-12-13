# File City's top map (script 162): two residents who had nothing to do. Sukamon, at night, sweeps the island's poop for
# 1000 bits; Andromon, on the days it comes by, remodels a Mamemon as the Guardromon of Factorial Town do, in their words.
from dw import *
from dw.names import *
from dw.text import text
from dw.base.file_city_168 import andromon, sukamon, city_168, kokatorimon
from ..state import challenger, CH_KOKATORIMON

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
