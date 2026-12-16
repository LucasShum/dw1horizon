# The clues for the City residents the game's Record Keeper does not know: section 60 of the library 216, where the chain of
# record-keeper.py (section 60 of the library 204) goes on while it has told fewer than three. One oblique clue for each
# resident, a place or a habit, never a name; the same rhythm ("And then...", "And also...", three and done). Two libraries
# because the chain with the game's 42 clues and these 21 is about 17 KB and a script holds 14 KB with the text in it.
from dw import *
from dw.names import *
from dw.text import text
from ...state import news_hawkmon

lib = script(216)                 # no screen of the Screen list
speaker = entity(6)               # the library's own speaker: the NPC of slot 1 is entity 6, as in record-keeper.py
k8 = text.s211.sec8


def tell(line):         # the library's rhythm: "And then..." after the first, "And also..." after the second, three and done
    hints_told.add(1)
    speaker.say(line)
    if hints_told == 1:
        speaker.say(k8.u6)
    elif hints_told == 2:
        speaker.say(k8.u7)
    # the third clue ends the talk: every later clue waits behind `hints_told < 3` (a def's `return` would end the handler)


@lib.section(60, when=record_keeper_intro_seen)
def new_clues():
    if hints_told < 3 and not recruited(Species.WaruMonzaemon):
        tell(t("record.warumonzaemon"))
    if hints_told < 3 and not recruited(Species.Hawkmon) and news_hawkmon:
        tell(t("record.hawkmon"))
    if hints_told < 3 and not recruited(Species.Armadillomon):
        tell(t("record.armadillomon"))
    if hints_told < 3 and not recruited(Species.Digmon):
        tell(t("record.digmon"))
    if hints_told < 3 and not recruited(Species.Phantomon):
        tell(t("record.phantomon"))
    if hints_told < 3 and not recruited(Species.Candlemon):
        tell(t("record.candlemon"))
    if hints_told < 3 and not recruited(Species.Wizardmon):
        tell(t("record.wizardmon"))
    if hints_told < 3 and not recruited(Species.Starmon):
        tell(t("record.starmon"))
    if hints_told < 3 and not recruited(Species.Solarmon):
        tell(t("record.solarmon"))
    if hints_told < 3 and not recruited(Species.Triceramon):
        tell(t("record.triceramon"))
    if hints_told < 3 and not recruited(Species.Mushroomon):
        tell(t("record.mushroomon"))
    if hints_told < 3 and not recruited(Species.Mammothmon):
        tell(t("record.mammothmon"))
    if hints_told < 3 and not recruited(Species.Floramon):
        tell(t("record.floramon"))
    if hints_told < 3 and not recruited(Species.Pumpkinmon):
        tell(t("record.pumpkinmon"))
    if hints_told < 3 and not recruited(Species.Kiwimon) and myotismon_freed:
        tell(t("record.kiwimon"))
    if hints_told < 3 and not recruited(Species.Tapirmon):
        tell(t("record.tapirmon"))
    if hints_told < 3 and not recruited(Species.Clockmon):
        tell(t("record.clockmon"))
    if hints_told < 3 and not recruited(Species.Datamon):
        tell(t("record.datamon"))
    if hints_told < 3 and not recruited(Species.Knightmon):
        tell(t("record.knightmon"))
    if hints_told < 3 and not recruited(Species.Kotemon) and ogre_fortress_cleared:
        tell(t("record.kotemon"))
    if hints_told < 3 and not recruited(Species.Bearmon):
        tell(t("record.bearmon"))
    hints_told.set(0)
    hint_index.set(0)
