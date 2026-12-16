# residents

Each City resident who is the only one of its species on the island has one recruit site. A screen that already has a
mod file keeps the NPC in that file. The Digimon's City home is named in each file's header. Every recruit is
`still=True`: with a copied path it patrols, and it can walk off the walkable ground (Kotemon did on Ogre Fortress 45).

Eight screens of the first plan (126, 54, 60, 84, 130, 92, 229, 156) read no NPC list from their map, so these sites use
another screen of the same zone. The Great Canyon Bridge, Toy Town 144 and the Ancient Dino Region 79 have no heap for one
more model, so Hawkmon, Pumpkinmon and Triceramon moved too.

| File | Species | Screen | Scene |
|---|---|---|---|
| `armadillomon.py` | Armadillomon | Ancient Speedy Region 85 | Fight over its hole. |
| `candlemon.py` | Candlemon | Lava Cave 125 | Friendly fight. |
| `clockmon.py` | Clockmon | Sewer 163 | Riddle, outside hours 11 to 13, retriable. |
| `digmon.py` | Digmon | Drill Tunnel 24 | Fight; opens the Works gate. |
| `floramon.py` | Floramon | Native Forest 4 | Gives up a Sweet Nut. |
| `hawkmon.py` | Hawkmon | Great Canyon Entrance 36 | A yes to the lookout question; there once Birdramon has joined and Shellmon's news has told of it. |
| `kiwimon.py` | Kiwimon | Flooded Gallery 342 | Gives up a Moldy Meat; there only once Myotismon is freed. Sells Moldy Meat and Steak at the Restaurant. |
| `knightmon.py` | Knightmon | Mt. Infinity 222 | The hardest fight. For 10000 Bits and one hour at the Guard House, teaches the partner the technique brains training would teach it next. |
| `kotemon.py` | Kotemon | Ogre Fortress 45 | Fight, no escape; only once the fortress has fallen. |
| `mammothmon.py` | Mammothmon | Freezeland 94 | End-game fight. |
| `mushroomon.py` | Mushroomon | Mt. Panorama Spore Area 234 | Fight. |
| `phantomon.py` | Phantomon | Grey Lord's Mansion 56 | Fight, from 20:00. |
| `pumpkinmon.py` | Pumpkinmon | Toy Mansion 147 | Fight, from 20:00. |
| `record-keeper.py` | none | Angemon's Record Keeper talk once the intro is told (Jijimon's house 205 jumps to section 60 of library 204, then 216; the Sanctuary keeper too) | The game's clues first, then one oblique clue for each resident below that has none, three a talk. "All the Digimon have gathered" only with the whole visible roster. |
| `record-keeper-new.py` | none | The new residents' clues, section 60 of library 216 | See record-keeper.py: the chain goes on there while fewer than three clues have been told. |
| `record-keeper-talk.py` | Angemon (205) | His talk jumps to the clue chain once the game's intro has been told | See record-keeper.py. |
| `starmon.py` | Starmon | Dragon Eye Lake 8, the upper shore | Fight. |
| `tapirmon.py` | Tapirmon | Dragon Eye Lake 6 | Wakes on the second talk. |
| `triceramon.py` | Triceramon | Ancient Speedy Region 87 | Hard fight. |
| `wizardmon.py` | Wizardmon | Grey Lord's Mansion 59 | Joins at prosperity 20. |
| `../factory/remodelling.py` | Datamon | Factorial Town 162 | Fight. |
| `../seam/kennel.py` | Bearmon | Kennel 325 | Freed after the hunter falls. |
| `../vault/statue-room.py` | Solarmon | Ice Sanctuary 97 | Joins on either answer. |

After the ending every visible city resident comes back to its site as a challenger (`CH_*` in `state.py`): the
game's own, one a day; ours (`new_challenger`), one a day too once every one of them is recruited. For ours the challenge talk is at the end of the file that recruits it; for the game's own it is in
`../challenges/<name>.py`, one file per resident with a new NPC on the spot where it was recruited (or close to it):
[resident challenges](../../../../../docs/mods/resident-challenges.md).
