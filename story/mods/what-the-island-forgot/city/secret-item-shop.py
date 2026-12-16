# The Secret Item Shop (217): Phantomon, from the Grey Lord's Mansion's nights, lives here beside Ninjamon. It sells nothing:
# it knows how much life the partner has left, and a line cannot print a number, so it says it in bands of the remaining hours.
from dw import *
from dw.base.secret_item_shop import shop_ as secret_shop, ninjamon
from ..state import challenger, new_challenger, CH_NINJAMON, CH_PHANTOMON

phantomon = secret_shop.npc(Species.Phantomon, at=(550, 450), behaves_like=ninjamon, when=recruited(Species.Phantomon))


@phantomon.on_talk
def talk():
    say("I carry things for those who no longer need them. Let me see how much time your partner has.")
    if partner.lifetime >= 240:
        say("Your partner has more than ten days left. A long road.")
    elif partner.lifetime >= 120:
        say("Your partner has between five and ten days left.")
    elif partner.lifetime >= 48:
        say("Your partner has only a few days left. Make them count.")
    else:
        say("Your partner has less than two days left. I will see you both soon.")


# Resident challenges (content/tables/resident-challenges.json): the day one of them is out waiting at its old
# spot, it is not here.
@secret_shop.on_enter(when=engine.game_beaten)
def challenger_out_ninjamon_phantomon():
    if challenger == CH_NINJAMON:
        ninjamon.leave()
    if new_challenger == CH_PHANTOMON:
        phantomon.leave()
