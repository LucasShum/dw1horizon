# File City's Shell News board (script 208, the library the board's use tile jumps to). Horizon adds two issues to the
# board's reading loop, No. 9 (the missing Kiwimon) and No. 10 (the lone lookout), so the board reads as one list of ten:
# Back goes to the next older issue, Next to the next newer one, whichever exist for this tamer. The base's own loop
# (story/base/zones/libraries/s208) only knows eight issues, so this handler runs the whole reader and ends the use
# (`return;`): the pages are the base's own (text s208.sec82.u0..u7, with their flags and conditions) and the two new
# ones, in the order newest first. Reading is what sets the flags the rest of the story waits for: the lone lookout's
# news is what sends the tamer to Hawkmon (arcs/residents/hawkmon.py).
from dw import *
from dw.names import *
from ...state import news_kiwimon, news_hawkmon


lib = script(208)                 # no screen of the Screen list


@lib.on_use(2, when=shellmon_newspaper_started)
def board_news():
    if myotismon_freed and not recruited(Species.Kiwimon):
        news_kiwimon.set()
    if recruited(Species.Birdramon) and not recruited(Species.Hawkmon):
        news_hawkmon.set()
    if news_kiwimon and not news_kiwimon:
        # the raw reader below says these named lines; naming them here puts them in the bank
        narrator.say(t("shellnews.n9.0"))
        narrator.say(t("shellnews.n9.1"))
        narrator.say(t("shellnews.n9.2"))
        narrator.say(t("shellnews.n9.3"))
        narrator.say(t("shellnews.n9.4"))
        narrator.say(t("shellnews.n9.5"))
        narrator.say(t("shellnews.n10.0"))
        narrator.say(t("shellnews.n10.1"))
        narrator.say(t("shellnews.n10.2"))
        narrator.say(t("shellnews.n10.3"))
        narrator.say(t("shellnews.n10.4"))
        narrator.say(t("shellnews.n10.5"))
        narrator.say(t("shellnews.n10.6"))
        narrator.say(t("shellnews.n10.7"))
        narrator.say(t("shellnews.n10.8"))
    # pg_<issue>: each page, then its menu; 10 = pg_n10, 9 = pg_n9, 8..1 = pg_u0..pg_u7 (the base's keys)
    dws(r'''
entity_set_rotation(tamer, 3152);
wait(5);
if (is_recruited(species(21))) { goto pg_n10; } if (myotismon_freed) { goto pg_n9; } if (mystery_circles_grown_seen && engine.prosperity >= 45) { goto pg_u0; } if (is_recruited(species("SkullGreymon"))) { goto pg_u1; } if (engine.prosperity >= 35 && myotismon_freed) { goto pg_u2; } if (engine.prosperity >= 25) { goto pg_u3; } if (engine.prosperity >= 20) { goto pg_u4; } if (engine.prosperity >= 15) { goto pg_u5; } if (mystery_circles_first_seen) { goto pg_u6; } goto pg_u7;
pg_n10:
set_textbox_size(entity(0), 21, 10); show_textbox(page(text("what-the-island-forgot:shellnews.n10.0"), text("what-the-island-forgot:shellnews.n10.1"), text("what-the-island-forgot:shellnews.n10.2"), text("what-the-island-forgot:shellnews.n10.3"), text("what-the-island-forgot:shellnews.n10.4"), text("what-the-island-forgot:shellnews.n10.5"), text("what-the-island-forgot:shellnews.n10.6"), text("what-the-island-forgot:shellnews.n10.7"), text("what-the-island-forgot:shellnews.n10.8"))); fadeout_hud(0); 
goto nn_n10;
hn_n10:
if (myotismon_freed) { goto bns_n10; } if (mystery_circles_grown_seen && engine.prosperity >= 45) { goto bns_n10; } if (is_recruited(species("SkullGreymon"))) { goto bns_n10; } if (engine.prosperity >= 35 && myotismon_freed) { goto bns_n10; } if (engine.prosperity >= 25) { goto bns_n10; } if (engine.prosperity >= 20) { goto bns_n10; } if (engine.prosperity >= 15) { goto bns_n10; } if (mystery_circles_first_seen) { goto bns_n10; } goto bns_n10; goto ns_n10;
nn_n10:
if (myotismon_freed) { goto bs_n10; } if (mystery_circles_grown_seen && engine.prosperity >= 45) { goto bs_n10; } if (is_recruited(species("SkullGreymon"))) { goto bs_n10; } if (engine.prosperity >= 35 && myotismon_freed) { goto bs_n10; } if (engine.prosperity >= 25) { goto bs_n10; } if (engine.prosperity >= 20) { goto bs_n10; } if (engine.prosperity >= 15) { goto bs_n10; } if (mystery_circles_first_seen) { goto bs_n10; } goto bs_n10; goto s_n10;
bns_n10:
choice(narrator) { text("s208.sec82.m1.o0") => { if (myotismon_freed) { goto pg_n9; } if (mystery_circles_grown_seen && engine.prosperity >= 45) { goto pg_u0; } if (is_recruited(species("SkullGreymon"))) { goto pg_u1; } if (engine.prosperity >= 35 && myotismon_freed) { goto pg_u2; } if (engine.prosperity >= 25) { goto pg_u3; } if (engine.prosperity >= 20) { goto pg_u4; } if (engine.prosperity >= 15) { goto pg_u5; } if (mystery_circles_first_seen) { goto pg_u6; } goto pg_u7;  return; } text("s208.sec82.m1.o1") => {  return; } text("s208.sec82.m1.o2") or cancel => { return; } } return;
ns_n10:
choice(narrator) { text("s208.sec82.m1.o1") => {  return; } text("s208.sec82.m1.o2") or cancel => { return; } } return;
bs_n10:
choice(narrator) { text("s208.sec82.m1.o0") => { if (myotismon_freed) { goto pg_n9; } if (mystery_circles_grown_seen && engine.prosperity >= 45) { goto pg_u0; } if (is_recruited(species("SkullGreymon"))) { goto pg_u1; } if (engine.prosperity >= 35 && myotismon_freed) { goto pg_u2; } if (engine.prosperity >= 25) { goto pg_u3; } if (engine.prosperity >= 20) { goto pg_u4; } if (engine.prosperity >= 15) { goto pg_u5; } if (mystery_circles_first_seen) { goto pg_u6; } goto pg_u7;  return; } text("s208.sec82.m1.o2") or cancel => { return; } } return;
s_n10:
choice(narrator) { text("s208.sec82.m1.o2") or cancel => { return; } } return;
pg_n9:
set_textbox_size(entity(0), 21, 9); show_textbox(page(text("what-the-island-forgot:shellnews.n9.0"), text("what-the-island-forgot:shellnews.n9.1"), text("what-the-island-forgot:shellnews.n9.2"), text("what-the-island-forgot:shellnews.n9.3"), text("what-the-island-forgot:shellnews.n9.4"), text("what-the-island-forgot:shellnews.n9.5"))); fadeout_hud(0); 
if (is_recruited(species(21))) { goto hn_n9; } goto nn_n9;
hn_n9:
if (mystery_circles_grown_seen && engine.prosperity >= 45) { goto bns_n9; } if (is_recruited(species("SkullGreymon"))) { goto bns_n9; } if (engine.prosperity >= 35 && myotismon_freed) { goto bns_n9; } if (engine.prosperity >= 25) { goto bns_n9; } if (engine.prosperity >= 20) { goto bns_n9; } if (engine.prosperity >= 15) { goto bns_n9; } if (mystery_circles_first_seen) { goto bns_n9; } goto bns_n9; goto ns_n9;
nn_n9:
if (mystery_circles_grown_seen && engine.prosperity >= 45) { goto bs_n9; } if (is_recruited(species("SkullGreymon"))) { goto bs_n9; } if (engine.prosperity >= 35 && myotismon_freed) { goto bs_n9; } if (engine.prosperity >= 25) { goto bs_n9; } if (engine.prosperity >= 20) { goto bs_n9; } if (engine.prosperity >= 15) { goto bs_n9; } if (mystery_circles_first_seen) { goto bs_n9; } goto bs_n9; goto s_n9;
bns_n9:
choice(narrator) { text("s208.sec82.m1.o0") => { if (mystery_circles_grown_seen && engine.prosperity >= 45) { goto pg_u0; } if (is_recruited(species("SkullGreymon"))) { goto pg_u1; } if (engine.prosperity >= 35 && myotismon_freed) { goto pg_u2; } if (engine.prosperity >= 25) { goto pg_u3; } if (engine.prosperity >= 20) { goto pg_u4; } if (engine.prosperity >= 15) { goto pg_u5; } if (mystery_circles_first_seen) { goto pg_u6; } goto pg_u7;  return; } text("s208.sec82.m1.o1") => { if (is_recruited(species(21))) { goto pg_n10; }  return; } text("s208.sec82.m1.o2") or cancel => { return; } } return;
ns_n9:
choice(narrator) { text("s208.sec82.m1.o1") => { if (is_recruited(species(21))) { goto pg_n10; }  return; } text("s208.sec82.m1.o2") or cancel => { return; } } return;
bs_n9:
choice(narrator) { text("s208.sec82.m1.o0") => { if (mystery_circles_grown_seen && engine.prosperity >= 45) { goto pg_u0; } if (is_recruited(species("SkullGreymon"))) { goto pg_u1; } if (engine.prosperity >= 35 && myotismon_freed) { goto pg_u2; } if (engine.prosperity >= 25) { goto pg_u3; } if (engine.prosperity >= 20) { goto pg_u4; } if (engine.prosperity >= 15) { goto pg_u5; } if (mystery_circles_first_seen) { goto pg_u6; } goto pg_u7;  return; } text("s208.sec82.m1.o2") or cancel => { return; } } return;
s_n9:
choice(narrator) { text("s208.sec82.m1.o2") or cancel => { return; } } return;
pg_u0:
set_textbox_size(entity(0), 21, 10); show_textbox(text("s208.sec82.u0")); fadeout_hud(0); vademon_encounter_ready = true;
if (myotismon_freed) { goto hn_u0; } if (is_recruited(species(21))) { goto hn_u0; } goto nn_u0;
hn_u0:
if (is_recruited(species("SkullGreymon"))) { goto bns_u0; } if (engine.prosperity >= 35 && myotismon_freed) { goto bns_u0; } if (engine.prosperity >= 25) { goto bns_u0; } if (engine.prosperity >= 20) { goto bns_u0; } if (engine.prosperity >= 15) { goto bns_u0; } if (mystery_circles_first_seen) { goto bns_u0; } goto bns_u0; goto ns_u0;
nn_u0:
if (is_recruited(species("SkullGreymon"))) { goto bs_u0; } if (engine.prosperity >= 35 && myotismon_freed) { goto bs_u0; } if (engine.prosperity >= 25) { goto bs_u0; } if (engine.prosperity >= 20) { goto bs_u0; } if (engine.prosperity >= 15) { goto bs_u0; } if (mystery_circles_first_seen) { goto bs_u0; } goto bs_u0; goto s_u0;
bns_u0:
choice(narrator) { text("s208.sec82.m1.o0") => { if (is_recruited(species("SkullGreymon"))) { goto pg_u1; } if (engine.prosperity >= 35 && myotismon_freed) { goto pg_u2; } if (engine.prosperity >= 25) { goto pg_u3; } if (engine.prosperity >= 20) { goto pg_u4; } if (engine.prosperity >= 15) { goto pg_u5; } if (mystery_circles_first_seen) { goto pg_u6; } goto pg_u7;  return; } text("s208.sec82.m1.o1") => { if (myotismon_freed) { goto pg_n9; } if (is_recruited(species(21))) { goto pg_n10; }  return; } text("s208.sec82.m1.o2") or cancel => { return; } } return;
ns_u0:
choice(narrator) { text("s208.sec82.m1.o1") => { if (myotismon_freed) { goto pg_n9; } if (is_recruited(species(21))) { goto pg_n10; }  return; } text("s208.sec82.m1.o2") or cancel => { return; } } return;
bs_u0:
choice(narrator) { text("s208.sec82.m1.o0") => { if (is_recruited(species("SkullGreymon"))) { goto pg_u1; } if (engine.prosperity >= 35 && myotismon_freed) { goto pg_u2; } if (engine.prosperity >= 25) { goto pg_u3; } if (engine.prosperity >= 20) { goto pg_u4; } if (engine.prosperity >= 15) { goto pg_u5; } if (mystery_circles_first_seen) { goto pg_u6; } goto pg_u7;  return; } text("s208.sec82.m1.o2") or cancel => { return; } } return;
s_u0:
choice(narrator) { text("s208.sec82.m1.o2") or cancel => { return; } } return;
pg_u1:
set_textbox_size(entity(0), 21, 10); show_textbox(text("s208.sec82.u1")); fadeout_hud(0); skullgreymon_debut_news_read = true;
if (mystery_circles_grown_seen && engine.prosperity >= 45) { goto hn_u1; } if (myotismon_freed) { goto hn_u1; } if (is_recruited(species(21))) { goto hn_u1; } goto nn_u1;
hn_u1:
if (engine.prosperity >= 35 && myotismon_freed) { goto bns_u1; } if (engine.prosperity >= 25) { goto bns_u1; } if (engine.prosperity >= 20) { goto bns_u1; } if (engine.prosperity >= 15) { goto bns_u1; } if (mystery_circles_first_seen) { goto bns_u1; } goto bns_u1; goto ns_u1;
nn_u1:
if (engine.prosperity >= 35 && myotismon_freed) { goto bs_u1; } if (engine.prosperity >= 25) { goto bs_u1; } if (engine.prosperity >= 20) { goto bs_u1; } if (engine.prosperity >= 15) { goto bs_u1; } if (mystery_circles_first_seen) { goto bs_u1; } goto bs_u1; goto s_u1;
bns_u1:
choice(narrator) { text("s208.sec82.m1.o0") => { if (engine.prosperity >= 35 && myotismon_freed) { goto pg_u2; } if (engine.prosperity >= 25) { goto pg_u3; } if (engine.prosperity >= 20) { goto pg_u4; } if (engine.prosperity >= 15) { goto pg_u5; } if (mystery_circles_first_seen) { goto pg_u6; } goto pg_u7;  return; } text("s208.sec82.m1.o1") => { if (mystery_circles_grown_seen && engine.prosperity >= 45) { goto pg_u0; } if (myotismon_freed) { goto pg_n9; } if (is_recruited(species(21))) { goto pg_n10; }  return; } text("s208.sec82.m1.o2") or cancel => { return; } } return;
ns_u1:
choice(narrator) { text("s208.sec82.m1.o1") => { if (mystery_circles_grown_seen && engine.prosperity >= 45) { goto pg_u0; } if (myotismon_freed) { goto pg_n9; } if (is_recruited(species(21))) { goto pg_n10; }  return; } text("s208.sec82.m1.o2") or cancel => { return; } } return;
bs_u1:
choice(narrator) { text("s208.sec82.m1.o0") => { if (engine.prosperity >= 35 && myotismon_freed) { goto pg_u2; } if (engine.prosperity >= 25) { goto pg_u3; } if (engine.prosperity >= 20) { goto pg_u4; } if (engine.prosperity >= 15) { goto pg_u5; } if (mystery_circles_first_seen) { goto pg_u6; } goto pg_u7;  return; } text("s208.sec82.m1.o2") or cancel => { return; } } return;
s_u1:
choice(narrator) { text("s208.sec82.m1.o2") or cancel => { return; } } return;
pg_u2:
set_textbox_size(entity(0), 21, 8); show_textbox(text("s208.sec82.u2")); fadeout_hud(0); if (!is_recruited(species("SkullGreymon")) && !myotismon_joined_city) { unrecruit(species("Myotismon")); myotismon_missing = true; }
if (is_recruited(species("SkullGreymon"))) { goto hn_u2; } if (mystery_circles_grown_seen && engine.prosperity >= 45) { goto hn_u2; } if (myotismon_freed) { goto hn_u2; } if (is_recruited(species(21))) { goto hn_u2; } goto nn_u2;
hn_u2:
if (engine.prosperity >= 25) { goto bns_u2; } if (engine.prosperity >= 20) { goto bns_u2; } if (engine.prosperity >= 15) { goto bns_u2; } if (mystery_circles_first_seen) { goto bns_u2; } goto bns_u2; goto ns_u2;
nn_u2:
if (engine.prosperity >= 25) { goto bs_u2; } if (engine.prosperity >= 20) { goto bs_u2; } if (engine.prosperity >= 15) { goto bs_u2; } if (mystery_circles_first_seen) { goto bs_u2; } goto bs_u2; goto s_u2;
bns_u2:
choice(narrator) { text("s208.sec82.m1.o0") => { if (engine.prosperity >= 25) { goto pg_u3; } if (engine.prosperity >= 20) { goto pg_u4; } if (engine.prosperity >= 15) { goto pg_u5; } if (mystery_circles_first_seen) { goto pg_u6; } goto pg_u7;  return; } text("s208.sec82.m1.o1") => { if (is_recruited(species("SkullGreymon"))) { goto pg_u1; } if (mystery_circles_grown_seen && engine.prosperity >= 45) { goto pg_u0; } if (myotismon_freed) { goto pg_n9; } if (is_recruited(species(21))) { goto pg_n10; }  return; } text("s208.sec82.m1.o2") or cancel => { return; } } return;
ns_u2:
choice(narrator) { text("s208.sec82.m1.o1") => { if (is_recruited(species("SkullGreymon"))) { goto pg_u1; } if (mystery_circles_grown_seen && engine.prosperity >= 45) { goto pg_u0; } if (myotismon_freed) { goto pg_n9; } if (is_recruited(species(21))) { goto pg_n10; }  return; } text("s208.sec82.m1.o2") or cancel => { return; } } return;
bs_u2:
choice(narrator) { text("s208.sec82.m1.o0") => { if (engine.prosperity >= 25) { goto pg_u3; } if (engine.prosperity >= 20) { goto pg_u4; } if (engine.prosperity >= 15) { goto pg_u5; } if (mystery_circles_first_seen) { goto pg_u6; } goto pg_u7;  return; } text("s208.sec82.m1.o2") or cancel => { return; } } return;
s_u2:
choice(narrator) { text("s208.sec82.m1.o2") or cancel => { return; } } return;
pg_u3:
set_textbox_size(entity(0), 21, 9); show_textbox(text("s208.sec82.u3")); fadeout_hud(0); 
if (engine.prosperity >= 35 && myotismon_freed) { goto hn_u3; } if (is_recruited(species("SkullGreymon"))) { goto hn_u3; } if (mystery_circles_grown_seen && engine.prosperity >= 45) { goto hn_u3; } if (myotismon_freed) { goto hn_u3; } if (is_recruited(species(21))) { goto hn_u3; } goto nn_u3;
hn_u3:
if (engine.prosperity >= 20) { goto bns_u3; } if (engine.prosperity >= 15) { goto bns_u3; } if (mystery_circles_first_seen) { goto bns_u3; } goto bns_u3; goto ns_u3;
nn_u3:
if (engine.prosperity >= 20) { goto bs_u3; } if (engine.prosperity >= 15) { goto bs_u3; } if (mystery_circles_first_seen) { goto bs_u3; } goto bs_u3; goto s_u3;
bns_u3:
choice(narrator) { text("s208.sec82.m1.o0") => { if (engine.prosperity >= 20) { goto pg_u4; } if (engine.prosperity >= 15) { goto pg_u5; } if (mystery_circles_first_seen) { goto pg_u6; } goto pg_u7;  return; } text("s208.sec82.m1.o1") => { if (engine.prosperity >= 35 && myotismon_freed) { goto pg_u2; } if (is_recruited(species("SkullGreymon"))) { goto pg_u1; } if (mystery_circles_grown_seen && engine.prosperity >= 45) { goto pg_u0; } if (myotismon_freed) { goto pg_n9; } if (is_recruited(species(21))) { goto pg_n10; }  return; } text("s208.sec82.m1.o2") or cancel => { return; } } return;
ns_u3:
choice(narrator) { text("s208.sec82.m1.o1") => { if (engine.prosperity >= 35 && myotismon_freed) { goto pg_u2; } if (is_recruited(species("SkullGreymon"))) { goto pg_u1; } if (mystery_circles_grown_seen && engine.prosperity >= 45) { goto pg_u0; } if (myotismon_freed) { goto pg_n9; } if (is_recruited(species(21))) { goto pg_n10; }  return; } text("s208.sec82.m1.o2") or cancel => { return; } } return;
bs_u3:
choice(narrator) { text("s208.sec82.m1.o0") => { if (engine.prosperity >= 20) { goto pg_u4; } if (engine.prosperity >= 15) { goto pg_u5; } if (mystery_circles_first_seen) { goto pg_u6; } goto pg_u7;  return; } text("s208.sec82.m1.o2") or cancel => { return; } } return;
s_u3:
choice(narrator) { text("s208.sec82.m1.o2") or cancel => { return; } } return;
pg_u4:
set_textbox_size(entity(0), 21, 10); show_textbox(text("s208.sec82.u4")); fadeout_hud(0); 
if (engine.prosperity >= 25) { goto hn_u4; } if (engine.prosperity >= 35 && myotismon_freed) { goto hn_u4; } if (is_recruited(species("SkullGreymon"))) { goto hn_u4; } if (mystery_circles_grown_seen && engine.prosperity >= 45) { goto hn_u4; } if (myotismon_freed) { goto hn_u4; } if (is_recruited(species(21))) { goto hn_u4; } goto nn_u4;
hn_u4:
if (engine.prosperity >= 15) { goto bns_u4; } if (mystery_circles_first_seen) { goto bns_u4; } goto bns_u4; goto ns_u4;
nn_u4:
if (engine.prosperity >= 15) { goto bs_u4; } if (mystery_circles_first_seen) { goto bs_u4; } goto bs_u4; goto s_u4;
bns_u4:
choice(narrator) { text("s208.sec82.m1.o0") => { if (engine.prosperity >= 15) { goto pg_u5; } if (mystery_circles_first_seen) { goto pg_u6; } goto pg_u7;  return; } text("s208.sec82.m1.o1") => { if (engine.prosperity >= 25) { goto pg_u3; } if (engine.prosperity >= 35 && myotismon_freed) { goto pg_u2; } if (is_recruited(species("SkullGreymon"))) { goto pg_u1; } if (mystery_circles_grown_seen && engine.prosperity >= 45) { goto pg_u0; } if (myotismon_freed) { goto pg_n9; } if (is_recruited(species(21))) { goto pg_n10; }  return; } text("s208.sec82.m1.o2") or cancel => { return; } } return;
ns_u4:
choice(narrator) { text("s208.sec82.m1.o1") => { if (engine.prosperity >= 25) { goto pg_u3; } if (engine.prosperity >= 35 && myotismon_freed) { goto pg_u2; } if (is_recruited(species("SkullGreymon"))) { goto pg_u1; } if (mystery_circles_grown_seen && engine.prosperity >= 45) { goto pg_u0; } if (myotismon_freed) { goto pg_n9; } if (is_recruited(species(21))) { goto pg_n10; }  return; } text("s208.sec82.m1.o2") or cancel => { return; } } return;
bs_u4:
choice(narrator) { text("s208.sec82.m1.o0") => { if (engine.prosperity >= 15) { goto pg_u5; } if (mystery_circles_first_seen) { goto pg_u6; } goto pg_u7;  return; } text("s208.sec82.m1.o2") or cancel => { return; } } return;
s_u4:
choice(narrator) { text("s208.sec82.m1.o2") or cancel => { return; } } return;
pg_u5:
set_textbox_size(entity(0), 21, 10); show_textbox(text("s208.sec82.u5")); fadeout_hud(0); 
if (engine.prosperity >= 20) { goto hn_u5; } if (engine.prosperity >= 25) { goto hn_u5; } if (engine.prosperity >= 35 && myotismon_freed) { goto hn_u5; } if (is_recruited(species("SkullGreymon"))) { goto hn_u5; } if (mystery_circles_grown_seen && engine.prosperity >= 45) { goto hn_u5; } if (myotismon_freed) { goto hn_u5; } if (is_recruited(species(21))) { goto hn_u5; } goto nn_u5;
hn_u5:
if (mystery_circles_first_seen) { goto bns_u5; } goto bns_u5; goto ns_u5;
nn_u5:
if (mystery_circles_first_seen) { goto bs_u5; } goto bs_u5; goto s_u5;
bns_u5:
choice(narrator) { text("s208.sec82.m1.o0") => { if (mystery_circles_first_seen) { goto pg_u6; } goto pg_u7;  return; } text("s208.sec82.m1.o1") => { if (engine.prosperity >= 20) { goto pg_u4; } if (engine.prosperity >= 25) { goto pg_u3; } if (engine.prosperity >= 35 && myotismon_freed) { goto pg_u2; } if (is_recruited(species("SkullGreymon"))) { goto pg_u1; } if (mystery_circles_grown_seen && engine.prosperity >= 45) { goto pg_u0; } if (myotismon_freed) { goto pg_n9; } if (is_recruited(species(21))) { goto pg_n10; }  return; } text("s208.sec82.m1.o2") or cancel => { return; } } return;
ns_u5:
choice(narrator) { text("s208.sec82.m1.o1") => { if (engine.prosperity >= 20) { goto pg_u4; } if (engine.prosperity >= 25) { goto pg_u3; } if (engine.prosperity >= 35 && myotismon_freed) { goto pg_u2; } if (is_recruited(species("SkullGreymon"))) { goto pg_u1; } if (mystery_circles_grown_seen && engine.prosperity >= 45) { goto pg_u0; } if (myotismon_freed) { goto pg_n9; } if (is_recruited(species(21))) { goto pg_n10; }  return; } text("s208.sec82.m1.o2") or cancel => { return; } } return;
bs_u5:
choice(narrator) { text("s208.sec82.m1.o0") => { if (mystery_circles_first_seen) { goto pg_u6; } goto pg_u7;  return; } text("s208.sec82.m1.o2") or cancel => { return; } } return;
s_u5:
choice(narrator) { text("s208.sec82.m1.o2") or cancel => { return; } } return;
pg_u6:
set_textbox_size(entity(0), 21, 9); show_textbox(text("s208.sec82.u6")); fadeout_hud(0); ufo_report_read = true;
if (engine.prosperity >= 15) { goto hn_u6; } if (engine.prosperity >= 20) { goto hn_u6; } if (engine.prosperity >= 25) { goto hn_u6; } if (engine.prosperity >= 35 && myotismon_freed) { goto hn_u6; } if (is_recruited(species("SkullGreymon"))) { goto hn_u6; } if (mystery_circles_grown_seen && engine.prosperity >= 45) { goto hn_u6; } if (myotismon_freed) { goto hn_u6; } if (is_recruited(species(21))) { goto hn_u6; } goto nn_u6;
hn_u6:
goto bns_u6; goto ns_u6;
nn_u6:
goto bs_u6; goto s_u6;
bns_u6:
choice(narrator) { text("s208.sec82.m1.o0") => { goto pg_u7;  return; } text("s208.sec82.m1.o1") => { if (engine.prosperity >= 15) { goto pg_u5; } if (engine.prosperity >= 20) { goto pg_u4; } if (engine.prosperity >= 25) { goto pg_u3; } if (engine.prosperity >= 35 && myotismon_freed) { goto pg_u2; } if (is_recruited(species("SkullGreymon"))) { goto pg_u1; } if (mystery_circles_grown_seen && engine.prosperity >= 45) { goto pg_u0; } if (myotismon_freed) { goto pg_n9; } if (is_recruited(species(21))) { goto pg_n10; }  return; } text("s208.sec82.m1.o2") or cancel => { return; } } return;
ns_u6:
choice(narrator) { text("s208.sec82.m1.o1") => { if (engine.prosperity >= 15) { goto pg_u5; } if (engine.prosperity >= 20) { goto pg_u4; } if (engine.prosperity >= 25) { goto pg_u3; } if (engine.prosperity >= 35 && myotismon_freed) { goto pg_u2; } if (is_recruited(species("SkullGreymon"))) { goto pg_u1; } if (mystery_circles_grown_seen && engine.prosperity >= 45) { goto pg_u0; } if (myotismon_freed) { goto pg_n9; } if (is_recruited(species(21))) { goto pg_n10; }  return; } text("s208.sec82.m1.o2") or cancel => { return; } } return;
bs_u6:
choice(narrator) { text("s208.sec82.m1.o0") => { goto pg_u7;  return; } text("s208.sec82.m1.o2") or cancel => { return; } } return;
s_u6:
choice(narrator) { text("s208.sec82.m1.o2") or cancel => { return; } } return;
pg_u7:
set_textbox_size(entity(0), 21, 9); show_textbox(text("s208.sec82.u7")); fadeout_hud(0); 
if (mystery_circles_first_seen) { goto hn_u7; } if (engine.prosperity >= 15) { goto hn_u7; } if (engine.prosperity >= 20) { goto hn_u7; } if (engine.prosperity >= 25) { goto hn_u7; } if (engine.prosperity >= 35 && myotismon_freed) { goto hn_u7; } if (is_recruited(species("SkullGreymon"))) { goto hn_u7; } if (mystery_circles_grown_seen && engine.prosperity >= 45) { goto hn_u7; } if (myotismon_freed) { goto hn_u7; } if (is_recruited(species(21))) { goto hn_u7; } goto nn_u7;
hn_u7:
goto ns_u7;
nn_u7:
goto s_u7;
bns_u7:
choice(narrator) { text("s208.sec82.m1.o0") => {  return; } text("s208.sec82.m1.o1") => { if (mystery_circles_first_seen) { goto pg_u6; } if (engine.prosperity >= 15) { goto pg_u5; } if (engine.prosperity >= 20) { goto pg_u4; } if (engine.prosperity >= 25) { goto pg_u3; } if (engine.prosperity >= 35 && myotismon_freed) { goto pg_u2; } if (is_recruited(species("SkullGreymon"))) { goto pg_u1; } if (mystery_circles_grown_seen && engine.prosperity >= 45) { goto pg_u0; } if (myotismon_freed) { goto pg_n9; } if (is_recruited(species(21))) { goto pg_n10; }  return; } text("s208.sec82.m1.o2") or cancel => { return; } } return;
ns_u7:
choice(narrator) { text("s208.sec82.m1.o1") => { if (mystery_circles_first_seen) { goto pg_u6; } if (engine.prosperity >= 15) { goto pg_u5; } if (engine.prosperity >= 20) { goto pg_u4; } if (engine.prosperity >= 25) { goto pg_u3; } if (engine.prosperity >= 35 && myotismon_freed) { goto pg_u2; } if (is_recruited(species("SkullGreymon"))) { goto pg_u1; } if (mystery_circles_grown_seen && engine.prosperity >= 45) { goto pg_u0; } if (myotismon_freed) { goto pg_n9; } if (is_recruited(species(21))) { goto pg_n10; }  return; } text("s208.sec82.m1.o2") or cancel => { return; } } return;
bs_u7:
choice(narrator) { text("s208.sec82.m1.o0") => {  return; } text("s208.sec82.m1.o2") or cancel => { return; } } return;
s_u7:
choice(narrator) { text("s208.sec82.m1.o2") or cancel => { return; } } return;
''')
