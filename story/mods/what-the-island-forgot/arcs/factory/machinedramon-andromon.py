# 157, Factorial Town: while the rebuilt Machinedramon waits next door (machinedramon.py; NEW DIGIMON on), Andromon
# tells of it; otherwise the game's own talk.
from dw import *
from dw.names import *
from dw.base.factorial_town_157 import andromon


@andromon.on_talk(when=trigger(50) and factory_giromon_beaten and garurumon_promise_days >= 20)
def machinedramon_rebuilt():
    raw.call_digimon_routine(DigimonRoutine.new_digimon_check)
    if engine.arg == 0:
        return andromon.base_talk()
    face(tamer)
    say("Warning. The machines in the computer room have rebuilt Machinedramon.",
        "It waits behind the door of the next room. Be careful.")
