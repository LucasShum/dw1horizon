# The Python view of script 219 of DG.SCN (no screen loads it).
# Made from the disc by `dws story-base`; the source of the story since 2026-10-15: edit it (no file = no script). Keys only, never the
# game's words. `story-build` reads this file (lowered to DWS); mods import `dw.base`.
from dw import *

lib = script(219)

@lib.on_enter
def enter():    # section 254
    pass

@lib.on_step(0)
def step0():    # section 51
    dws(r"""
        say(tamer, text("s219.sec51.u0"));
        choice {
            text("s219.sec51.m0.o0") => {
                if (bits < 100) {
                    say(tamer, text("s219.sec51.u1"));
                    return;
                }
                // ours (patch 0237): how many cards, asked in the amount box; the routine charges them
                // (economy.json cardMachine) and rolls them, one in its box, more in the list of what came
                engine.card_machine = true;
                engine.picker_mode = false;
                card_shop_buy_mode = false;
                engine.arg = 0;
                call_routine(routine("show_bits_box"));
                call_routine(routine("card_shop"));
                call_routine(routine("close_box2"));
                engine.card_machine = false;
                call_routine(routine("check_tournament_medal"));
            }
            // ours: a duel with the cards (docs/mods/card-duels.md): pstat 138 the deck, 139 the result, 162 card_duel_progress
            // (saved: 0 never opened, 1 opened). The rivals are played only where they stand, by talking to them
            // (story/mods/what-the-island-forgot/, section 52 below); the dispenser runs its own training games
            text("s219.sec51.m2.o0") => {
                // the first time: a practice duel against a very easy deck, the table's ribbon saying what to do
                // (deck 24, its DUEL_Q_LESSON habit: no prize, no progress); "How to play" plays it again. Opening this
                // once (162 = 1) is what lets the rivals offer their duels
                if (card_duel_progress == 0) {
                    card_duel_progress = 1;
                    say(tamer, text("s219.sec51.u102"));
                    choice {
                        text("s219.sec51.m8.o0") => {
                            say(narrator, text("s219.sec51.u103"));
                            card_duel_rival = 24;
                            card_duel_result = 0;
                            call_digimon_routine(21);
                            await entity(213);
                            say(tamer, text("s219.sec51.u104"));
                        }
                        text("s219.sec51.m8.o1") => {}
                        cancel => {}
                    }
                }
                say(tamer, text("s219.sec51.u74"));
                choice {
                    text("s219.sec51.m4.o0") => {}
                    // the editor of the deck the duels are played with (rival 255; the result stays 0)
                    text("s219.sec51.m4.o1") => {
                        card_duel_rival = 255;
                        call_digimon_routine(21);
                        await entity(213);
                        return;
                    }
                    text("s219.sec51.m4.o2") => {
                        say(narrator, text("s219.sec51.u103"));
                        card_duel_rival = 24;
                        card_duel_result = 0;
                        call_digimon_routine(21);
                        await entity(213);
                        say(tamer, text("s219.sec51.u104"));
                        return;
                    }
                    cancel => { return; }
                }
                // the machine's training game: one of the five easy (decks 1-5), normal (6-10) or hard (11-15) decks at
                // random; a win pays nothing (DUEL_PRIZE_DECK in the overlay) and counts no progress
                say(tamer, text("s219.sec51.u70"));
                choice {
                    text("s219.sec51.m3.o0") => {
                        store_random(card_duel_rival, 4);
                        card_duel_rival += 1;
                    }
                    text("s219.sec51.m3.o1") => {
                        store_random(card_duel_rival, 4);
                        card_duel_rival += 6;
                    }
                    text("s219.sec51.m3.o2") => {
                        store_random(card_duel_rival, 4);
                        card_duel_rival += 11;
                    }
                    cancel => { return; }
                }
                card_duel_result = 0;
                call_digimon_routine(21);
                await entity(213);    // until the duel ends (the routine returns at once)
                if (card_duel_result == 1) {
                    say(tamer, text("s219.sec51.u71"));
                } else if (card_duel_result == 2) {
                    say(tamer, text("s219.sec51.u72"));
                } else {
                    say(tamer, text("s219.sec51.u73"));
                }
            }
            text("s219.sec51.m0.o1") => {}
            cancel => {}
        }
    """)

