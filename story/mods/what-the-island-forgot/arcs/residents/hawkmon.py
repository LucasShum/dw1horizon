# The Great Canyon Entrance 36 (the bridge's heap cannot hold a fourth model with Birdramon's scene, and no spot on the
# top area keeps a walkable path):
# Hawkmon watches everything and joins if asked. No fight. Its home is Birdra Transport (city/birdra-transport.py).
# It is only on the ledge once Birdramon has joined the city and the news board (arcs/news/board.py) has told of it;
# `when` only governs the wild spawn, so a Hawkmon already in the city (an older save) is not touched. Joining clears
# the news flag, so `when` stays one `or` (a MAPHEAD IF cannot mix `and` and `or`).
from dw import *
from ...state import news_hawkmon, new_challenger, new_challenge_tried, CHALLENGE_ARMED, CHALLENGE_BEATEN, CH_HAWKMON

ledge = screen(Screen.great_canyon_entrance)
hawkmon = ledge.npc(Species.Hawkmon, at=(1200, -450), hp=580, mp=660, offense=115, defense=80, speed=110, brain=90, range=0, still=True, when=news_hawkmon and clock.hour >= 5 and clock.hour < 8, alone=news_hawkmon)
# The post-game challenger is a second copy, on the ledge all day (a mixed and/or does not fit one MAPHEAD IF).
challenger = ledge.npc(Species.Hawkmon, at=(1200, -450), hp=580, mp=660, offense=115, defense=80, speed=110, brain=90, range=0, still=True, when=new_challenger == CH_HAWKMON, alone=new_challenger == CH_HAWKMON)


# Resident challenges (content/tables/resident-challenges.json): once the game is beaten, the day Hawkmon is the challenger
# and has not been beaten yet it waits here, stronger; any other day it is home (city/birdra-transport.py).

@challenger.on_talk
def challenge_hawkmon():
    if new_challenge_tried:
        say(t("hawkmon.challenge.retry"))
    else:
        say(t("hawkmon.challenge.intro1"), t("hawkmon.challenge.intro2"))
    say(t("challenge.noitems"))
    if ask(yes=t("challenge.yes"), no=t("challenge.no")):
        new_challenge_tried.set()
        pstat(CHALLENGE_ARMED).set(2)
        if fight(challenger, escape=False) == "won":       # a lost one wakes the tamer at Jijimon's: it waits here all day
            say(t("hawkmon.challenge.won"))
            give(Item.HawkRadish)
            give(bits=1500)
            narrator.say(t("hawkmon.challenge.reward"))
            new_challenger.add(CHALLENGE_BEATEN)
            run(-1200, -1150)
            leave()


@hawkmon.on_talk
def talk():
    say("I see everything from up here. Nobody ever asks.")
    tamer.say("Then I'm asking. What do you see?")
    say("Far off, File City. New roofs every week, and nobody keeping watch over them.")
    if ask(yes="It needs a lookout", no="It's fine as it is"):
        say("A lookout. Yes. I thought nobody would ever say it.")
        news_hawkmon.clear()
        walk_away(2150, -450, looks=3)    # runs east across the open ground, as the game's recruits do, then leaves
        send_to_city(line="Hawkmon joined the city!", species=Species.Hawkmon, camera=False)
    else:
        say("I'll be here. I see everything, remember.")
