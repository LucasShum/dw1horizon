# The summit (225), after the ending: Analogman comes back through the three Board Fragments. Written from Hellen Vess's
# draft (community). NEW DIGIMON on, in the Analogman cycle (fragment-portal.py): it asks for the game beaten,
# Digitamamon already recruited (his scene on the summit comes first), the three Chaos Generals beaten (the portal back
# at 0, Koromon not recruited) and the three fragments in the bag. The machine takes them and opens the door
# (the portal at CHAOS_DOOR_OPEN, state.py), and the door stays open until
# Chaosdramon and NeoCrimson are beaten: a lost fight wakes the tamer at Jijimon's, and the next visit to the summit
# starts the fight again, with no generals and no fragments. The win closes the door (the portal back at 0) and starts
# Analogman's clock again (20 days). It ends in a warp to File City, so it does not start twice on one visit. Optional:
# it recruits nobody and gates nothing.
from dw import *
from dw.names import *
from dw.base.mt_infinity_225 import infinity, slot0, analogman
from ...state import CHAOS_DOOR_OPEN, NEO_THANKS

# Both bosses stand in their slots only so that their sheets load; the scene brings them out one at a time.
# Chaosdramon comes out of slot 0, Machinedramon's, where the summit's summoning effect plays: the executable gives
# that slot the species and the stats of the NPC below when the script spawns it there. NeoCrimson comes out of it too.
chaos = infinity.npc(Species.Chaosdramon, at=(-5, -200), when=trigger(50) and recruited(Species.Digitamamon), autotalk=False, still=True, range=0,
                     hp=12000, mp=12000, offense=1200, defense=1200, speed=1200, brain=1200, bits=0)
neo = infinity.npc(Species.NeoCrimson, at=(-5, 200), when=trigger(50) and recruited(Species.Digitamamon), autotalk=False, still=True, range=0,
                   hp=13000, mp=13000, offense=1300, defense=1200, speed=1200, brain=1200, bits=0)


@infinity.on_enter(when=trigger(50) and recruited(Species.Digitamamon))
def not_yet_here():
    chaos.leave()
    neo.leave()


# One block, no helper functions: the compiler writes a copy of a helper at each call and one more of its own, and the
# summit's script has to stay within MAP_SCRIPT_BUFFER. A lost fight wakes the tamer at Jijimon's (the engine's own), so
# each round goes on only after a win. The last lines are the base's warp: the File City layout the recruits have built.
@infinity.on_step(0, when=trigger(50) and recruited(Species.Digitamamon) and not recruited(Species.Koromon)
                       and (back_dimension_portal == 0 or back_dimension_portal == CHAOS_DOOR_OPEN))