# ours: the duel against a card rival (pstat 138, card_duel_rival, its deck), reached only from the rival's own talk
# (story/mods/what-the-island-forgot/, jump_to_script(219, 52)), which offers it while the rival is not beaten yet: its
# line, the duel, the result, the first win's own card and the rival's bit in the saved record (trigger 0x9000 + bit:
# wide registers w0-w1), the medal once every rival is beaten (docs/mods/card-duels.md)
@lib.on_step(1)
def step1():    # section 52
    dws(r"""
        // the rivals (tools/card_duel.py RIVALS; `card_duel.py script` writes from here to the end mark)
        if (card_duel_rival == 16) { say(narrator, text("s219.sec51.u78")); }
        if (card_duel_rival == 17) { say(narrator, text("s219.sec51.u81")); }
        if (card_duel_rival == 18) { say(narrator, text("s219.sec51.u84")); }
        if (card_duel_rival == 19) { say(narrator, text("s219.sec51.u87")); }
        if (card_duel_rival == 20) { say(narrator, text("s219.sec51.u90")); }
        if (card_duel_rival == 21) { say(narrator, text("s219.sec51.u93")); }
        if (card_duel_rival == 22) { say(narrator, text("s219.sec51.u96")); }
        if (card_duel_rival == 23) { say(narrator, text("s219.sec51.u99")); }
        if (card_duel_rival == 25) { say(narrator, text("s219.sec51.u105")); }
        if (card_duel_rival == 26) { say(narrator, text("s219.sec51.u108")); }
        if (card_duel_rival == 27) { say(narrator, text("s219.sec51.u111")); }
        if (card_duel_rival == 28) { say(narrator, text("s219.sec51.u114")); }
        if (card_duel_rival == 29) { say(narrator, text("s219.sec51.u117")); }
        if (card_duel_rival == 30) { say(narrator, text("s219.sec51.u120")); }
        if (card_duel_rival == 31) { say(narrator, text("s219.sec51.u123")); }
        if (card_duel_rival == 32) { say(narrator, text("s219.sec51.u126")); }
        if (card_duel_rival == 33) { say(narrator, text("s219.sec51.u129")); }
        if (card_duel_rival == 34) { say(narrator, text("s219.sec51.u132")); }
        if (card_duel_rival == 35) { say(narrator, text("s219.sec51.u135")); }
        if (card_duel_rival == 36) { say(narrator, text("s219.sec51.u138")); }
        if (card_duel_rival == 37) { say(narrator, text("s219.sec51.u141")); }
        if (card_duel_rival == 38) { say(narrator, text("s219.sec51.u144")); }
        card_duel_result = 0;
        call_digimon_routine(21);
        await entity(213);    // until the duel ends (the routine returns at once)
        if (card_duel_result == 1) {
            say(tamer, text("s219.sec51.u71"));
            if (card_duel_rival == 16) {
                say(narrator, text("s219.sec51.u79"));
                if (!trigger(36864)) {    // rival bit 0: the first win
                    set_trigger(36864);
                    give_card(79);    // palmon
                    say(tamer, text("s219.sec51.u76"));
                }
            }
            if (card_duel_rival == 17) {
                say(narrator, text("s219.sec51.u82"));
                if (!trigger(36865)) {    // rival bit 1: the first win
                    set_trigger(36865);
                    give_card(51);    // penguinmon
                    say(tamer, text("s219.sec51.u76"));
                }
            }
            if (card_duel_rival == 18) {
                say(narrator, text("s219.sec51.u85"));
                if (!trigger(36866)) {    // rival bit 2: the first win
                    set_trigger(36866);
                    give_card(30);    // meramon
                    say(tamer, text("s219.sec51.u76"));
                }
            }
            if (card_duel_rival == 19) {
                say(narrator, text("s219.sec51.u88"));
                if (!trigger(36867)) {    // rival bit 3: the first win
                    set_trigger(36867);
                    give_card(42);    // bakemon
                    say(tamer, text("s219.sec51.u76"));
                }
            }
            if (card_duel_rival == 20) {
                say(narrator, text("s219.sec51.u91"));
                if (!trigger(36868)) {    // rival bit 4: the first win
                    set_trigger(36868);
                    give_card(45);    // leomon
                    say(tamer, text("s219.sec51.u76"));
                }
            }
            if (card_duel_rival == 21) {
                say(narrator, text("s219.sec51.u94"));
                if (!trigger(36869)) {    // rival bit 5: the first win
                    set_trigger(36869);
                    give_card(5);    // myotismon
                    say(tamer, text("s219.sec51.u76"));
                }
            }
            if (card_duel_rival == 22) {
                say(narrator, text("s219.sec51.u97"));
                if (!trigger(36870)) {    // rival bit 6: the first win
                    set_trigger(36870);
                    give_card(12);    // andromon
                    say(tamer, text("s219.sec51.u76"));
                }
            }
            if (card_duel_rival == 23) {
                say(narrator, text("s219.sec51.u100"));
                if (!trigger(36871)) {    // rival bit 7: the first win
                    set_trigger(36871);
                    give_card(8);    // monzaemon
                    say(tamer, text("s219.sec51.u76"));
                }
            }
            if (card_duel_rival == 25) {
                say(narrator, text("s219.sec51.u106"));
                if (!trigger(36864)) {    // rival bit 0: the first win
                    set_trigger(36864);
                    give_card(62);    // vegiemon
                    say(tamer, text("s219.sec51.u76"));
                }
            }
            if (card_duel_rival == 26) {
                say(narrator, text("s219.sec51.u109"));
                if (!trigger(36872)) {    // rival bit 8: the first win
                    set_trigger(36872);
                    give_card(102);    // botamon
                    say(tamer, text("s219.sec51.u76"));
                }
            }
            if (card_duel_rival == 27) {
                say(narrator, text("s219.sec51.u112"));
                if (!trigger(36873)) {    // rival bit 9: the first win
                    set_trigger(36873);
                    give_card(110);    // poyomon
                    say(tamer, text("s219.sec51.u76"));
                }
            }
            if (card_duel_rival == 28) {
                say(narrator, text("s219.sec51.u115"));
                if (!trigger(36874)) {    // rival bit 10: the first win
                    set_trigger(36874);
                    give_card(109);    // punimon
                    say(tamer, text("s219.sec51.u76"));
                }
            }
            if (card_duel_rival == 29) {
                say(narrator, text("s219.sec51.u118"));
                if (!trigger(36875)) {    // rival bit 11: the first win
                    set_trigger(36875);
                    give_card(108);    // koromon
                    say(tamer, text("s219.sec51.u76"));
                }
            }
            if (card_duel_rival == 30) {
                say(narrator, text("s219.sec51.u121"));
                if (!trigger(36876)) {    // rival bit 12: the first win
                    set_trigger(36876);
                    give_card(111);    // tokomon
                    say(tamer, text("s219.sec51.u76"));
                }
            }
            if (card_duel_rival == 31) {
                say(narrator, text("s219.sec51.u124"));
                if (!trigger(36877)) {    // rival bit 13: the first win
                    set_trigger(36877);
                    give_card(58);    // demimeramon
                    say(tamer, text("s219.sec51.u76"));
                }
            }
            if (card_duel_rival == 32) {
                say(narrator, text("s219.sec51.u127"));
                if (!trigger(36878)) {    // rival bit 14: the first win
                    set_trigger(36878);
                    give_card(63);    // sukamon
                    say(tamer, text("s219.sec51.u76"));
                }
            }
            if (card_duel_rival == 33) {
                say(narrator, text("s219.sec51.u130"));
                if (!trigger(36879)) {    // rival bit 15: the first win
                    set_trigger(36879);
                    give_card(18);    // gekomon
                    say(tamer, text("s219.sec51.u76"));
                }
            }
            if (card_duel_rival == 34) {
                say(narrator, text("s219.sec51.u133"));
                if (!trigger(36880)) {    // rival bit 16: the first win
                    set_trigger(36880);
                    give_card(43);    // drimogemon
                    say(tamer, text("s219.sec51.u76"));
                }
            }
            if (card_duel_rival == 35) {
                say(narrator, text("s219.sec51.u136"));
                if (!trigger(36881)) {    // rival bit 17: the first win
                    set_trigger(36881);
                    give_card(32);    // kabuterimon
                    say(tamer, text("s219.sec51.u76"));
                }
            }
            if (card_duel_rival == 36) {
                say(narrator, text("s219.sec51.u139"));
                if (!trigger(36882)) {    // rival bit 18: the first win
                    set_trigger(36882);
                    give_card(48);    // kuwagamon
                    say(tamer, text("s219.sec51.u76"));
                }
            }
            if (card_duel_rival == 37) {
                say(narrator, text("s219.sec51.u142"));
                if (!trigger(36883)) {    // rival bit 19: the first win
                    set_trigger(36883);
                    give_card(44);    // monochromon
                    say(tamer, text("s219.sec51.u76"));
                }
            }
            if (card_duel_rival == 38) {
                say(narrator, text("s219.sec51.u145"));
                if (!trigger(36884)) {    // rival bit 20: the first win
                    set_trigger(36884);
                    give_card(75);    // saberdramon
                    say(tamer, text("s219.sec51.u76"));
                }
            }
            // every rival beaten (its bit in w0-w1): medal 29, Card Master, with the base's medal line
            if (w0 == 65535 && w1 == 31 && !engine.medal_card_master) {
                engine.medal_card_master = true;
                sound(0, 7);
                say(narrator, text("s162.sec254.u3"));
            }
        } else if (card_duel_result == 2) {
            say(tamer, text("s219.sec51.u72"));
            if (card_duel_rival == 16) { say(narrator, text("s219.sec51.u80")); }
            if (card_duel_rival == 17) { say(narrator, text("s219.sec51.u83")); }
            if (card_duel_rival == 18) { say(narrator, text("s219.sec51.u86")); }
            if (card_duel_rival == 19) { say(narrator, text("s219.sec51.u89")); }
            if (card_duel_rival == 20) { say(narrator, text("s219.sec51.u92")); }
            if (card_duel_rival == 21) { say(narrator, text("s219.sec51.u95")); }
            if (card_duel_rival == 22) { say(narrator, text("s219.sec51.u98")); }
            if (card_duel_rival == 23) { say(narrator, text("s219.sec51.u101")); }
            if (card_duel_rival == 25) { say(narrator, text("s219.sec51.u107")); }
            if (card_duel_rival == 26) { say(narrator, text("s219.sec51.u110")); }
            if (card_duel_rival == 27) { say(narrator, text("s219.sec51.u113")); }
            if (card_duel_rival == 28) { say(narrator, text("s219.sec51.u116")); }
            if (card_duel_rival == 29) { say(narrator, text("s219.sec51.u119")); }
            if (card_duel_rival == 30) { say(narrator, text("s219.sec51.u122")); }
            if (card_duel_rival == 31) { say(narrator, text("s219.sec51.u125")); }
            if (card_duel_rival == 32) { say(narrator, text("s219.sec51.u128")); }
            if (card_duel_rival == 33) { say(narrator, text("s219.sec51.u131")); }
            if (card_duel_rival == 34) { say(narrator, text("s219.sec51.u134")); }
            if (card_duel_rival == 35) { say(narrator, text("s219.sec51.u137")); }
            if (card_duel_rival == 36) { say(narrator, text("s219.sec51.u140")); }
            if (card_duel_rival == 37) { say(narrator, text("s219.sec51.u143")); }
            if (card_duel_rival == 38) { say(narrator, text("s219.sec51.u146")); }
        } else {
            say(tamer, text("s219.sec51.u73"));
        }
        // end of what card_duel.py writes
    """)

# the section table, in the order of the original header
sections(254, 51, 52)
