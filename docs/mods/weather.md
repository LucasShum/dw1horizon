# Weather

Outdoor screens can have light rain, a storm (rain, a darker picture and lightning), a blizzard, mist or a
sandstorm. It is drawn over the map, brings out a few wild Digimon that are seen in no other way, and tilts the
field battles fought under it.

OPTIONS has a **WEATHER** switch (ON by default); OFF, no screen has weather ([options](options.md)).

## When and where

- Every four game hours (0, 4, 8, 12, 16 and 20 h) each climate draws its weather again. The draw is a function of the
  year, the day, the block of hours and the climate, so nothing is stored or saved: leaving and coming back, or loading
  a save, finds the same weather, and every screen of a climate shares it.
- A screen has weather only if it has a day and night cycle. Interiors, caves and tunnels never do. Overdell Cemetery is
  the one exception: it is outdoors without a day and night cycle, and it has its climate all the same.
- When the block changes while the player stands on a screen, the weather fades in or out over a few seconds. On
  arriving at a screen it is already there.

| Climate | Areas | Chances per draw (of 32) |
|---|---|---|
| temperate | Native Forest, Coela Point, Dragon Eye Lake, Drill Tunnel Entrance, Digimon Bridge, Kunemon's Bed, Amida Forest, Green Gym, Volume Villa, Toy Town, File City, Ancient Glacial Region | rain 2, storm 1, mist 1 |
| jungle | Tropical Jungle, Mangrove Region, Geko Swamp, Beetle Land, Ancient Dino Region | rain 3, storm 2, mist 1 |
| mountain | Mt. Panorama (all four areas), Overdell, Ancient Speedy Region | rain 1, storm 2, mist 2 |
| desert | Great Canyon (all areas), Fortress Entrance | sandstorm 4 |
| savanna | Gear Savanna | sandstorm 2, rain 1, storm 1 |
| cold | Freezeland | blizzard 5 |
| misty | Misty Trees (its own mist is always there) | rain 3, storm 1 |
| wasteland | Trash Mountain, Overdell Cemetery | mist 2, rain 1 |

A new screen names its climate in its file (`"climate": "savanna"`, see `tools/screens.py`); without the key it never
has weather. The original areas' climates are the table `MOD_AREA_CLIMATE` of the patch, by area name.

## Forecast

`tools/weather.py` works the draw out as the game does:

```sh
python3 tools/weather.py odds
python3 tools/weather.py forecast jungle --day 3 --days 5
python3 tools/weather.py find blizzard cold        # the next date with it: set the clock there to test
python3 tools/weather.py check                     # its tables against the patch's
```

## Digimon of a weather

A screen's setup can place a Digimon only in one weather: the story language's `when=weather.rain` on a new NPC
(`storm`, `blizzard`, `mist`, `sandstorm`, `clear`; [story language](story-language.md)). The executable writes the
weather of the screen being loaded into the unsaved pstat 127, which the setup tests, so the Digimon is there when the
player arrives in that weather and stays until the screen is left; with WEATHER off in OPTIONS it never comes.

The story has five, one per weather, each a wild Digimon a little stronger than its screen's own
(`story/mods/what-the-island-forgot/arcs/weather/`):

| Weather | Screen | Digimon |
|---|---|---|
| rain | Tropical Jungle (11) | Crabmon |
| storm | Path Thru Mt. Panorama (20) | Thundermon |
| sandstorm | Fortress Entrance (40) | Ankylomon |
| blizzard | Freezeland (89) | Sorcermon |
| mist | Overdell Cemetery (35) | Kyukimon |

Overdell Cemetery has no free NPC slot, so Kyukimon takes the third Soulmon's (`take_over(soulmon6, ..., when=weather.mist)`):
in the mist Kyukimon stands there, in any other weather nobody does. The other two Soulmon come and go as in the original
game and can be recruited in every weather. Kyukimon stays away while the departed partner's spirit or the resident
challenger Bakemon waits there: that meeting is one against one, and the screen's heap has no room for both models (the
heap check knows the two presence tests exclude each other). Thundermon likewise stays away from Path Thru Mt. Panorama
on the days the resident challenger Vademon waits there: the screen's heap has no room for Vademon, its two wild
Digimon and Thundermon together.

