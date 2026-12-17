# What works with what

Horizon has three layers. Each is pinned to the one below it, so a checkout of this repository is always consistent:
take the tools, the patches and the story from the same commit. Mixing commits is not supported.

| Layer | Where | Pinned by |
|---|---|---|
| Decompilation | `decomp/` | the submodule's commit |
| Engine | `mods/patches/` | the order of `mods/patches/series`: it is linear, and a change to an old patch is a new patch on top |
| Tools and content | `tools/`, `story/`, `content/` | the same commit as the engine |

## Releases

| Release | Decompilation | Patches | Save extension | Compiler target |
|---|---|---|---|---|
| v0.0.1 | `83f99c5` | 0001-0270 | version 4, tagged | `original` |
| v0.0.2 | `83f99c5` | 0001-0291 | version 4, tagged | `original` |
| v0.0.3 | `83f99c5` | 0001-0308 | version 4, tagged | `original` |
| v0.0.4 | `83f99c5` | 0001-0325 | version 4, tagged | `original` |
| v0.0.5 | `83f99c5` | 0001-0336 | version 4, tagged | `original` |
| v0.0.6 | `83f99c5` | 352 patches, through `Keep-rebirth-species-fallback-resident.patch` | version 4, tagged | `original` |
| v0.0.7 | `83f99c5` | 410 patches, through `compact-card-trade-list.patch` | version 4, tagged | `original` |
| v0.0.8 | `83f99c5` | 438 patches, through `Mix-the-hardware-timers-into-the-evolution-roll.patch` | version 5, inline tagged, technique layout 1 | `original` |
| v0.0.9 | `83f99c5` | 481 patches, through `Shrink-the-menu-overlay-back-within-its-sectors.patch` | version 5, inline tagged, technique layout 1 | `original` |
| v0.0.10 | `83f99c5` | 563 patches, through `Partner-rewind-the-save-machine-gives-the-partner-its-earlier-form-back.patch` | version 5, inline tagged, technique layout 3 | `original` |
| v0.0.11 | `83f99c5` | 596 patches, through `A-technique-effect-without-a-3D-model-no-longer-writ.patch` | version 5, inline tagged, technique layout 3 | `original` |
| v0.0.12 | `83f99c5` | 632 patches, through `Online-battles-each-player-fights-with-their-own-par.patch` | version 5, inline tagged, technique layout 3 | `original` |
| v0.0.13 | `83f99c5` | 707 patches, through `New-game-the-partner-page-s-state-lies-after-SHOP_RE.patch` | version 5, inline tagged, technique layout 3 | `original` |
| v0.0.14 | `83f99c5` | 717 patches, through `Wild-evolution-the-target-loads-ahead-in-pieces-in-the-fi.patch` | version 5, inline tagged, technique layout 3 | `original` |

The patch ranges are the numbers the files had until 2026-11-04 (`mods/patches/index.md`, column **was**). Later
rows name the last patch of `mods/patches/series` and the number of patches. Add a row for each release. A save from
an earlier release loads in a later one; the release packaging checks this against a corpus of cards
([save-format.md](../reference/save-format.md)).

This preserves progress actually present in the card file. The published v0.0.6
writer could report success after omitting extended history/recruits when an
existing one-block save could not grow on a full card. Current inline saves fix
that write path; they cannot reconstruct omitted progress. Complete v0.0.6 cards
pass cold-load/resave checks on v0.0.7 and main; see the
[upgrade investigation](../investigations/save-upgrade-006-007.md) for evidence
and the still-unconfirmed missing-Hawkmon report.

Saves from v0.0.7 load in v0.0.8; new files use one block. The required technique-layout record makes saves written by v0.0.8 unsafe for older versions, including older VS loaders. Back up the card and check equipped techniques after migration. See [technique layout A](../reference/save-format.md#technique-layout-a).

## Compiler targets

| Target | Allocation | Executable | State |
|---|---|---|---|
| `original` | the original engine's free flags and saved counters | the production series | what every release uses |
| `extended-save` | 16,384 flags, 1,024 saved and 256 scene variables | `story-state`, a separate C extension | compiles; **not** a runtime target |

The second row checks and generates code only. Its C extension is parked because its first patch does not apply to the
current series; rebase and measure it before running it ([story-state-engine.md](story-state-engine.md)).

`tools/dws/gen.py` refuses an operation that the selected executable does not implement, so a script written for the
wrong target fails at compile time, not in the game.

## What a mod can rely on

- Flag and counter numbers in a mod's `save.lock` are append-only: an existing save keeps its meaning.
- `mod.toml` names a mod's `requires`, `load_after`, `conflicts` and save ranges; `python3 tools/dws.py check` reports a
  clash between mods.
- Patches have no numbers: two branches that each append one keep both on a merge (`mods/patches/README.md`
  "Merging branches"), and the pull-request check applies the merged series. Two mods can still take the same flag
  number on separate branches with no merge conflict (below). Run the whole build after combining them.
- Engine symbols, RAM addresses and overlay layouts are **not** a stable interface. They belong to one series.

## Flag numbers across branches (proposal, not in place)

`save.lock` gives a story's new saved name the next free number of its mod's range when a developer build runs, so two
branches built from the same base give their two new names the same number. The file is a JSON object sorted by name,
so the two lines usually land apart and git merges them without a conflict; only a full build after the merge
(`tools/dws.py check-spawns`) reports it, and a release built before that would make two flags share one bit in
players' saves. A cheap guard, like the patch series' check: a step in the pull-request workflow that reads every
`story/mods/*/save.lock` and fails when one number is held by two names in the same section, or a number lies outside
the mod's range in `mod.toml`. It needs no disc and runs on the merged result, so the collision shows before the
merge; the fix stays what it is today (rebuild one branch so its name takes the next number). Numbers in the lock
stay append-only, and the lock format does not change.

## Reading the final engine

`tools/engine_tree.sh build` writes the decompilation with every patch applied, one commit each, to
`build/engine-tree`. Use `git log` and `git blame` there to see which patch made a line. That tree is generated: send
changes to `mods/patches/`. It holds no disc data. `tools/mods.sh prepare int` is the tree to build from, because it
also adds what is generated from your own disc.

## Collectible card capacity

The engine supports 512 card IDs. The original v1 script-state layout and the
meaning of every existing save tag remain unchanged. Optional tags `0x000D`
(extra counts) and `0x000E` (wide daily stock) default from zero and the original
shop bytes respectively when absent. With the tamer's look record (`0x000F`) the inline bound leaves 21 bytes.
Older readers may skip these tags and cannot preserve them when resaving.

Keep the engine, `CARDTAB.BIN`, `CARD2.ALL` and committed card JSON from the same
build. The table occupies an existing battle-overlay sector while the album or
card shop is open; the Player menu reloads MENU when leaving the album for another
tab. Neither the table nor card art consumes a new resident heap allocation.
See [card data and build inputs](cards.md) for the phase-B archive contract.
