# 311, the Vault after "Stay" (R3): the wall is a curtain of water and Angemon keeps the door. The first time, the thaw is
# told; afterwards Angemon is the Sanctuary's visitable guardian, with the
# Record Keeper's hints (script 211, section 8: the library Angemon's talk in the city jumps to), until the water keeps
# the door by itself and Angemon goes home (city/jijimons-house.py).
from dw import *
from dw.names import *
from ...state import root3, thaw_told

melted = new_screen(311, map="build/what-the-island-forgot-maps/screens/VALT02.MAP")
# The shared city hints address script speaker 6, including the name lookup.
keeper = melted.npc(Species.Angemon, section=6, at=(0, 800), range=0, when=root3 and not recruited(Species.Angemon))

@melted.on_enter
def the_thaw():
    music(18)                     # the Ice Sanctuary's
    if not thaw_told:
        fade_from_white(2000)
        narrator.say("The wall of ice runs down as water.", "Far away, all over the island, something is remembered.")
        thaw_told.set()

@keeper.on_talk
def keeps_the_door():
    say("I keep the door now. If you ever lose your way, come and see me.")
    if record_keeper_intro_seen:
        jump_to_script(204, 60)   # the Record Keeper's hints with a clue for each new resident (arcs/residents/record-keeper.py)
    else:
        jump_to_script(211, 8)    # the game's intro first, as Angemon gives it in Jijimon's house
