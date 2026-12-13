# Jijimon's house, room 10 (205): the news told on coming home, as on 218 (jijimons-house.py): the door leads here once
# the city has grown.
from dw import *
from dw.base.jijimons_house_205 import house, jijimon, angemon, tokomon
from dw.text import text
from ..state import NEO_THANKS, challenger, memories, memory_news, root2, root3, CH_ANGEMON, CARD_RIVAL_TOKOMON

t5 = text.s165.sec5

# Later, of their own will: SkullGreymon after "Let him rest" (R2) and Angemon after "Open it and stay" (R3) come back to the
# city and Jijimon tells it. Those choices set memory_news, told at the first homecoming below, so this is the next one. A
# 0.0.2 save that lost them recovers here too.
#
# The compiler guards this house's enter handlers with engine.death_map_entry: death and lost-life recovery load the
# house with a dying or surviving partner. Lifetime and lives alone cannot identify recovery with lives still left.
@house.on_enter(when=root2 and not recruited(Species.SkullGreymon) and not memory_news)
def the_bones_came_back():
    jijimon.say("Mm, mm... SkullGreymon walked into the square last night, all by himself.",
                "He had his rest, Myotismon says. Nobody called him. He went straight to the Arena.")
    recruit(Species.SkullGreymon, prosperity=3)

@house.on_enter(when=root3 and not recruited(Species.Angemon) and not memory_news)
def angemon_came_home():
    jijimon.say("Mm, mm... Angemon came back this morning, my child.",
                "The ice has all run down, he says. A wall of water needs no door.")
    recruit(Species.Angemon, prosperity=2)

@house.on_enter(when=memory_news)
def what_the_city_remembers():
    jijimon.say("Mm, mm... Something came back to me just now, my child. Something old.")
    if memories == 1:
        jijimon.say("The city remembers one thing it had forgotten.")
    elif memories <= 3:
        jijimon.say("The city remembers a few of the things it had forgotten. Keep going.")
    elif memories <= 5:
        jijimon.say("The city remembers many things it had forgotten now.", "The old ones talk about it in the square.")
    else:
        jijimon.say("So much is coming back... Ho ho. I haven't felt this clear-headed in eighty years.")
    memory_news.clear()


# Resident challenges (content/tables/resident-challenges.json): the day Angemon is out waiting at its old
# spot, it is not here.
@house.on_enter(when=engine.game_beaten)
def challenger_out_angemon():
    if challenger == CH_ANGEMON:
        angemon.leave()


# The Analogman cycle (NEW DIGIMON on; arcs/postgame/README.md): the game's Chain Melon scene, once for each General
# beaten. The stations count what is owed in two recruit bits the cycle has no use for (Punimon 1, Tanemon 2).
@jijimon.on_talk(when=(recruited(Species.Punimon) or recruited(Species.Tanemon)) and not recruited(Species.Koromon) and engine.game_beaten)
def a_general_beaten():
    say("I heard that you beat a chaotic Mega Digimon!")
    tamer.say(t5.u6)
    say(t5.u7)
    tamer.say("If Analogman returns, we can beat him again.")
    say("Ha ha, how reassuring. Here's a sign of my gratitude. It just happened to grow on the Meat Farm.")
    tamer.say(t5.u10)
    give(Item.ChainMelon)
    if engine.item_did_not_fit:
        if has(Item.SpikeClub, 99):
            return
        tamer.say(t5.u11)
        pick_item()
        take_picked(all=True)
        give(Item.ChainMelon)
    tamer.say(t5.u12)
    if recruited(Species.Punimon):
        unrecruit(Species.Punimon)
    else:
        unrecruit(Species.Tanemon)
        recruit(Species.Punimon)
    if back_dimension_portal == 0 and has(Item.BoardFragment1, keeper=True) and has(Item.BoardFragment2, keeper=True) and has(Item.BoardFragment3, keeper=True):
        the_machine_waits_words()


# The three fragments owned and not yet in the summit's machine: said at each talk until they are, then the talk's menu.
@jijimon.on_talk(when=engine.game_beaten and back_dimension_portal == 0 and not recruited(Species.Koromon) and has(Item.BoardFragment1, keeper=True) and has(Item.BoardFragment2, keeper=True) and has(Item.BoardFragment3, keeper=True))
def the_machine_waits():
    the_machine_waits_words()
    if recruited(Species.Agumon):
        jump_to_script(210, 51)


def the_machine_waits_words():
    say("It seems Analogman has really returned.",
        "Take the three fragments to his machine. Let's end his evil once and for all.")


# NEW DIGIMON off: nothing is owed (the bits of a cycle left behind are dropped on coming home).
@house.on_enter(when=(recruited(Species.Punimon) or recruited(Species.Tanemon)) and not recruited(Species.Koromon))
def no_melon_off_the_cycle():
    raw.call_digimon_routine(DigimonRoutine.new_digimon_check)
    if engine.arg == 0:
        unrecruit(Species.Punimon)
        unrecruit(Species.Tanemon)


# NeoCrimson beaten for the first time (arcs/postgame/chaos-lord.py warps here): Jijimon's thanks. Keep in step with 218.
@house.on_enter(when=pstat(NEO_THANKS) == 1)
def neocrimson_is_gone():
    pstat(NEO_THANKS).set(0)
    jijimon.say("Ho ho! You made it home, my child. The whole city felt that evil go out, like a bad dream.")
    tamer.say("He called himself NeoCrimson. He wanted to destroy the whole Net world.")
    jijimon.say("Mm, mm... A petty grudge, nothing more.",
                "When the light faded, this was all that was left up there.",
                "In the wrong hands it only knew how to break things.",
                "Take it. A partner raised with care can bear its strength and not lose their heart.")
    give(Item.ChaoticClaw)
    if engine.item_did_not_fit:
        # (no `return` in an enter handler added to the house's own)
        if not has(Item.SpikeClub, 99):
            tamer.say(t5.u11)
            pick_item()
            take_picked(all=True)
            give(Item.ChaoticClaw)
    narrator.say("Received the {item Item.ChaoticClaw}.")
    tamer.say(t5.u12)


# Card rival (deck 30, docs/mods/card-duels.md): Tokomon, at Jijimon's house. Until it is beaten it offers its duel first; "Not now" goes
# on into its own talk, and pstat 139 (card_duel_result, unsaved) = 4 keeps the offer away until the screen loads again.
@tokomon.on_talk(when=pstat(162) != 0 and not trigger(CARD_RIVAL_TOKOMON) and pstat(139) != 4)
def card_duel_tokomon():
    tamer.say(t("card_duel.offer"))
    if ask(yes=text.s219.sec51.m2.o0, no=text.s219.sec51.m0.o1):
        pstat(138).set(30)
        jump_to_script(219, 52)
    pstat(139).set(4)
    return tokomon.talk()


@house.on_enter(when=pstat(139) == 4)
def card_duel_offer_again():
    pstat(139).set(0)