Each visitor stands where the player sees it on arriving or on walking through its screen, never under the care bars or
past the edge of the picture (Crabmon's first spot was at the very bottom of the beach, where it could only be seen by
walking on top of it).

In the open battle, a Digimon of the screen that did not start it can be pulled in as a second enemy. Bakemon, who waits
there in the mist, has no faint clip, so the battle could never end. The pull-in now skips every NPC whose model has no
faint clip (slot 0x2b): it runs off like a visitor does (patch `Wild-pull-in-a-Digimon-with-no-faint-clip-runs-off-i`).
The check (`entityHasAnimation`) lives in the main executable: the battle start runs before BTL_REL is read, and in
v0.0.13 the check was in BTL_REL, so without the QUICK BATTLES read ahead (a menu opened on the screen, or the option
off) the call ran whatever code lay at that address and fights with two or more wild Digimon ended at once or froze
(patch `Battle-start-the-faint-clip-check-lives-in-the-main-`).

**Reward.** After a win over Crabmon (Power Fruit), Thundermon (Speed Leaf), Ankylomon (Muscle Yam) or Sorcermon
(Power Ice), a 15 % roll gives that item, with
the narrator's "Received" line. It is one item a day for all the visitors together: the roll is only made while the
day is unmarked, and the day is marked only when an item is actually given, so a win that does not drop leaves the
day open for a later win. A full bag gives nothing and keeps the day too. Once an item was given, further wins give
bits as any fight does but no item until the next game day. Kyukimon gives none. The script is the visitor's `on_talk`
(`if fight() == "won":`, the open battle every wild Digimon fights, then `random.chance(15)`), not the species'
drop. The day is kept in `daily_gifts`,
the saved number Mushroomon and Pumpkinmon use: `(day + 1) * 8 + marks` (1 Mushroomon, 2 Pumpkinmon, 4 a weather
visitor), because the eight saved counters of the original engine are all taken. Saves from before this change misread
the number for at most one day. The visitors keep the stats the story first gave them.

**Touch.** Each visitor is met on its own: touching it starts its talk and its fight, but a wild battle started by touching another
Digimon of the screen does not pull it in. It gets the flee bubble and runs off, like a Digimon left out of a full
battle, and is back the next time the player enters the screen in that weather (`flees=True`, autotalk 2, in the story
language).

## In battle

In a field battle fought on a screen with weather, a technique (a finisher too) of the element the weather favours
does 20 % more damage and one of the element it hinders 20 % less, for the partner and for the enemy alike
(`BTL_weatherDamage`):

| Weather | Favours | Hinders |
|---|---|---|
| rain | Water | Fire |
| storm | Air | Mech |
| blizzard | Ice | Nature |
| mist | Darkness and Light | nothing |
| sandstorm | Earth | Air |

Tournament and versus fights are indoors and have none; an online fight ignores it. Nothing on screen says so yet.
`python3 tools/dev/playtest/weather_battle_host.py build/decomp-int` compiles the function and checks every weather
against every element.

## How it is drawn

No texture and no file: rain and sand are semi-transparent lines, snow is small tiles, mist is three shaded sheets
drifting across, and each weather lays one tinted sheet over the picture (subtracted for rain and storm, added for the
rest). A particle's position is a function of its number and the time, moved against the camera, so nothing is kept
per particle and the 60 fps passes draw it between ticks. Everything goes into ordering table entry 21, right in front
of the map's own mist and behind the HUD; a translucent dialogue box lets it show through, as it does the map.

Cost: 2 248 bytes of the main executable (so of the heap), 6 bytes of state.

## Sound

Rain, storm, blizzard and sandstorm play a quiet looped hiss from the always-loaded effects bank (the noise sample of
SL program 1), pitched per weather and faded in and out with the weather level; mist is silent. A storm adds a soft
thunder (the SL thunder effect) a moment after each lightning flash. The loop takes a free effect voice and is
re-taken if a battle or menu stops the effects. No new samples, so no SPU memory is spent. Volumes are the
`MOD_WEATHER_VOL` table in `overworld.c`, kept low on purpose.
