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
            // ours: a duel with the cards against one of the dispenser's eight rivals (docs/mods/card-duels.md): pstat 138
            // the deck (16 + n), 139 the result, 162 card_duel_progress (saved: 0 never opened, 1 + n with n rivals beaten);
            // a rival opens once the one before is beaten, and the first win against it gives its own card
            text("s219.sec51.m2.o0") => {
                // the first time: a practice duel against a very easy deck, the table's ribbon saying what to do
                // (deck 24, its DUEL_Q_LESSON habit: no prize, no progress); "How to play" plays it again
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
                say(tamer, text("s219.sec51.u70"));
                choice {
                    text("s219.sec51.m3.o0") => {
                        card_duel_rival = 16;
                    }
                    text("s219.sec51.m3.o1") => {
                        if (card_duel_progress < 2) {
                            say(tamer, text("s219.sec51.u75"));
                            return;
                        }
                        card_duel_rival = 17;
                    }
                    text("s219.sec51.m3.o2") => {
                        choice {
                            text("s219.sec51.m5.o0") => {
                                if (card_duel_progress < 3) {
                                    say(tamer, text("s219.sec51.u75"));
                                    return;
                                }
                                card_duel_rival = 18;
                            }
                            text("s219.sec51.m5.o1") => {
                                if (card_duel_progress < 4) {
                                    say(tamer, text("s219.sec51.u75"));
                                    return;
                                }
                                card_duel_rival = 19;
                            }
                            text("s219.sec51.m3.o2") => {
                                choice {
                                    text("s219.sec51.m6.o0") => {
                                        if (card_duel_progress < 5) {
                                            say(tamer, text("s219.sec51.u75"));
                                            return;
                                        }
                                        card_duel_rival = 20;
                                    }
                                    text("s219.sec51.m6.o1") => {
                                        if (card_duel_progress < 6) {
                                            say(tamer, text("s219.sec51.u75"));
                                            return;
                                        }
                                        card_duel_rival = 21;
                                    }
                                    text("s219.sec51.m3.o2") => {
                                        choice {
                                            text("s219.sec51.m7.o0") => {
                                                if (card_duel_progress < 7) {
                                                    say(tamer, text("s219.sec51.u75"));
                                                    return;
                                                }
                                                card_duel_rival = 22;
                                            }
                                            text("s219.sec51.m7.o1") => {
                                                if (card_duel_progress < 8) {
                                                    say(tamer, text("s219.sec51.u75"));
                                                    return;
                                                }
                                                card_duel_rival = 23;
                                            }
                                            cancel => { return; }
                                        }
                                    }
                                    cancel => { return; }
                                }
                            }
                            cancel => { return; }
                        }
                    }
                    cancel => { return; }
                }
                if (card_duel_rival == 16) { say(narrator, text("s219.sec51.u78")); }
                if (card_duel_rival == 17) { say(narrator, text("s219.sec51.u81")); }
                if (card_duel_rival == 18) { say(narrator, text("s219.sec51.u84")); }
                if (card_duel_rival == 19) { say(narrator, text("s219.sec51.u87")); }
                if (card_duel_rival == 20) { say(narrator, text("s219.sec51.u90")); }
                if (card_duel_rival == 21) { say(narrator, text("s219.sec51.u93")); }
                if (card_duel_rival == 22) { say(narrator, text("s219.sec51.u96")); }
                if (card_duel_rival == 23) { say(narrator, text("s219.sec51.u99")); }
                card_duel_result = 0;
                call_digimon_routine(21);
                await entity(213);    // until the duel ends (the routine returns at once)
                if (card_duel_result == 1) {
                    say(tamer, text("s219.sec51.u71"));
                    if (card_duel_rival == 16) {
                        say(narrator, text("s219.sec51.u79"));
                        if (card_duel_progress == 1) {
                            give_card(79);    // palmon
                            card_duel_progress = 2;
                            say(tamer, text("s219.sec51.u76"));
                        }
                    }
                    if (card_duel_rival == 17) {
                        say(narrator, text("s219.sec51.u82"));
                        if (card_duel_progress == 2) {
                            give_card(51);    // penguinmon
                            card_duel_progress = 3;
                            say(tamer, text("s219.sec51.u76"));
                        }
                    }
                    if (card_duel_rival == 18) {
                        say(narrator, text("s219.sec51.u85"));
                        if (card_duel_progress == 3) {
                            give_card(30);    // meramon
                            card_duel_progress = 4;
                            say(tamer, text("s219.sec51.u76"));
                        }
                    }
                    if (card_duel_rival == 19) {
                        say(narrator, text("s219.sec51.u88"));
                        if (card_duel_progress == 4) {
                            give_card(42);    // bakemon
                            card_duel_progress = 5;
                            say(tamer, text("s219.sec51.u76"));
                        }
                    }
                    if (card_duel_rival == 20) {
                        say(narrator, text("s219.sec51.u91"));
                        if (card_duel_progress == 5) {
                            give_card(45);    // leomon
                            card_duel_progress = 6;
                            say(tamer, text("s219.sec51.u76"));
                        }
                    }
                    if (card_duel_rival == 21) {
                        say(narrator, text("s219.sec51.u94"));
                        if (card_duel_progress == 6) {
                            give_card(5);    // myotismon
                            card_duel_progress = 7;
                            say(tamer, text("s219.sec51.u76"));
                        }
                    }
                    if (card_duel_rival == 22) {
                        say(narrator, text("s219.sec51.u97"));
                        if (card_duel_progress == 7) {
                            give_card(12);    // andromon
                            card_duel_progress = 8;
                            say(tamer, text("s219.sec51.u76"));
                        }
                    }
                    if (card_duel_rival == 23) {
                        say(narrator, text("s219.sec51.u100"));
                        if (card_duel_progress == 8) {
                            give_card(8);    // monzaemon
                            card_duel_progress = 9;
                            say(tamer, text("s219.sec51.u76"));
                        }
                    }
                    // ours: every rival beaten gives medal 29, Card Master, with the base's medal line
                    if (card_duel_progress >= 9 && !engine.medal_card_master) {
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
                } else {
                    say(tamer, text("s219.sec51.u73"));
                }
            }
            text("s219.sec51.m0.o1") => {}
            cancel => {}
        }
    """)

# the section table, in the order of the original header
sections(254, 51)
