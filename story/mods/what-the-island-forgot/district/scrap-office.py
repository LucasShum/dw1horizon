# 361, the Scrap Office: Datamon, from Factorial Town, buys and sells what the island throws away (the game's buy/sell menu).
# Pumpkinmon, from the Toy Mansion's nights, gives one hot vegetable once per game day (a roll of 100: 16 each Muscle Yam,
# Calm Berry, Power Fruit, Power Ice, Speed Leaf and Sage Fruit, 4 Deluxe Mushroom); a missed day is lost. A full bag
# takes nothing and does not use the day.
from dw import *
from ..state import new_challenger, CH_DATAMON, CH_PUMPKINMON, daily_gifts

scrap_office = new_screen(361, map="build/what-the-island-forgot-maps/screens/BARR05.MAP")
datamon = scrap_office.npc(Species.Datamon, at=(0, -250), range=0, when=recruited(Species.Datamon))
pumpkinmon = scrap_office.npc(Species.Pumpkinmon, at=(450, -650), range=0, when=recruited(Species.Pumpkinmon))


# Resident challenges (content/tables/resident-challenges.json): the day it is out waiting at its old spot, it is not here.
@scrap_office.on_enter
def challenger_out():
    engine.music_mode.set(0)
    music(28)                     # File City's, as on the city's own screens
    if new_challenger == CH_DATAMON:
        datamon.leave()
    if new_challenger == CH_PUMPKINMON:
        pumpkinmon.leave()


@datamon.on_talk
def talk():
    say("Everything lost ends up in a file. Sell me what you have two of, buy what somebody else had two of.")
    shop(Item.PortPotty, Item.EnemyRepel, Item.EnemyBell, Item.RestPillow, Item.Bandage)


TODAY = 88            # scratch: 1 when Pumpkinmon has given today
LEFT = 89             # scratch: the countdown
SAVED = 87            # scratch: daily_gifts counted down; then today's givers (0-7)
ME = 2                # Pumpkinmon's mark in daily_gifts (1 Mushroomon, 2 Pumpkinmon, 4 a weather visitor)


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
        if pstat(SAVED) == 2 or pstat(SAVED) == 3 or pstat(SAVED) == 6 or pstat(SAVED) == 7:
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


@pumpkinmon.on_talk
def talk():
    gift_was_today()
    if pstat(TODAY) == 1:
        say("One treat a day, or it is not a treat. Come back tomorrow.")
    else:
        say("Trick or treat! Here is today's treat.")
        roll = random.roll(100)
        if roll < 16:
            give(Item.MuscleYam)
        elif roll < 32:
            give(Item.CalmBerry)
        elif roll < 48:
            give(Item.PowerFruit)
        elif roll < 64:
            give(Item.PowerIce)
        elif roll < 80:
            give(Item.SpeedLeaf)
        elif roll < 96:
            give(Item.SageFruit)
        else:
            give(Item.Deluxmushrm)
        if engine.item_did_not_fit:
            say("Your bag is full. Make some room first.")
        else:
            mark_given()
            if roll < 16:
                narrator.say("Received a {item Item.MuscleYam}.")
            elif roll < 32:
                narrator.say("Received a {item Item.CalmBerry}.")
            elif roll < 48:
                narrator.say("Received a {item Item.PowerFruit}.")
            elif roll < 64:
                narrator.say("Received a {item Item.PowerIce}.")
            elif roll < 80:
                narrator.say("Received a {item Item.SpeedLeaf}.")
            elif roll < 96:
                narrator.say("Received a {item Item.SageFruit}.")
            else:
                narrator.say("Received a {item Item.Deluxmushrm}.")
