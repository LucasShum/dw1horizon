# Overdell Cemetery 35: Bakemon, on the stone path below the stairs (the grass where it was recruited in the original game
# still holds that Bakemon until then); it lives in the city (city/lower-city.py).
from dw import *
from ...state import challenger, challenge_tried, CHALLENGE_ARMED, CHALLENGE_BEATEN, CH_BAKEMON

site = screen(Screen.overdell_cemetery)


# Resident challenges (content/tables/resident-challenges.json): once the game is beaten, the day Bakemon is the challenger
# and has not been beaten yet it waits here, stronger; any other day it is home.
#
# The departed partner (docs/mods/departed-partner.md): the screen has no NPC slot left, so the spirit of the last partner
# that died is this same NPC. The C side keeps the dead partner as a VS registration and sets engine.departed_waits
# (trigger 634); from then on, at night (20:00 to 5:00), it waits here (on a map load the engine sets
# engine.departed_out, trigger 635, then: the screen's setup has little room for the whole test), and the engine loads
# this NPC with the species the partner was (npcSpeciesType). The night comes first: on a day Bakemon is the
# challenger, Bakemon is here by day.
# departed_spirit says whether the NPC standing here was loaded as the partner (p111 = 1) and makes {partner} its name
# until departed_close, with its level in p115 and its highest stat in p116. Armed with 3, the battle gives it that
# registration's stats and techniques.
bakemon = site.npc(Species.Bakemon, at=(250, 1750), hp=3750, mp=3500, offense=470, defense=240, speed=290, brain=200, bits=300, range=0, still=True,
                   when=trigger(635) or challenger == CH_BAKEMON,
                   alone=trigger(635) or challenger == CH_BAKEMON)

@bakemon.on_talk
def challenge_bakemon():
    call(Routine.departed_spirit)
    if pstat(111) == 1:
        narrator.say(t("departed.spirit.intro1"), t("departed.spirit.intro2"))
        call(Routine.departed_close)
        narrator.say(t("challenge.noitems"))
        if ask(yes=t("departed.spirit.yes"), no=t("departed.spirit.no")):
            pstat(CHALLENGE_ARMED).set(3)
            if fight(bakemon, escape=False) == "won":       # a lost one wakes the tamer at Jijimon's: it waits here every night
                call(Routine.departed_spirit)
                narrator.say(t("departed.spirit.won1"), t("departed.spirit.won2"))
                # what it leaves, by the level it had (p115) and its highest stat (p116): a Rookie 1500 bits, a Champion
                # 2500 and a chip of that stat, an Ultimate 4000 and two, a Mega 6000 and three; a younger one nothing.
                # p117 and p118 are scratch for the line: the bits in hundreds and how many chips
                if pstat(115) == 3:
                    give(bits=1500)
                    pstat(117).set(15)
                    narrator.say(t("departed.spirit.left.bits"))
                elif pstat(115) >= 4:
                    if pstat(115) == 4:
                        give(bits=2500)
                        pstat(117).set(25)
                        pstat(118).set(1)
                    elif pstat(115) == 5:
                        give(bits=4000)
                        pstat(117).set(40)
                        pstat(118).set(2)
                    else:
                        give(bits=6000)
                        pstat(117).set(60)
                        pstat(118).set(3)
                    if pstat(116) == 0:
                        give(Item.OffChip)
                        if not trigger(0):
                            if pstat(118) >= 2:
                                give(Item.OffChip)
                            if pstat(118) >= 3:
                                give(Item.OffChip)
                            narrator.say(t("departed.spirit.left.off"))
                    elif pstat(116) == 1:
                        give(Item.DefChip)
                        if not trigger(0):
                            if pstat(118) >= 2:
                                give(Item.DefChip)
                            if pstat(118) >= 3:
                                give(Item.DefChip)
                            narrator.say(t("departed.spirit.left.def"))
                    elif pstat(116) == 2:
                        give(Item.BrainChip)
                        if not trigger(0):
                            if pstat(118) >= 2:
                                give(Item.BrainChip)
                            if pstat(118) >= 3:
                                give(Item.BrainChip)
                            narrator.say(t("departed.spirit.left.brain"))
                    elif pstat(116) == 3:
                        give(Item.QuickChip)
                        if not trigger(0):
                            if pstat(118) >= 2:
                                give(Item.QuickChip)
                            if pstat(118) >= 3:
                                give(Item.QuickChip)
                            narrator.say(t("departed.spirit.left.speed"))
                    elif pstat(116) == 4:
                        give(Item.HPChip)
                        if not trigger(0):
                            if pstat(118) >= 2:
                                give(Item.HPChip)
                            if pstat(118) >= 3:
                                give(Item.HPChip)
                            narrator.say(t("departed.spirit.left.hp"))
                    elif pstat(116) == 5:
                        give(Item.MPChip)
                        if not trigger(0):
                            if pstat(118) >= 2:
                                give(Item.MPChip)
                            if pstat(118) >= 3:
                                give(Item.MPChip)
                            narrator.say(t("departed.spirit.left.mp"))
                    if trigger(0):      # GIVE_ITEM sets trigger 0 when the bag has no room: 1000 bits a chip instead
                        give(bits=1000)
                        if pstat(118) >= 2:
                            give(bits=1000)
                        if pstat(118) >= 3:
                            give(bits=1000)
                        narrator.say(t("departed.spirit.left.nobag"))
                call(Routine.departed_close)
                engine.departed_waits.clear()
                engine.departed_out.clear()
                if not engine.medal_last_farewell:      # medal 28, Last Farewell; the base's medal line (File City's ending)
                    engine.medal_last_farewell.set()
                    sound(0, 7)
                    narrator.say(text.s162.sec254.u3)
                leave()
    elif challenger != CH_BAKEMON:
        say(t("challenge.home"))
        leave()
    else:
        if challenge_tried:
            say(t("bakemon.challenge.retry"))
        else:
            say(t("bakemon.challenge.intro1"), t("bakemon.challenge.intro2"))
        say(t("challenge.noitems"))
        if ask(yes=t("challenge.yes"), no=t("challenge.no")):
            challenge_tried.set()
            pstat(CHALLENGE_ARMED).set(1)
            if fight(bakemon, escape=False) == "won":       # a lost one wakes the tamer at Jijimon's: it waits here all day
                say(t("bakemon.challenge.won"))
                give(Item.TornTatter)
                give(bits=2500)
                narrator.say(t("bakemon.challenge.reward"))
                challenger.add(CHALLENGE_BEATEN)
                run(1350, 3850)
                leave()
