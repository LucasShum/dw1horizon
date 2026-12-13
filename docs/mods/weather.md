# Weather

Outdoor screens can have light rain, a storm (rain, a darker picture and lightning), a blizzard, mist or a
sandstorm. It is drawn over the map, brings out a few wild Digimon that are seen in no other way, and tilts the
field battles fought under it.

OPTIONS has a **WEATHER** switch (ON by default); OFF, no screen has weather ([options](options.md)).

## When and where

- Every four game hours (0, 4, 8, 12, 16 and 20 h) each climate draws its weather again. The draw is a function of the
  year, the day, the block of hours and the climate, so nothing is stored or saved: leaving and coming back, or loading
  a save, finds the same weather, and every screen of a climate shares it.
- A screen has weather only if it has a day and night cycle. Interiors, caves and tunnels never do.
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
| wasteland | Trash Mountain | mist 2, rain 1 |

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
| storm | Mt. Panorama Plains (19) | Thundermon |
| sandstorm | Great Canyon Top Area (37) | Ankylomon |
| blizzard | Freezeland (89) | Sorcermon |
| mist | Mt. Panorama Spore Area (21) | Soulmon |

Their stats (HP, attack, defence, bits) are set per screen: about 2 200 to 2 600 HP on the early screens (Crabmon,
Thundermon, Soulmon) so a new player is not walled, and 3 200 to 3 400 on the canyon and Freezeland. They are a first
estimate: they need calibrating in live fights.

**Reward.** The first win of a game day over Crabmon (Power Fruit), Thundermon (Speed Leaf), Ankylomon (Muscle Yam) or
Sorcermon (Power Ice) gives that item, with the narrator's "Received" line; a full bag gives nothing and keeps the day.
It is one item a day for all the visitors together: winning a second visitor, or the same one again, gives bits as any
fight does but no item until the next game day. Soulmon gives none yet. The script is the visitor's `on_talk`
(`if fight(visitor) == "won":`), not the species' drop. The day is kept in `daily_gifts`, the saved number Mushroomon
and Pumpkinmon use: `(day + 1) * 8 + marks` (1 Mushroomon, 2 Pumpkinmon, 4 a weather visitor), because the eight saved
counters of the original engine are all taken. Saves from before this change misread the number for at most one day.

**Touch.** The visitors keep `autotalk=True`: the game starts a talk by touch only for those (`checkMapInteraction`,
`tamer.c`; a Digimon without it needs the button), so an NPC that is not `autotalk` would only be fought by pressing
the button facing it. Taking it off, so that the visitors stay out of unrelated field battles, needs a change in C.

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
