# The Restaurant (214, the first kitchen): Kiwimon, found lost in the Galleries, stays near the food and sells the two meats it
# likes best: Moldy Meat and Steak (arcs/residents/kiwimon.py says why it only comes once Myotismon is freed).
from dw import *
from dw.names import *
from dw.text import text
from dw.base.restaurant_214 import restaurant, cook
from ..state import new_challenger, CH_KIWIMON, CARD_RIVAL_MERAMON

kiwimon = restaurant.npc(Species.Kiwimon, at=(300, -800), when=recruited(Species.Kiwimon))


@kiwimon.on_talk
def talk():
    say("I came for one {item Item.MoldyMeat} and stayed for the kitchen. Now I cook. I taste everything first, of course.")
    shop(Item.MoldyMeat, Item.Steak)


# Resident challenges (content/tables/resident-challenges.json): the day Kiwimon is out waiting at its old
# spot, it is not here.
@restaurant.on_enter(when=engine.game_beaten)
def challenger_out_kiwimon():
    if new_challenger == CH_KIWIMON:
        kiwimon.leave()

# Card rival 2 (deck 18, docs/mods/card-duels.md): Meramon, when it is the cook (restaurant_chef 0) and past its first-meeting
# line. Until it is beaten, the counter offers its duel first; "Not now" goes on into the base's counter (the
# menu), and pstat 139 (card_duel_result, unsaved) = 4 keeps the offer from coming back until the screen loads again.
@restaurant.on_use(1, when=recruited(Species.Meramon) and restaurant_chef == 0 and restaurant_chef_met.meramon
                          and pstat(162) != 0 and not trigger(CARD_RIVAL_MERAMON) and pstat(139) != 4)
def card_duel_meramon():
    tamer.face(cook)
    cook.face(tamer)
    tamer.say(t("card_duel.offer"))
    if ask(yes=text.s219.sec51.m2.o0, no=text.s219.sec51.m0.o1):
        pstat(138).set(18)
        jump_to_script(219, 52)
    pstat(139).set(4)


@restaurant.on_enter(when=pstat(139) == 4)
def card_duel_offer_again():
    pstat(139).set(0)