def the_chaos_lord():
    raw.call_digimon_routine(DigimonRoutine.new_digimon_check)
    if engine.arg != 0:
        if back_dimension_portal == CHAOS_DOOR_OPEN or (has(Item.BoardFragment1) and has(Item.BoardFragment2) and has(Item.BoardFragment3)):
            tamer.run(150, -1443, camera=True, wait=False)
            partner.run(-250, -1443, wait=False)
            tamer.arrived()
            partner.arrived()
            camera.to(14, -416, speed=20)
            camera.arrived()
            # a Chaosdramon partner: Analogman's voice from the machine will not set his Chaos Lord against itself. No
            # fight, the fragments stay in the bag and the door as it was: the next visit with another partner plays it
            if partner.species == Species.Chaosdramon:
                narrator.say("The machine flickered...")
                narrator.say(page("{color 7}Analogman {color 1}", "My Chaos Lord... beside the brat?"))
                narrator.say(page("{color 7}Analogman {color 1}", "I will not waste my machine", "on my own creation. Begone!"))
                tamer.say("He let us go, {partner}...")
                wait(1000)
                if recruited(Species.Angemon) or recruited(Species.Monzaemon) or engine.prosperity >= 50:
                    warp(Screen.jijimons_house_205, entry=0)
                warp(Screen.jijimons_house, entry=0)
            if back_dimension_portal != CHAOS_DOOR_OPEN:
                narrator.say("The three Board Fragments began to hum...")
                sound(8, 6)
                tamer.say("The machine... It's calling the fragments!")
                take(Item.BoardFragment1)
                take(Item.BoardFragment2)
                take(Item.BoardFragment3)
                back_dimension_portal.set(CHAOS_DOOR_OPEN)
                narrator.say("The three Board Fragments disappeared.")
            wait(1500)
            tamer.say("Huh?! The machine... It's turning on by itself!")
            # (Digitamamon recruited on this same visit: the screen was set up without the two bosses. They load before
            # Analogman, as the screen setup does: after him NeoCrimson does not fit on the heap)
            raw.unload_digimon(Species.Digitamamon174)
            load(Species.Chaosdramon)
            load(Species.NeoCrimson)
            load(Species.Analogman)
            spawn(Species.Analogman, slot=1)
            tamer.face(analogman)
            partner.face(analogman)
            analogman.face(tamer)
            wait(500)
            analogman.say("Heh heh heh...", "So you carried them all the way up here. Every last piece.")
            tamer.say("Analogman?! So you are really back!")
            analogman.say("I tried to rule this world...", "Now I just want it to burn!")
            tamer.say("I don't know what you were doing at the Back Dimension.", "But whatever it was, I'm putting an end to it.",
                      "I stopped you before. I'll stop you again!")
            analogman.say("Machinedramon was only a prototype, kid.",
                          "My program broke with me. Three pieces of its board. My Chaos grew around them...",
                          "I have run the tests. I have the data.")
            call(Routine.load_ending_boss)
            analogman.say("Now meet the Chaos Lord...", "Chaosdramon!")
            # Machinedramon's own summoning, as the game stages it before the first fight with Analogman
            analogman.walk(780, 530)
            analogman.turn(512)
            wait(1000)
            spawn(Species.Chaosdramon, slot=0)
            call(Routine.machinedramon_buildup)
            analogman.play(28)
            sound(8, 6)
            wait(250)
            analogman.walk(1984, 1681)
            hide_hud()
            analogman.turn(512)
            raw.call_digimon_routine(DigimonRoutine.machinedramon_appears)
            entity(201).arrived()
            wait(2000)
            slot0.play(28)
            sound(8, 1)
            wait(2000)
            # (a fight waits for everyone who is not in it to run off the screen, and Analogman's model has no run clip:
            # he is gone until the fight is over, or the game hangs on "BATTLE")
            analogman.leave()
            if fight(slot0, escape=False) == "won":
                slot0.play(43, wait=True)
                slot0.leave()
                spawn(Species.Analogman, slot=1)
                tamer.face(analogman)
                partner.face(analogman)
                analogman.face(tamer)
                tamer.say("It's over, Analogman! Your Chaos Lord lost!")
                analogman.say("You think you won, kid?", "After our last encounter I learned not to rely on slaves to do the job.",
                              "I did not send it to win.")
                analogman.say("Chaosdramon was the last piece I needed.", "And you broke it open for me.")
                tamer.say("The last piece? Of what?!")
                analogman.say("The data of Chaos. Three pieces in my machine, and the fourth at your feet.")
                analogman.say("With it I will become the ultimate digital life form!")
                narrator.say("The light left the machine...")
                analogman.play(28)
                sound(8, 12)
                # he comes apart into data, and NeoCrimson digivolves out of it with the summoning the game gives its last boss
                raw.call_digimon_routine(DigimonRoutine.data_dissolve)
                wait(2200)
                analogman.leave()
                call(Routine.load_ending_boss)      # the fight overwrote the effect's code
                spawn(Species.NeoCrimson, slot=0)
                call(Routine.machinedramon_buildup)
                sound(8, 6)
                wait(1500)
                hide_hud()
                raw.call_digimon_routine(DigimonRoutine.machinedramon_appears)
                entity(201).arrived()
                wait(1500)
                slot0.play(28)
                sound(8, 1)
                wait(1500)
                tamer.say("He turned into... a Digimon?!")
                # his name in red ({color 3}, the original's "Warning" header), not the yellow the engine gives a speaker
                narrator.say(page("{color 3}NeoCrimson {color 1}", "Not a Digimon. Not a human. Something greater!"))
                narrator.say(page("{color 3}NeoCrimson {color 1}", "With the power of Chaos I will destroy the Net World!"))
                tamer.say("One more time, {partner}! For everyone in the city!")
                if fight(slot0, escape=False) == "won":
                    slot0.play(43, wait=True)
                    tamer.say("We did it, we did it, {partner}!")
                    narrator.say(page("{color 7}Analogman {color 1}", "Impossible... My own power...", "It is coming apart..."))
                    tamer.say("You only had yourself. I had {partner}, and everybody in File City!")
                    narrator.say(page("{color 7}Analogman {color 1}", "Heh... heh... A brat...", "and his friends... Twice...", "Aaaaaaaaahhh!!!"))
                    fade_to_white(1000)
                    slot0.leave()
                    fade_from_white(1000)
                    narrator.say("The machine went dark.")
                    narrator.say(page("{color 7}Jijimon {color 1}", "Well done, my boy. That evil", "feeling is gone from the", "summit. Come home."))
                    tamer.say("The machine is cold... for now.")
                    back_dimension_portal.set(0)
                    days_since_passed_out.set(0)
                    if not engine.medal_chaos_breaker:      # medal 27, Chaos Breaker; the base's medal line (File City's ending)
                        engine.medal_chaos_breaker.set()
                        sound(0, 7)
                        narrator.say(text.s162.sec254.u3)
                        pstat(NEO_THANKS).set(1)
                    narrator.say("Analogman was gone... But behind the world, his Chaos still stirs.")
                    if pstat(NEO_THANKS) == 1:
                        if recruited(Species.Angemon) or recruited(Species.Monzaemon) or engine.prosperity >= 50:
                            warp(Screen.jijimons_house_205, entry=0)
                        warp(Screen.jijimons_house, entry=0)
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
