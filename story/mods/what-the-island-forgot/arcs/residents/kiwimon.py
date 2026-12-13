# The Flooded Gallery 342: Kiwimon got lost in the Galleries and will not move until somebody feeds it. A Moldy Meat, consumed
# (it likes its meat well aged).
# No fight. It cooks at the Restaurant (city/restaurant-214.py, city/restaurant-215.py). It is there only once Myotismon
# is freed: Kiwimon sells Moldy Meat and Steak in the city, and a Steak bought earlier would free Myotismon on
# the first talk (his script checks for it before it checks whether you have met him), skipping his quest. The news board
# (arcs/news/board.py) tells the tamer it is missing, for a player who has already walked the Galleries.
from dw import *
from dw.names import myotismon_freed

flooded = new_screen(342, map="build/what-the-island-forgot-maps/screens/MINE03.MAP")
# Few and slow wilds (early-game.py's Galleries plan): one Goblimon, one Psychemon.
flooded_goblin = flooded.npc(Species.Goblimon, at=(-350, -850), hp=400, mp=800, offense=160, defense=70, speed=50, brain=50, bits=300)
flooded_psychemon = flooded.npc(Species.Psychemon, at=(250, 50), hp=900, mp=2300, offense=340, defense=200, speed=240, brain=200, bits=300)
kiwimon = flooded.npc(Species.Kiwimon, at=(1700, 250), range=0, still=True, when=myotismon_freed and not recruited(Species.Kiwimon))


@kiwimon.on_talk
def talk():
    say("I'm not moving. I'm too hungry to move. Is that meat I smell?")
    if has(Item.MoldyMeat):
        if ask(yes="Give it a {item Item.MoldyMeat}", no=t("kiwimon.refuse")):
            take(Item.MoldyMeat)
            say("Finally, someone who understands food.")
            walk_away(2450, -800, looks=3)      # out by the east mouth
            send_to_city(line="Kiwimon joined the city!", species=Species.Kiwimon, camera=False)
    else:
        say("No? Then come back with a {item Item.MoldyMeat}. I'll be here. I told you, I'm not moving.")


# Screens with scene handlers have empty default talk sections; wild encounters need their own handlers.
@flooded_goblin.on_talk
def fight_goblimon():
    say(t("wild.goblimon"))
    fight()


@flooded_psychemon.on_talk
def fight_psychemon():
    say(t("wild.psychemon"))
    fight()
