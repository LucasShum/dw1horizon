# maps

Map authoring inputs and recipes for maps in What the island forgot. Generated maps go under build/; the everything recipe controls their build order.

Contents:

- `author/`
- `bone-field-data.json`
- `bone-field.py`
- `cart-hall-data.json`
- `chka01-trapdoor.py`
- `cold-store-data.json`
- `container-house-data.json`
- `crypt-corridor-data.json`
- `crypt-corridor.py`
- `descent-1-data.json`
- `descent-1.py`
- `descent-2-data.json`
- `descent-2.py`
- `descent-3-data.json`
- `descent-3.py`
- `descent-4-data.json`
- `descent-4.py`
- `descent-5-data.json`
- `descent-5.py`
- `descent-6-data.json`
- `descent-6.py`
- `descent-data.json`
- `descent.py`
- `dgha01-pass.py`
- `drowned-shore-data.json`
- `drowned-shore.py`
- `engine-room-data.json`
- `engine-room.py`
- `fact11b-grate.py`
- `flooded-gallery-data.json`
- `forge-workshop-data.json`
- `galleries.py`
- `gallery-east-2-data.json`
- `gallery-east-data.json`
- `gallery-north-1-data.json`
- `gallery-north-2-data.json`
- `gallery-west-1-data.json`
- `gallery-west-2-data.json`
- `gcan06-way.py`
- `gcan07-crack.py`
- `gias09-pass.py`
- `gomi02-pit.py`
- `great-chamber-data.json`
- `guard-house-data.json`
- `heart-of-the-mine-data.json`
- `high-gallery-data.json`
- `icsa08-north.py`
- `infinity-engine-data.json`
- `infinity-engine.py`
- `iron-hills-1-data.json`
- `iron-hills-1.py`
- `iron-hills-2-data.json`
- `iron-hills-2.py`
- `iron-hills-3-data.json`
- `iron-hills-3.py`
- `iron-hills-4-data.json`
- `iron-hills-4.py`
- `iron-hills-5-data.json`
- `iron-hills-5.py`
- `kennel-data.json`
- `kennel.py`
- `koda03-passage.py`
- `koda07-mouth.py`
- `lake-terrace-data.json`
- `lake-terrace.py`
- `lectern-room-data.json`
- `lectern-room.py`
- `leom01-passage.py`
- `mapbase.py`
- `market-shed-data.json`
- `mayo03-south.py`
- `mayo05-path.py`
- `mayo10-cleft.py`
- `mine-head-data.json`
- `mine-head.py`
- `nest-fallen.py`
- `old-gallery-data.json`
- `old-gallery.py`
- `omoc01-brick.py`
- `ossuary-data.json`
- `ossuary.py`
- `passage-data.json`
- `passage.py`
- `power-station-data.json`
- `reach.py`
- `rift-data.json`
- `rift-masks.npz`
- `rift.py`
- `root-clearing-data.json`
- `root-clearing.py`
- `rubbish-gallery-data.json`
- `rubbish-mouth-data.json`
- `scrap-office-data.json`
- `seam-1-data.json`
- `seam-1.py`
- `seam-2-data.json`
- `seam-2.py`
- `seam-3-data.json`
- `seam-3.py`
- `seam-4-data.json`
- `seam-4.py`
- `seam-5-data.json`
- `seam-5.py`
- `second-chamber-data.json`
- `second-chamber.py`
- `shaft.py`
- `stone-bridge.py`
- `sunken-gallery-data.json`
- `the-bridge-data.json`
- `the-brink-data.json`
- `the-brink.py`
- `the-courtyard-data.json`
- `the-drain-data.json`
- `the-stair-data.json`
- `the-stone-yard-data.json`
- `the-workshop-data.json`
- `toilets.py`
- `trop03-way.py`
- `tunn04-stairs.py`
- `twnb-gate.py`
- `wall-of-hearts-data.json`
- `wall-of-hearts.py`
- `watchtower-data.json`
- `watchtower.py`
- `workshop-gallery-data.json`

The Drowned Shore (309, SHOR01) is a ferry-only stop. Whamon's File City dock
menu is its entrance; talking to Whamon on the shore returns to the Secret Beach
Cave. It has no walking exit. The giant ferry (Whamon146, radius 400) waits still
in the water at (1200, -1650), turned along the water's edge (1024) so its model clears the beach.
Its 500-unit tamer exclusion leaves the beach around the wreck and unopened chest
connected, with a reachable talk boundary for the return ride.
An isolated floor tile under its centre permits NPC setup; the ferry's body keeps
that water tile inaccessible to the tamer.
`author/drowned-shore-layout.py OUT` regenerates its collision data and a zones
image with both the chest and Whamon included in the body-box reach simulation.
The story tests check the arrival, all sides of the wreck, notebook, chest opening
and ferry talk boundary. The camera keeps characters near the original maps' scale.
