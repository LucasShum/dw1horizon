# The story's saved state (design/story-bible.md §3, §8): the roots broken, the memory fragments read, and each decision's
# window. Every file of the story imports what it needs from here.
from dw import *

# The Great Canyon (§3.2). When Ogremon escapes down the elevator the chase is offered. Turned down, or the Motor left
# alone, the elevator goes down again later: only breaking the Motor ends the way down.
class Canyon(Quest):
    OPEN = auto()         # the fortress not cleared yet, or cleared and the chase not answered
    CHASING = auto()      # "After him!": the way down is open
    SETTLED = auto()      # the Motor broken or left, or the chase turned down (the lift offers the way down until R1)

root1 = flag()            # R1: the Motor broken (the canyon sinks, the crack stays open)
birdramon_gone = flag()   # legacy departure bit; reserved for old saves, ignored by bridge recruitment

# MasterTyrannomon's post (§3.1f): guided, the secret passage to the Bone Field opens and the slow side loses its keeper
# (the Brachiomon move on, until the keeper comes back from the field having told M11); kept, the passage stays shut for
# this visit: entering the screen again clears post_kept and the offer comes back.
post_guided = flag()
post_kept = flag()

# The collection (§3.4): SkullGreymon kept (the original: to the Arena) or laid to rest (R2: the bones go back to the
# rune circle, the Crypt under the basement opens; SkullGreymon walks back to the city by itself and Jijimon tells it, the
# second time the tamer comes home). Kept, Myotismon can still close the circle later (mansion-55.py).
root2 = flag()

# The soul (§3.7): at the Wall of Hearts Angemon offers to open it and stay as its door (R3: the island remembers, Angemon
# keeps the door for a while and comes back to the city by itself, told by Jijimon), or comes back to the city at once
# (the original; the wall stays frozen until the tamer goes down to it again).
root3 = flag()
vault_kept = flag()
thaw_told = flag()               # the wall's thaw was told on 311; from then on the statue room lets the tamer pass

# Mt. Infinity (§3.9): Devimon's shortcut (only with R2) skips the climb from 247 to the Infinity Engine room. Megadramon
# stays on its terrace, and Devimon waits in the Engine Room for the fight it did not have on 247.
shortcut_taken = flag()
devimon_fought = flag()

# The memory the city keeps (§2.6): one flag per fragment, and their count, which the endings read.
memories = counter()
m5_notebook = flag()      # M5: Analogman's first notebook, in the Engine Room
m2_stone = flag()         # M2: Leomon read the second stone, in the shrine's second chamber (304)
m11_field = flag()        # M11: MasterTyrannomon and Brachiomon tell how the war ended, on the Bone Field (306)
m6_notebook = flag()      # M6: Analogman's second notebook, among SkullGreymon's bones in the lab (67)
m9_library = flag()       # M9: Myotismon reads the library's old writing in the Crypt (308)
m4_legend = flag()        # M4: the end of the legend ("Not fight: call"): from Cherrymon, or the melted wall
m7_thaw = flag()          # M7: the Wall of Hearts melted
m12_shore = flag()        # M12: the wet notebook of the human ship on the Drowned Shore (309)
m8_birdramon = flag()     # M8: Birdramon carried another human up the mountain (the way up, Birdra Transport)
notebook3 = flag()        # the third notebook, in the Infinity Engine room (312): read on every path, not a fragment

# The ending (§3.10, §4): the key chain given to Analogman at the summit (KC: the tamer stays, ending 4.3).
key_given = flag()

# Something new was remembered since Jijimon last counted (he tells it at the next talk, jijimons-house.py).
memory_news = flag()

# The gear (§3.6): to the Robot House (the original: the Toys' song, Monzaemon) or first to Andromon, who reads it (the
# archive complete, M3 counted twice: it holds the war) and leaves it with the tamer for the Robot House. Given to the Toys
# first, Hagurumon lets Andromon read it later.
gear_for_andromon = flag()
m3_archive = flag()       # M3 complete: Andromon reads the whole war from the archive, with the old gear

# Airdramon (§3.9): in the ambush in the city Jijimon shouts not to kill him; held back or beaten he is carried to
# Jijimon's house and healed (the original, AIR). 0.0.2 could leave this flag set: nothing sets it now, and the old saves'
# Airdramon recovers (arcs/summit/old-saves.py; the summit's fallback rescue while it is still set).
airdramon_killed = flag()

# The kennel of the Seam (design/arc-seam.md, §3.8): H, the named hunter beaten; the Gekomon in its cage goes to the city.
hunter_beaten = flag()

