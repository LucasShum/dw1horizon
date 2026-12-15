# Technique clips audit

`tools/models/audit_technique_clips.py BUILD_DIR` checks the technique clips (animation slots `0x2E + i`) and the care-slot hover of the imported species of a build. It needs the build's `imported-models/` and `species/`.

## What it checks

For each imported species with at least six techniques it measures, per technique slot, how far the body moves (`excursion`, in body heights, root travel left out) and a fingerprint of the clip. It reports:

- **static**: a technique whose clip never moves the body more than `STATIC_EXCURSION`, so the attack plays as a held stand pose.
- **shared**: a species whose six or more techniques play at most `MAX_DISTINCT_SHARED` different clips.
- **hover**: a species that hovers in its field idle (lowest mesh point above `HOVER_MIN`) whose care slots (5, 7-13) drop to the ground or rise far above the hover, so the height jumps when the partner is fed or praised.

The exit status is 1 when a species that is not in `KNOWN_OPEN` fails.

## KNOWN_OPEN

`KNOWN_OPEN` (in the script) lists the species whose findings are known and still to be authored. A species in it is reported but does not fail the audit. When one is fixed, remove it from the set so a regression fails again.

## The open species

Shared clips:

- **326 WarGrowlmon and 407 Armageddemon**: native-binding species. Their `battle_originals.share` map forces shared clips, and giving them their own would exceed the storage budget.
- **479 and 480**: the audit fails to parse their clips with `unknown animation opcode`.
- 213, 217, 251, 310, 312, 315, 316: shared clips, still to be authored.

Held stand pose (static): 239, 297, 302, 303, 306, 308, 400.

Care-slot hover:

- **275 Scorpiomon**: its `field_hover` (see `field-hover.md`) still lacks the care slots, so they hover open.
- **215 Magnadramon**: a false positive. The audit reads the raw import and ignores `field_hover`, but the final provider gives 215 its care heights from `field_hover`.
