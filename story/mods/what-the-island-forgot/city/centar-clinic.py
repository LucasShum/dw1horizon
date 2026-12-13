# The Clinic (213): Mushroomon (Mt. Panorama's Spore Area) sits by the stools, clear of the door (arrival at (1078, 786)).
# Once per game day it gives a mushroom (a roll of 100: 40 3 Digimushroom, 30 5 Digimushroom, 15 2 Happy Mushroom, 10 2 Ice
# Mushroom, 5 1 Deluxe Mushroom); a missed day is lost. A full bag takes nothing and does not use the day.
from dw import *
from dw.base.centar_clinic import clinic, coelamon
from ..state import (challenger, new_challenger, CH_COELAMON, CH_MUSHROOMON, daily_gifts)

mushroomon = clinic.npc(Species.Mushroomon, at=(50, 1150), behaves_like=coelamon, when=recruited(Species.Mushroomon))


TODAY = 88            # scratch: 1 when Mushroomon has given today
LEFT = 89             # scratch: the countdown
SAVED = 87            # scratch: daily_gifts counted down; then today's givers (0-7)
ME = 1                # Mushroomon's mark in daily_gifts (1 Mushroomon, 2 Pumpkinmon, 4 a weather visitor)


def gift_was_today():
    pstat(TODAY).set(0)
    pstat(LEFT).set(clock.day)
    pstat(LEFT).add(1)
    pstat(SAVED).set(daily_gifts)
    while pstat(SAVED) >= 8:
        if pstat(LEFT) == 0:
            break
        pstat(LEFT).sub(1)
        pstat(SAVED).sub(8)
    if pstat(LEFT) == 0 and pstat(SAVED) < 8:
        if pstat(SAVED) == 1 or pstat(SAVED) == 3 or pstat(SAVED) == 5 or pstat(SAVED) == 7:
            pstat(TODAY).set(1)
    else:
        pstat(SAVED).set(0)       # another day: nobody has given yet


def mark_given():
    gift_was_today()
    daily_gifts.set(0)
    pstat(LEFT).set(clock.day)
    pstat(LEFT).add(1)
    while pstat(LEFT) >= 1:
        daily_gifts.add(8)
        pstat(LEFT).sub(1)
    if pstat(SAVED) == 1 or pstat(SAVED) == 3 or pstat(SAVED) == 5 or pstat(SAVED) == 7:
        daily_gifts.add(1)
    if pstat(SAVED) == 2 or pstat(SAVED) == 3 or pstat(SAVED) == 6 or pstat(SAVED) == 7:
        daily_gifts.add(2)
    if pstat(SAVED) == 4 or pstat(SAVED) == 5 or pstat(SAVED) == 6 or pstat(SAVED) == 7:
        daily_gifts.add(4)
    daily_gifts.add(ME)


@mushroomon.on_talk
def talk():
    gift_was_today()
    if pstat(TODAY) == 1:
        say("Ah-choo! Nothing new has grown yet. Come back tomorrow.")
    else:
        say("Ah-choo! Excuse me. These grew from my spores overnight. Take them.")
        roll = random.roll(100)
        if roll < 40:
            give(Item.Digimushrm, 3)
        elif roll < 70:
            give(Item.Digimushrm, 5)
        elif roll < 85:
            give(Item.Happymushrm, 2)
        elif roll < 95:
            give(Item.IceMushrm, 2)
        else:
            give(Item.Deluxmushrm)
        if engine.item_did_not_fit:
            say("Your bag is full. Make some room first.")
        else:
            mark_given()
            if roll < 40:
                narrator.say("Received 3 {item Item.Digimushrm}.")
            elif roll < 70:
                narrator.say("Received 5 {item Item.Digimushrm}.")
            elif roll < 85:
                narrator.say("Received 2 {item Item.Happymushrm}.")
            elif roll < 95:
                narrator.say("Received 2 {item Item.IceMushrm}.")
            else:
                narrator.say("Received a {item Item.Deluxmushrm}.")


# Resident challenges (content/tables/resident-challenges.json): the day one of them is out waiting at its old
# spot, it is not here.
@clinic.on_enter(when=engine.game_beaten)
def challenger_out_coelamon_mushroomon():
    if challenger == CH_COELAMON:
        coelamon.leave()
    if new_challenger == CH_MUSHROOMON:
        mushroomon.leave()