# WaruSeadramon (§3.3): after the cave, Whamon offers to chase him off. Chased: five days with no ferry, then the sea is
# safe. Let go: the first crossing to Factorial Town after Giromon has joined, WaruSeadramon ambushes them at its dock;
# lost, Whamon is hurt and the ferry is closed for ten days.
seadramon_chased = flag()
seadramon_let_go = flag()
whamon_left_day = counter()
# Year + 1 (1-100); the previously unused saved slot is zero in older saves.
# An undated old wait is retired on the next dock visit rather than guessing its age.
whamon_left_year = counter()
sea_ambush_fought = flag()
whamon_hurt = flag()

# The rumours (§3.0): Yuramon offers to spread the word that a human has come. Spread: the island hears of the tamer
# sooner (Greymon comes at prosperity 10, not 15), and so do the hunters (a Gururumon at night in Native Forest and in
# Gear Savanna from the start). Kept quiet: the original pace.
rumours_asked = flag()
rumours_spread = flag()
greymon_armed_by_old_disc = flag()    # 0.0.2 set it with Greymon's challenge on entering File City: see arcs/rumours/yuramon.py

# The fog (§3.1d): Cherrymon clears it after its tale (the original) or keeps the forest hidden: then no hunters in
# Misty Trees, and the end of the legend (M4) only comes after Toy Town, when the tamer asks it to clear the fog.
fog_kept = flag()

# The hunters (§3.8): each root broken raises Analogman's alarm, and the hunters ambush the tamer once in that root's
# land at night, each time stronger; with H (the kennel's hunter beaten) they come with no escort.
ambush1_fought = flag()
ambush2_fought = flag()
ambush3_fought = flag()

# The factory (§3.5): after the town reopens, Andromon asks whether to restart the factory (the original) or put all its
# power into the archive (M3+: the archive tells where the three stations are; the remodelling machine is off and the
# Geremon and PlatinumSukamon of the town leave, until Andromon offers the power back on a later visit).
factory_asked = flag()
factory_kept_shut = flag()
m3_stations = flag()      # M3+: the archive, with all the power, tells of the three stations (counts one)

# The crater cleft is a return route, unlocked on every Bone Field arrival (including old saves).
bone_field_visited = flag()

# Shared first sighting of either rumour hunter in Native Forest or Gear Savanna.
hunter_noticed = flag()
HUNTER_PRESENT_PSTAT = 120  # unsaved night-model witness, reset on either hunter screen

# After the ending (arcs/postgame/blackwargreymon.py): the first win in the Back Dimension pays once; the fight itself stays.
rift_duel_won = flag()

# The Analogman cycle (arcs/postgame/README.md), NEW DIGIMON on: no flag of its own (the original engine's free flags are
# all taken). The portal (pstat 16) says where it stands: 0 with Koromon not recruited, Analogman away (his 20 days on
# days_since_passed_out); 3, 1, 2 the Generals one after another; 4 the door open (the fragments in the machine).
# Machinedramon's 20 days: garurumon_promise_days (see arcs/factory/README.md).
CHAOS_DOOR_OPEN = 4
# A scratch pstat set by the first win over NeoCrimson: the ending goes on at Jijimon's house, which clears it.
NEO_THANKS = 238

