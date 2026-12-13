# Jijimon's book of partners (docs/mods/departed-partner.md), in script 210, the library his talk jumps to in both houses:
# once a partner has died, Jijimon first offers the book. Each page is one departed partner, kept by the engine as a VS
# registration: its name, what it was, the days it lived and the battles and cups it won. departed_next moves to the next
# page (p111 = 1 while there is one; {partner} and {digimon 111} name it, p112 its days, p113 its cups, {shopvar} its
# battles, p114 = 1 when the player gave it a name) and departed_close ends the reading. Then his talk goes on as always.
# Compiled after the other files that add to this step (tools/derive/recipes/everything.json): the last one runs first,
# and Jijimon's news sends a baby away before the book could open.
from dw import *
from dw.names import *

lib = script(210)                 # no screen of the Screen list
jijimon = entity(5)               # Jijimon, slot 0 of both houses, still talking

@lib.on_step(0, when=recruited(Species.Agumon))
def partners_book():
    call(Routine.departed_next)
    if pstat(111) == 1:
        call(Routine.departed_close)
        jijimon.say(t("departed.book.offer"))
        if ask(yes=t("departed.book.yes"), no=t("departed.book.no")):
            call(Routine.departed_next)
            while pstat(111) == 1:
                if pstat(114) == 1:
                    narrator.say(t("departed.book.page"), t("departed.book.page2"))
                else:             # never named: its species alone
                    narrator.say(t("departed.book.species"), t("departed.book.page2"))
                call(Routine.departed_next)
                if pstat(111) == 1:
                    if not ask(yes=t("departed.book.next"), no=t("departed.book.close")):
                        call(Routine.departed_close)
            jijimon.say(t("departed.book.end"))
