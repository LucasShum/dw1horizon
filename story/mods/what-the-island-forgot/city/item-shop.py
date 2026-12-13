# Item Shop 216: the game's residents here who go out as challengers after the ending, and the stock by how many of the four
# keepers (Patamon, Biyomon, Unimon, Monochromon) are recruited.
from dw import *
from dw.text import text
from dw.base.item_shop import shop_, piximon, keeper, punimon
from ..state import challenger, CH_PIXIMON, CARD_RIVAL_PUNIMON


# Resident challenges (content/tables/resident-challenges.json): the day Piximon is out waiting at its old
# spot, it is not here.
@shop_.on_enter(when=engine.game_beaten)
def challenger_out_piximon():
    if challenger == CH_PIXIMON:
        piximon.leave()


# The counter's stock grows with the keepers recruited (the base's grew with the keepers introduced, and sold disks and the
# Port. Potty from the first). 1: Recovery, Med Recovery, MP Floppy, Meat, Various, Autopilot, Port. Potty. 2: Medium MP.
# 3: Lrg. Recovery, Double Flop. 4: Large MP, Restore. Patamon adds Omnipotent and Monochromon Protection while recruited;
# the keeper on shift still adds his old extra (Biyomon Sup. Recovery, Unimon Sup. Restore). It runs only when no keeper has an
# introduction to say: otherwise the base's counter code (the introductions) runs.
@shop_.on_use(1, when=recruited(Species.Patamon) or recruited(Species.Biyomon) or recruited(Species.Unimon) or recruited(Species.Monochromon))
def counter():
    if not (recruited(Species.Patamon) and not item_shop_keeper_met.patamon and item_shop_keeper == 0):
        if not (recruited(Species.Biyomon) and not item_shop_keeper_met.biyomon and item_shop_keeper == 1):
            if not (recruited(Species.Unimon) and not item_shop_keeper_met.unimon and item_shop_keeper == 2):
                if not (recruited(Species.Monochromon) and not item_shop_keeper_met.monochromon and item_shop_keeper == 3):
                    tamer.face(keeper)
                    if item_shop_keeper != 3:
                        keeper.face(tamer)
                    shop_stock.sm_recovery.set()
                    shop_stock.med_recovery.set()
                    shop_stock.mp_floppy.set()
                    shop_stock.meat.set()
                    shop_stock.various.set()
                    shop_stock.auto_pilot.set()
                    shop_stock.port_potty.set()
                    # two or more keepers (set again by each pair: the sets overlap)
                    if recruited(Species.Patamon):
                        if recruited(Species.Biyomon) or recruited(Species.Unimon) or recruited(Species.Monochromon):
                            shop_stock.medium_mp.set()
                    if recruited(Species.Biyomon):
                        if recruited(Species.Unimon) or recruited(Species.Monochromon):
                            shop_stock.medium_mp.set()
                    if recruited(Species.Unimon):
                        if recruited(Species.Monochromon):
                            shop_stock.medium_mp.set()
                    # three or more
                    if recruited(Species.Patamon):
                        if recruited(Species.Biyomon):
                            if recruited(Species.Unimon) or recruited(Species.Monochromon):
                                shop_stock.lrg_recovery.set()
                                shop_stock.double_flop.set()
                    if recruited(Species.Patamon):
                        if recruited(Species.Unimon):
                            if recruited(Species.Monochromon):
                                shop_stock.lrg_recovery.set()
                                shop_stock.double_flop.set()
                    if recruited(Species.Biyomon):
                        if recruited(Species.Unimon):
                            if recruited(Species.Monochromon):
                                shop_stock.lrg_recovery.set()
                                shop_stock.double_flop.set()
                    # all four
                    if recruited(Species.Patamon) and recruited(Species.Biyomon) and recruited(Species.Unimon) and recruited(Species.Monochromon):
                        shop_stock.large_mp.set()
                        shop_stock.restore.set()
                    if recruited(Species.Patamon):
                        shop_stock.omnipotent.set()
                    if recruited(Species.Monochromon):
                        shop_stock.protection.set()
                    if item_shop_keeper == 1:
                        shop_stock.sup_recovery.set()
                    if item_shop_keeper == 2:
                        shop_stock.sup_restore.set()
                    engine.picker_mode.clear()
                    call(Routine.shop, arg=5)
                    shop_stock.sm_recovery.clear()
                    shop_stock.med_recovery.clear()
                    shop_stock.mp_floppy.clear()
                    shop_stock.meat.clear()
                    shop_stock.various.clear()
                    shop_stock.auto_pilot.clear()
                    shop_stock.port_potty.clear()
                    shop_stock.medium_mp.clear()
                    shop_stock.lrg_recovery.clear()
                    shop_stock.double_flop.clear()
                    shop_stock.large_mp.clear()
                    shop_stock.restore.clear()
                    shop_stock.omnipotent.clear()
                    shop_stock.protection.clear()
                    shop_stock.sup_recovery.clear()
                    shop_stock.sup_restore.clear()
                    dws("return;")    # the base's counter code must not open its shop after this one


# Card rival (deck 28, docs/mods/card-duels.md): Punimon, at the Item Shop. Until it is beaten it offers its duel first; "Not now" goes
# on into its own talk, and pstat 139 (card_duel_result, unsaved) = 4 keeps the offer away until the screen loads again.
@punimon.on_talk(when=pstat(162) != 0 and not trigger(CARD_RIVAL_PUNIMON) and pstat(139) != 4)
def card_duel_punimon():
    tamer.say(t("card_duel.offer"))
    if ask(yes=text.s219.sec51.m2.o0, no=text.s219.sec51.m0.o1):
        pstat(138).set(28)
        jump_to_script(219, 52)
    pstat(139).set(4)
    return punimon.talk()


@shop_.on_enter(when=pstat(139) == 4)
def card_duel_offer_again():
    pstat(139).set(0)
