# Jijimon's house (206): Monzaemon's home in the city.
from dw import *
from dw.text import text
from dw.base.jijimons_house_206 import house, monzaemon
from ..state import challenger, CH_MONZAEMON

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
    if partner.species != Species.Numemon:
        return monzaemon.talk()
    tamer.say(zipper.u1)
    hide_hud()
    engine.arg.set(14)
    raw.call_digimon_routine(DigimonRoutine.forced_evolution)
    wait(28500)
    tamer.say(zipper.u3)
