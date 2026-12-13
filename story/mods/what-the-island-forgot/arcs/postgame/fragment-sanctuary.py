# The ice hall station (screen 104): every win over ChaosSeadramon pays DV Chip D, and the first of a playthrough Board
# Fragment2 too. The same rule as the fortress (fragment-fortress.py): this handler plays the base's section 60 with the
# rewards after a win and ends in the base's warp. A full bag: the Frig Key's menu.
# The Analogman cycle: as there.
from dw import *
from dw.names import *
from dw.text import text
from dw.base.ice_sanctuary_104 import sanctuary, chaosseadramon, analogman

slot2 = entity(7)                 # slot 2: the script spawns Penguinmon there

t60 = text.s100.sec60
frig = text.s063.sec5             # the Frig Key's scene: u13 is "Oops, I need to throw something out."


@sanctuary.section(60, when=back_dimension_portal == 1)   # the portal sent the tamer here (its only way in)
def station():
    wait(2000)
    camera.to(0, 1000, speed=20)
    tamer.play(15)
    wait(1000)
    tamer.say(t60.u0)
    analogman.say(t60.u1)
    tamer.say(t60.u2)
    analogman.arrived()
    analogman.leave()
    wait(1000)
    tamer.say(t60.u3)
    chaosseadramon.play(28)
    wait(2000)
    wait(2000)
    # a Chaosdramon partner is one of their own: the General greets it and lets the tamer go home. No fight, nothing
    # paid and nothing changed: the portal still leads here, for the next visit with another partner
    if partner.species == Species.Chaosdramon:
        chaosseadramon.say("...The Chaos Lord. Even the cold deep bows to you.")
        chaosseadramon.say("I will not fight my own kind. Leave in peace.")
        wait(1000)
        if recruited(Species.Angemon) or recruited(Species.Monzaemon) or engine.prosperity >= 50:
            warp(Screen.jijimons_house_205, entry=0)
        warp(Screen.jijimons_house, entry=0)
    fight(chaosseadramon, escape=False)
    # a lost fight wakes the tamer at Jijimon's; the reward comes at once, before the General moves
    if engine.result == 1:
        chaosseadramon.play(anim.idle)       # the battle leaves it frozen, and the boxes below hold the scene
        # every win pays the DV Chip; the first of a playthrough (the fragment owned neither in the bag nor at the Item
        # Keeper) the Board Fragment too. The fragment comes first, so it sits ahead of the chip in the bag: while it
        # is not owned a full bag holds at most 9 of the 10 undroppable kinds, so the item menu has a row to throw out.
        # The chip after it can find all ten in the bag (a 10-slot bag then has no row to throw out): the menu is
        # offered once, and a cancel leaves the chip behind.
        if not has(Item.BoardFragment2, keeper=True):
            give(Item.BoardFragment2)
            if engine.item_did_not_fit:
                full_bag(Item.BoardFragment2)
            narrator.say("Received the {item Item.BoardFragment2}.")
        give(Item.DVChipD)
        if engine.item_did_not_fit:
            if (has(Item.BlueFlute) and has(Item.OldFishrod) and has(Item.AmazingRod) and has(Item.Leomonstone)
                    and has(Item.MansionKey) and has(Item.Gear) and has(Item.FrigKey) and has(Item.BoardFragment1)
                    and has(Item.BoardFragment2) and has(Item.BoardFragment3)):
                offer_once(Item.DVChipD)
            else:
                full_bag(Item.DVChipD)
        if not engine.item_did_not_fit:
            narrator.say("Received the {item Item.DVChipD}.")
        raw.fadeout_hud(0)                  # close the reward's box before the General moves
    # the base's point lies on a tile edge: the engine ends a walk only on the target's tile, and a General's longer
    # stride can overshoot it every tick and walk round it forever (a hang seen after a ChaosPiedmon win). Its
    # tile's centre (tools/dws/checks/walk_targets.py)
    chaosseadramon.walk(50, 950)
    chaosseadramon.play(43)
    wait(2000)
    tamer.say(t60.u4)
    tamer.face(chaosseadramon)
    chaosseadramon.arrived()
    tamer.arrived()
    chaosseadramon.leave()
    tamer.say(t60.u5)
    load(Species.Penguinmon176)
    spawn(Species.Penguinmon176, slot=2)
    slot2.say(t60.u6)
    slot2.face(tamer)
    wait(1000)
    slot2.say(t60.u7)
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
    slot2.walk_away(3050, 950, looks=3)
    slot2.leave()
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
