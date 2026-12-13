# The fortress station (screen 47): every win over ChaosGreymon pays DV Chip A, and the first of a playthrough Board
# Fragment1 too. This handler plays the station's scene (the base's section 60, its lines and moves) with the rewards
# after a win; it ends in the base's warp to File City, so the base's own scene does not play after it. Owning the
# fragment (bag or Item Keeper) is the saved record: it can't be dropped, sold or used (only stored at the Item Keeper,
# as the Frig Key), and New Game+ starts with an empty bag and an empty Keeper, so a new run wins it again. A full bag
# asks for an item to throw out, as the Frig Key does, until the reward fits. NEW DIGIMON off: the same (Machinedramon).
# In the Analogman cycle (fragment-portal.py; NEW DIGIMON on) the fragment is paid again once the summit's machine has
# taken it, and a win sends the portal on to the next General (the ice hall, then the basement, then the summit) instead
# of bringing Koromon back and resetting the 20 days.
from dw import *
from dw.names import *
from dw.text import text
from dw.base.ogre_fortress_47 import fortress, chaosgreymon, analogman

slot5 = entity(10)                # slot 5: the script spawns Agumon there

t60 = text.s047.sec60
frig = text.s063.sec5             # the Frig Key's scene: u13 is "Oops, I need to throw something out."


@fortress.section(60, when=back_dimension_portal == 3)   # the portal sent the tamer here (its only way in)
def station():
    wait(2000)
    camera.to(-200, 320, speed=20)
    tamer.play(15)
    wait(1000)
    tamer.say(t60.u0)
    analogman.say(t60.u1)
    tamer.say(t60.u2)
    analogman.arrived()
    analogman.leave()
    wait(1000)
    tamer.say(t60.u3)
    chaosgreymon.play(28)
    wait(2000)
    # a Chaosdramon partner is one of their own: the General greets it and lets the tamer go home. No fight, nothing
    # paid and nothing changed: the portal still leads here, for the next visit with another partner
    if partner.species == Species.Chaosdramon:
        chaosgreymon.say("That data... The Chaos Lord itself.", "I do not raise my blade against my own lord.")
        chaosgreymon.say("Go home, human. Bring me a true enemy, and we will fight.")
        wait(1000)
        if recruited(Species.Angemon) or recruited(Species.Monzaemon) or engine.prosperity >= 50:
            warp(Screen.jijimons_house_205, entry=0)
        warp(Screen.jijimons_house, entry=0)
    fight(chaosgreymon, escape=False)
    # a lost fight wakes the tamer at Jijimon's; the reward comes at once, before the General moves
    if engine.result == 1:
        chaosgreymon.play(anim.idle)       # the battle leaves it frozen, and the boxes below hold the scene
        # every win pays the DV Chip; the first of a playthrough (the fragment owned neither in the bag nor at the Item
        # Keeper) the Board Fragment too. The fragment comes first, so it sits ahead of the chip in the bag: while it
        # is not owned a full bag holds at most 9 of the 10 undroppable kinds, so the item menu has a row to throw out.
        # The chip after it can find all ten in the bag (a 10-slot bag then has no row to throw out): the menu is
        # offered once, and a cancel leaves the chip behind.
        if not has(Item.BoardFragment1, keeper=True):
            give(Item.BoardFragment1)
            if engine.item_did_not_fit:
                full_bag(Item.BoardFragment1)
            narrator.say("Received the {item Item.BoardFragment1}.")
        give(Item.DVChipA)
        if engine.item_did_not_fit:
            if (has(Item.BlueFlute) and has(Item.OldFishrod) and has(Item.AmazingRod) and has(Item.Leomonstone)
                    and has(Item.MansionKey) and has(Item.Gear) and has(Item.FrigKey) and has(Item.BoardFragment1)
                    and has(Item.BoardFragment2) and has(Item.BoardFragment3)):
                offer_once(Item.DVChipA)
            else:
                full_bag(Item.DVChipA)
        if not engine.item_did_not_fit:
            narrator.say("Received the {item Item.DVChipA}.")
        raw.fadeout_hud(0)                  # close the reward's box before the General moves
    # the base's point lies on a tile edge: the engine ends a walk only on the target's tile, and a General's longer
    # stride can overshoot it every tick and walk round it forever (a hang seen after a ChaosPiedmon win). Its
    # tile's centre (tools/dws/checks/walk_targets.py)
    chaosgreymon.walk(-150, 1050)
    chaosgreymon.play(43)
    wait(2000)
    tamer.say(t60.u4)
    tamer.face(chaosgreymon)
    chaosgreymon.arrived()
    tamer.arrived()
    chaosgreymon.leave()
    tamer.say(t60.u5)
    load(Species.Agumon)
    spawn(Species.Agumon, slot=5)
    slot5.say(t60.u6)
    slot5.face(tamer)
    wait(1000)
    slot5.say(t60.u7)
    raw.call_digimon_routine(DigimonRoutine.new_digimon_check)
    if engine.arg != 0:                # the Analogman cycle: no Koromon, and Jijimon owes one more Chain Melon
        recruit(Species.Yuramon)
        if not recruited(Species.Punimon):                  # the count owed: Punimon is its 1, Tanemon its 2
            recruit(Species.Punimon)
        elif not recruited(Species.Tanemon):
            unrecruit(Species.Punimon)
            recruit(Species.Tanemon)
        if has(Item.BoardFragment1, keeper=True) and has(Item.BoardFragment2, keeper=True) and has(Item.BoardFragment3, keeper=True):
            back_dimension_portal.set(0)                    # all three: the summit is next
            days_since_passed_out.set(0)
        else:
            roll_the_portal()          # the next General: one whose fragment is missing
    else:
        unrecruit(Species.Punimon)    # (owed by a cycle left behind: Jijimon's own scene must play)
        recruit(Species.Koromon)
        back_dimension_portal.set(0)
        recruit(Species.Yuramon)
        days_since_passed_out.set(0)
    slot5.walk_away(320, -1546, looks=3)
    slot5.leave()
    glances.set(0)
    tamer.play(16)
    wait(2000)
    tamer.say(t60.u8)
    if back_dimension_portal == 0 and not recruited(Species.Koromon):      # the cycle's third General: the summit next
        narrator.say(page("{color 7}Analogman {color 1}", "Come to Mt. Infinity, kid."))
    wait(1000)
    back_to_the_city()