# Resident challenges (postgame, content/tables/resident-challenges.json): two pools, each with its own challenger var
# (its row + 1, 0 = nobody) and tried flag: `challenger` for the original game's residents, `new_challenger` for Horizon's
# new ones (closed until every one of them is recruited). At midnight the executable writes each open pool's challenger
# and clears its tried flag; the bag (one bit per row already sent out this cycle) is the executable's own, in the saved
# wide registers w10-w14 that no script uses. A beaten challenger's var gets CHALLENGE_BEATEN added: it goes home and
# the site's wild Digimon come back (the site is `alone` while its var equals the row's constant). ARMED: a scratch pstat
# the talk sets to 1 (original pool) or 2 (new pool) just before the fight, so that the executable gives that one battle
# the challenge's stats (the battle clears it). The rows are numbered in the saved vars and the bag: once released, rows
# are only ever appended.
news_r1 = flag()          # Shell News (Shellmon's talk or the File City board): the canyon sinks
news_r2 = flag()          # ... Myotismon closes his collection
news_r3 = flag()          # ... Freezeland thaw
news_m3 = flag()          # ... what the Factory remembers
news_kiwimon = flag()     # ... Kiwimon is missing
news_hawkmon = flag()     # Shellmon told of the lone bird on the Great Canyon ledge (after Birdramon joins): Hawkmon is there from then on
challenger = counter()
challenge_tried = flag()
new_challenger = counter()
new_challenge_tried = flag()
CHALLENGE_BEATEN = 128
CHALLENGE_ARMED = 239
CH_ARMADILLOMON = 1
CH_CANDLEMON = 2
CH_GABUMON = 3
CH_DIGMON = 4
CH_STARMON = 5
CH_LEOMON = 6
CH_TRICERAMON = 7
CH_DATAMON = 8
CH_GIROMON = 9
CH_MONZAEMON = 10
CH_AGUMON = 11
CH_BETAMON = 12
CH_GREYMON = 13
CH_TYRANNOMON = 14
CH_MERAMON = 15
CH_SEADRAMON = 16
CH_NUMEMON = 17
CH_MAMEMON = 18
CH_ELECMON = 19
CH_KABUTERIMON = 20
CH_ANGEMON = 21
CH_BIRDRAMON = 22
CH_GARURUMON = 23
CH_FRIGIMON = 24
CH_WHAMON = 25
CH_VEGIEMON = 26
CH_SKULLGREYMON = 27
CH_METALMAMEMON = 28
CH_VADEMON = 29
CH_PATAMON = 30
CH_KUNEMON = 31
CH_UNIMON = 32
CH_OGREMON = 33
CH_SHELLMON = 34
CH_CENTARUMON = 35
CH_BAKEMON = 36
CH_DRIMOGEMON = 37
CH_SUKAMON = 38
CH_ANDROMON = 39
CH_ETEMON = 40
CH_BIYOMON = 41
CH_PALMON = 42
CH_MONOCHROMON = 43
CH_COELAMON = 44
CH_KOKATORIMON = 45
CH_KUWAGAMON = 46
CH_MOJYAMON = 47
CH_NANIMON = 48
CH_MEGADRAMON = 49
CH_PIXIMON = 50
CH_DIGITAMAMON = 51
CH_PENGUINMON = 52
CH_NINJAMON = 53
CH_MYOTISMON = 54
CH_WARUMONZAEMON = 55
CH_HAWKMON = 56
CH_PHANTOMON = 57
CH_WIZARDMON = 58
CH_SOLARMON = 59
CH_MUSHROOMON = 60
CH_MAMMOTHMON = 61
CH_FLORAMON = 62
CH_PUMPKINMON = 63
CH_KIWIMON = 64
CH_TAPIRMON = 65
CH_CLOCKMON = 66
CH_KNIGHTMON = 67
CH_KOTEMON = 68
CH_BEARMON = 69

# Daily gifts (Mushroomon in the Clinic, Pumpkinmon in the Scrap Office, and the five weather visitors) share one number:
# (clock.day + 1) * 8 + who has given today (1 Mushroomon, 2 Pumpkinmon, 4 a weather visitor: one stat item a day for all
# of them together; 0 is "never"). A missed day is lost, never stacked. The original engine compares a saved number with
# constants only, so each file counts the day down by one and the number down by eight in scratch pstats 87-89
# (gift_was_today; no yield inside); what is left is today's givers. There is no free saved counter left (8-15), so the
# weather mark lives here.
daily_gifts = counter()

# Card rivals (docs/mods/card-duels.md): a rival's talk offers its duel while the dispenser has been opened once (pstat 162,
# card_duel_progress, not 0) and its trigger is clear; the duel's first win sets it (trigger 0x9000 + the rival's bit in
# tools/card_duel.py RIVALS: the saved wide registers w0-w1, kept by New Game Plus)
CARD_RIVAL_PALMON = 0x9000
CARD_RIVAL_PENGUINMON = 0x9001
CARD_RIVAL_MERAMON = 0x9002
CARD_RIVAL_BAKEMON = 0x9003
CARD_RIVAL_LEOMON = 0x9004
CARD_RIVAL_MYOTISMON = 0x9005
CARD_RIVAL_ANDROMON = 0x9006
CARD_RIVAL_MONZAEMON = 0x9007
CARD_RIVAL_VEGIEMON = CARD_RIVAL_PALMON    # the farm seat: whoever keeps the meat farm
CARD_RIVAL_BOTAMON = 0x9008
CARD_RIVAL_POYOMON = 0x9009
CARD_RIVAL_PUNIMON = 0x900A
CARD_RIVAL_KOROMON = 0x900B
CARD_RIVAL_TOKOMON = 0x900C
CARD_RIVAL_DEMIMERAMON = 0x900D
CARD_RIVAL_SUKAMON = 0x900E
CARD_RIVAL_GEKOMON = 0x900F
CARD_RIVAL_DRIMOGEMON = 0x9010
CARD_RIVAL_KABUTERIMON = 0x9011
CARD_RIVAL_KUWAGAMON = 0x9012
CARD_RIVAL_MONOCHROMON = 0x9013
CARD_RIVAL_SABERDRAMON = 0x9014
