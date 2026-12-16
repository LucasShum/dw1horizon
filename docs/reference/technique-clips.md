# Technique clips audit

`tools/models/audit_technique_clips.py BUILD_DIR` checks the technique clips (animation slots `0x2E + i`) and the care-slot hover of the imported species of a build. It needs the build's `imported-models/` and `species/`.

It reads the model the disc gets: the file that the build's `species/<id>-*.json` names, on the skeleton that record gives, after the field overlays, native bindings, technique aliases, `field_hover`, care idles and sizes. It does not read the raw import in `imported-models/`. When a record names a file that is missing (a moved or half-deleted build), the audit stops instead of measuring something else.

## What it checks

For each imported species with at least six techniques it measures, per technique slot, how far the body moves (`excursion`, in body heights, root travel left out) and a fingerprint of the clip. It reports:

- **static**: a technique whose clip never moves the body more than `STATIC_EXCURSION`, so the attack plays as a held stand pose.
- **shared**: a species whose six or more techniques play at most `MAX_DISTINCT_SHARED` different clips.
- **hover**: a species that hovers in its field idle (lowest mesh point above `HOVER_MIN`, or a `field_hover` row for its field idle, slot 0) whose care slots (5, 7-13) drop to the ground or rise far above the hover, so the height jumps when the partner is fed or praised.

The exit status is 1 when a species that is not in `KNOWN_OPEN` fails.

## KNOWN_OPEN

`KNOWN_OPEN` (in the script) lists the species whose findings are known and still to be authored. A species in it is reported but does not fail the audit. When one is fixed, remove it from the set so a regression fails again.

## The open species

Shared clips:

- 263, 332: shared clips, still to be authored.

Held stand pose (static): 209, 239, 297, 306, 308, 400.

213, 302, 303, 310 and 479 were listed while the audit read the raw import: their final models pass. 213 and 479 pass with three distinct clips, the lowest count that passes. 215's care heights come from `field_hover`. The `unknown animation opcode` error of 479 and 480 came from `tools/models/edit.py get`, which rebuilt them from their own stale deltas: 479 and 480 are twins (another species' body, recoloured), and `edit.py` now follows the twin and refuses `put` for them.

262 Flymon and 284 Crabmon played one clip for every technique on their final models: their raw import already has the species `slot_aliases` in it, and without `"aliases_applied": true` in their `models.json` row the aliases were applied a second time, which folded every technique slot into one clip. 275 Scorpiomon's `field_hover` now covers the care slots (5, 7, 8, 10-17, 19) as Magnadramon's does.

407 Armageddemon (a plain import, not a native binding) played two clips across its 16 techniques. Three grouped motions were authored on its idle with `clip_repair` operations, each keeping the slot's length and sound events: it rears up with the head raised and the jaw open (Prominence Beam, All Range Beam, Pulse Laser, Crimson Flare), lashes its tail with a body twist (Poison Claw, Bug), and leaps with its legs spread and lands (DG Dimension, Full Potential, Reverse Prog, Mass Morph). Five clips in all; the final model is resident 99,574 of 100,352 bytes.

326 WarGrowlmon is a native binding on Growlmon's rig, and its source game plays two technique clips. `battle_originals.share` accepts only slots the source itself shares, so it keeps them at two. A third motion is authored at the binding stage (`authored_techniques`, PROFILES[326] in `tools/models/authored_techniques.py`). Megaton Punch (slot 56) eases the lunge clip's keys, then twists the body and raises one arm into a wind-up before the strike. The resident check there runs before the mesh cleanup: 99,710 of 100,352 bytes (97,254 on the final model). Counter and Dynamite Kick still share the lunge.