def back_to_the_city():
    # the base's warp: the File City layout the recruits have built
    if not recruited(Species.Angemon) and not recruited(Species.Monzaemon) and engine.prosperity < 50:
        if not recruited(Species.Birdramon):
            if recruited(Species.Vegiemon):
                warp(Screen.file_city_170, entry=0)
            if recruited(Species.Palmon):
                warp(Screen.file_city_169, entry=0)
            warp(Screen.file_city_168, entry=0)
        if recruited(Species.Vegiemon):
            warp(Screen.file_city_173, entry=0)
        if recruited(Species.Palmon):
            warp(Screen.file_city_172, entry=0)
        warp(Screen.file_city_171, entry=0)
    if not recruited(Species.Birdramon):
        if recruited(Species.Vegiemon):
            warp(Screen.file_city_176, entry=0)
        if recruited(Species.Palmon):
            warp(Screen.file_city_175, entry=0)
        warp(Screen.file_city_174, entry=0)
    if recruited(Species.Vegiemon):
        warp(Screen.file_city_179, entry=0)
    if recruited(Species.Palmon):
        warp(Screen.file_city_178, entry=0)
    warp(Screen.file_city_177, entry=0)


# A full bag: the Frig Key's way (the mansion basement's scene 5): the tamer's line, then the item menu until the item
# fits; a cancel, or a greyed (undroppable) row, offers the menu again.
def full_bag(item: Item):
    tamer.say(frig.u13)
    while engine.item_did_not_fit:
        engine.picker_mode.clear()
        call(Routine.choose_item)
        take_picked(all=True)
        give(item)


# The chip with every undroppable kind in the bag: the Frig Key's line and the item menu once.
def offer_once(item: Item):
    tamer.say(frig.u13)
    engine.picker_mode.clear()
    call(Routine.choose_item)
    take_picked(all=True)
    give(item)


# fragment-portal.py's roll, a copy (a def stays in the script that has it)
def roll_the_portal():
    raw.store_random(back_dimension_portal, 2)          # the game's draw: 0-2, 0 is the fortress (3)
    if back_dimension_portal == 0:
        back_dimension_portal.set(3)
    # one draw among the stations whose fragment is still missing (none owned, or all three: the game's draw stands)
    if has(Item.BoardFragment1, keeper=True):            # the fortress's (3)
        if has(Item.BoardFragment2, keeper=True):        # the ice hall's (1)
            if not has(Item.BoardFragment3, keeper=True):
                back_dimension_portal.set(2)
        elif has(Item.BoardFragment3, keeper=True):      # the basement's (2)
            back_dimension_portal.set(1)
        else:
            raw.store_random(back_dimension_portal, 1)  # 1 or 2
            if back_dimension_portal == 0:
                back_dimension_portal.set(2)
    elif has(Item.BoardFragment2, keeper=True):
        if has(Item.BoardFragment3, keeper=True):
            back_dimension_portal.set(3)
        else:
            raw.store_random(back_dimension_portal, 1)  # 2 or 3
            back_dimension_portal.add(2)
    elif has(Item.BoardFragment3, keeper=True):
        raw.store_random(back_dimension_portal, 1)      # 1 or 3
        if back_dimension_portal == 0:
            back_dimension_portal.set(3)
