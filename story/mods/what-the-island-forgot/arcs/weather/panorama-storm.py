# Mt. Panorama Plains (screen 19): a Thundermon rides in with the storm.
from dw import *
from dw.base.mt_panorama_plains import plains
from ...state import daily_gifts

storm_thundermon = plains.npc(Species.Thundermon, at=(3550, -50), hp=1700, mp=2400, offense=420, defense=200, speed=185, brain=175, bits=450,
                                autotalk=True, flees=True, still=True, when=weather.storm)


# The visitor fights as any wild Digimon; the first win of a game day also gives a stat item. The day's one stat item is
# shared by all the weather visitors, and counted in daily_gifts with Mushroomon and Pumpkinmon (see state.py).
TODAY = 88            # scratch: 1 when a weather visitor has given today
LEFT = 89             # scratch: the countdown
SAVED = 87            # scratch: daily_gifts counted down; then today's givers (0-7)
ME = 4                # A weather visitor's mark in daily_gifts (1 Mushroomon, 2 Pumpkinmon, 4 a weather visitor)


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
        if pstat(SAVED) == 4 or pstat(SAVED) == 5 or pstat(SAVED) == 6 or pstat(SAVED) == 7:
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


@storm_thundermon.on_talk
def visitor_fight():
    if fight(storm_thundermon) == "won":
        gift_was_today()
        if pstat(TODAY) == 0 and random.chance(15):
            give(Item.SpeedLeaf)
            if engine.item_did_not_fit:
                narrator.say("Your bag is full. Make some room first.")
            else:
                mark_given()
                narrator.say("Received a {item Item.SpeedLeaf}.")
