# Angemon's talk in Jijimon's house, once the game's intro of the Record Keeper has been told: the clues are section 60 of the
# library script 204 (record-keeper.py): the chain is too long for script 205 itself.
from dw import *
from dw.names import *
from dw.base.jijimons_house_205 import angemon


@angemon.on_talk(when=record_keeper_intro_seen)
def talk():
    jump_to_script(204, 60)
