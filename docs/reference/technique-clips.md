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

- **326 WarGrowlmon and 407 Armageddemon**: native-binding species. Their `battle_originals.share` map forces shared clips, and giving them their own would exceed the storage budget.
- 262, 263, 284, 332: shared clips, still to be authored. 262 and 284 lose their clips to the species `slot_aliases`: the raw import is already partly aliased, but their `models.json` row lacks `"aliases_applied": true`, so the aliases applied again fold every technique slot into one clip.

Held stand pose (static): 209, 239, 297, 306, 308, 400.

Care-slot hover:

- **275 Scorpiomon**: its `field_hover` (see `field-hover.md`) covers the field idle and walks only, so the care slots still drop and rise.

213, 302, 303, 310 and 479 were listed while the audit read the raw import: their final models pass. 213 and 479 pass with three distinct clips, the lowest count that passes. 215's care heights come from `field_hover`. The `unknown animation opcode` error of 479 and 480 came from `tools/models/edit.py get`, which rebuilt them from their own stale deltas: 479 and 480 are twins (another species' body, recoloured), and `edit.py` now follows the twin and refuses `put` for them.
