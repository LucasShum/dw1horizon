# Andromon's remodel of a Mamemon on File City's top map (city/file-city-services.py), as the Guardromon of Factorial Town do
# (arcs/factory/remodelling.py): a change of form, one per life, 3000 bits, 40 in 100 MetalMamemon and 10 in 100 Giromon.
# Script 162 holds File City's twelve screens and has no room left (MAP_SCRIPT_BUFFER, 0x3800 bytes in every language and
# font), so Andromon's talk jumps here, to the dispenser's library (script 219), with a Mamemon partner. A library costs no
# memory while the screen runs.
from dw import *
from dw.text import text

lib = script(219)
andromon = entity(7)        # Andromon's slot on screens 168, 169 and 170 (dw.base.file_city_168)
t5 = text.s156.sec5


@lib.section(54, when=pstat(254) == 13)    # the library's argument (engine.arg), set by Andromon's talk with a Mamemon (13) only
def remodel_mamemon():
    raw.set_wreg(w61, 27)    # MetalMamemon
    engine.arg.set(0)
    raw.call_digimon_routine(DigimonRoutine.remodel)        # only asks
    if engine.arg == 2:
        andromon.say(t("remodel.once"))
        return
    andromon.say(t("remodel.fee3000"))
    match choose(a=t5.m0.o0, b=t5.m0.o1):
        case "a":
            if bits < 3000:
                andromon.say(t5.u2)
                return
            take(bits=3000)
            andromon.say(t5.u3)
            roll = random.roll(99)
            if roll <= 9:
                andromon.say(t5.u4)
                hide_hud()
                raw.set_wreg(w61, 41)    # Giromon
                engine.arg.set(1)
                raw.call_digimon_routine(DigimonRoutine.remodel)
                wait(28500)
                tamer.say(t5.u5)
                return
            if roll <= 49:
                andromon.say(t5.u6)
                hide_hud()
                engine.arg.set(1)
                raw.call_digimon_routine(DigimonRoutine.remodel)
                wait(28500)
                tamer.say(t5.u7)
                return
            andromon.say(t5.u8)
            tamer.say(t5.u9)
            andromon.say(t5.u10)
