# Derived game files

Derive regenerates game-derived files from the player's four discs, committed
source and reviewed deltas. Native builds, standalone packages and browser
workers run the same step implementations. Use the normal everything build
from [the patcher guide](../../docs/patcher.md) to prepare the executable
facts and complete output tree.

```sh
python3 -m tools.derive steps
python3 -m tools.derive units --recipe everything --out build/everything \
    --facts build/everything/derived/exe-facts.json --json
python3 -m tools.derive verify --out build/everything
```

## Steps and units

Each module in `steps/` declares its name, description and dependencies. Its
build function or prepare/unit/finish API writes the declared outputs. Independent
units can run concurrently. Shared writes require explicit ordering; a finish
runs after its units and records the step result. The story passes preserve
their recorded order wherever they overwrite the same files. A unit that starts
from the preimages of its group's shared files and never reads what another unit
of the group wrote declares `independent_start`: such units start side by side (here
and in the web engine) and only the last unit of the group waits for all the earlier
ones, so the shared files end as the last writer of the recorded order left them
(`runner.group_waits`; `--strict` and `--record` still run everything in order).

`runner.py` runs tool code in the caller's process, restores its settings and
unloads repository modules before another step can inherit their state. A failed
worker stops the step and its remaining workers. Strict and recording modes run
serially; browser workers execute the same individual units.

## Steps side by side

With `--jobs` above 1, `derive build` starts each step as soon as the steps in
its `AFTER` and `WAITS` are done, in a process of its own (`schedule.py`). Every
process of the build shares one budget of `--jobs` tokens: a step's process holds
one and each further unit worker takes another, so the build never has more than
`--jobs` processes working. The steps with the longest chain of steps waiting on
them come first: they start first, and a free token goes to such a step when it
waits for one (`runner.take_token`). One step at a time stays the
reference and is used with `--jobs 1`, `--strict`, `--record`, the build caches
and `DERIVE_STEPS=serial`.

The bytes, the manifest (its keys in build order) and each step's log are those
of the one-step-at-a-time build, provided `AFTER` names every step whose files a
step reads or writes. `WAITS` names a step whose files only a check reads (storyheap
measures the story's screens with species' `DIGI.DAT`; the story leaves that
check to it, so it does not wait for species): it orders the build without being a byte input,
which `tools/patcher/variantreuse.py` reads from `AFTER`. Only the
`derive STEP:` lines come in the order the steps end. A new read of another
step's file needs its `AFTER` entry; an audit hook that logs each step's opens,
listings and writes finds the missing ones.

## Steps kept between runs

`--hashes` puts each step's files' SHA-1, as the step left them, in the manifest
(`steps.NAME.sha1`); `--keep DIR` also copies them into DIR, and `--reuse TABLE`
(the release's `{step: {file: SHA-1}}`) puts back, instead of running, each step
whose every file DIR has (`stepstore.py`; the patcher's use: docs/patcher.md,
"Steps kept between runs"). A kept step's manifest entry has `"kept": true` and
its log says so. A step that writes a file an earlier step made is run again
whenever a step in its `AFTER` chain runs, so `AFTER` must name those too.

Steps also write files they do not list in `outputs()` that a later step reads
(the story passes per language, the imported models' reports, the map work
folders), so DIR alone cannot bring a step back: `--reuse` keeps a step only
when its last run in this same `OUT` made the table's files
(`derived/kept/STEP.json`, removed when the step starts and written when it has
kept its files). Those other files are then that run's, where it left them. A
step whose listed files carry the build's own absolute path (species, balance,
storycopies, plan) never matches a release table and always runs.

## Facts, recipes and manifests

`facts.py` reads the private pinned decomp tree's actual buffer sizes, symbols
and file-table locations. Semantic defaults such as original-game allocation
pools remain separate from these measured target facts.

`recipe.py` supplies the everything settings, ordered story sources and map
writes. Player builds clear unrelated developer overrides before applying that
recipe. Imported models use the `imports` provider and committed species pins;
field overlays run after imports and before species/archive generation.

`manifest.py` replaces each completed step entry with its description, outputs,
sizes, hashes and recorded inputs. The final plan maps generated and authored
files onto disc paths. Source paths and job identifiers may change during a
layout cleanup; the resulting game files and raw disc bytes must remain equal.

## Progress

With `DERIVE_PROGRESS=1` (the patcher sets it) the build prints `progress: ` lines
on its standard output, at most four a second: the step, the unit, the item and
what is being done to it (`cards › cards 3/16 › card 37/240 Agumon › encoding the TIM`).
Unit workers send theirs through their pipe. The patcher shows the latest one, so a
slow computer can be told from a stuck one. `progress.py` has `section`, `items`
and `say`; without the variable they do nothing, and no derived byte depends on them.

## Recording and verification

The patcher starts from tracked source in a clean tree, records the files each
step reads, then rebuilds using only the bundle and declared disc inputs. The
browser recorder additionally captures each unit's reads, directory listings,
writes and removals to build the worker dependency plan. Test regional inputs
against their own reference outputs, including the Japanese localized assets.

The player path uses the Python standard library. The scalar numeric helpers
preserve the established import arithmetic across supported Python versions.
Importer source, delta and target checks remain mandatory. A cleanup must never
rebase a delta or change a pin to hide a differing output. Compare independently
extracted disc-file sums, the raw image and cue layout after each producer move.
