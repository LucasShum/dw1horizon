# The patcher and the release

A release reaches players as a patch against their own disc, applied by one Python script,
`tools/patcher/dwpatch.py` (Windows, macOS, Linux; Python 3.10+ standard library), or by the same code running in the
browser (`web/`). The players' guide is [release/README-players.md](release/README-players.md).

## What a release contains

```
release/
  dwpatch.py          the patcher
  discformats.py      PBP/CHD decoders and disc-container detection
  isowriter.py        the disc writer (an ISO 9660 / CD-XA writer in Python)
  manifest.json       the accepted base discs (redump checksums), the files to read from them, every hole's SHA-1
                      (per base where it differs), the output's SHA-1 per base
  everything.dwp      the patch: how every file of the patched disc is assembled
  bases/              one mapping per supported release (mods/base-discs/dw1-*.json)
  bundle/             our tools and our data: what tools/derive reads to rebuild the derived files
  audit.txt           per file: where each byte comes from
  derive-steps.json   each derive step's files and their SHA-1, per pin (steps kept between runs)
  README.md           docs/release/README-players.md
```

One package serves every supported base disc: Digimon World (USA), the five European releases (Europe, France,
Germany, Spain, Italy) and Japan Rev 1.

## File reconstruction

Format 3 stores a file layout and operations that copy whole files or byte ranges
from the player's discs, reuse earlier output, apply binary differences, or fill a
hole with a locally rebuilt file. Derived models, DIGI.DAT, scripts, maps, sound
banks and translated textures are holes; every reconstructed file is hash-checked.

Compiled executables, overlays and language banks use per-file, per-base binary
differences against manifest-selected source files. The current packaging pass
eliminates their raw literal operations and delta extras. Such differences still
represent transformed input, so the publication gate checks reconstructed data and
source availability as well as raw literals. Remaining regional mapping data is
inventoried separately. See [the publication boundary](#what-the-release-still-carries-that-is-not-ours)
and the audit sections below.

## Base discs

Each supported release has a mapping (`mods/base-discs/dw1-<release>.json`, made by `tools/basedisc.py`) that says,
for every file of the USA disc, what that release gives: the same file, a renamed one, the release's own (the movies),
a small patch, or a file made by a localize tool (Japan: the images with Japanese text, redrawn in our words). Files
only the USA disc has (the executable, the overlays, the scripts) are never read: the build makes everything it needs
without them.

Every base gets our own pictures on TITLE256 and TITLE2 (`content/title/*.png`, drawn into the release's own files, so
the files keep their header, palette place and size) and two new files with the wide picture's side strips,
`ETCNA/TITLEW1.TIM` and `ETCNA/TITLEW2.TIM`. TITLE256 keeps the palette entries its own Press Start Button line
uses (rows 240 and below; the Japanese palette has the same colours in another order), and the European
base's narrower line is centred in the columns our executable shows, without the E of the language list that follows it
([title_stamp.py](../tools/title_stamp.py)); the translated lines take their letters from it (`misc/build.py` in
tools/localize/textures). Japan Rev 1 uses its localized images and retains two hidden sprite sorting
coordinates. Enemy lists are regenerated from content data. The Japanese output
therefore intentionally differs by four MAYO00 data bytes from the older
normalized reference; see [the map normalization explanation](mods/japanese-map-remainder.md).
These regional inputs receive their own derived-file and complete-image hashes.
The USA output remains unchanged.

World 2003 Europe and World 3 Japan supply the same 57 recipe model files,
including meshes, animation tracks and textures. Japan needs checksum verification;
its verifier and inventory are bundled even when recording with Europe.

World 3 USA is a source variant. 15 of its 57 recipe model files are its own; they are read as they are
(`tools/dw3release.py`: their SHA-1 in `content/imports/releases/dw3-us.json`, and for Renamon, whose bones come in
another order, that order, so every recipe's bone map stays valid). Seven species still come out as other models
(other meshes on a few bones, or other animation keys): Antylamon, Chrysalimon, Ebidramon, Growlmon, Kyubimon,
MaloMyotismon and Renamon. They are made from the USA models, and our edits are carried onto them by
`tools/models/carry.py` (untouched parts from the USA import, our edited parts kept where both releases agree, the
two mesh repairs on Kyubimon and MaloMyotismon found again by their geometry). Their deltas and pins live in
`content/modeldelta/variants/dw3-us.json`, `content/modeldelta/deltas/dw3-us/` and the `imports@dw3-us` section of
the species pins (made by `tools/models/variants.py make dw3-us`, checked by `check`). Each carried delta adds the
same bytes as the European one (our edits) and none of the European models' data. The field overlays run on them
with their reviewed parameters (`reviewed_as`). Nothing of either disc is stored.

So with World 3 USA the derived files that hold those species (DIGI.DAT among them) and the patched disc have their
own checksums. The manifest names the variant in `source_variants` (`{"dw3-us": {"game": "dw2003", "boot":
"SLUS_014.36"}}`), and every checksum keyed by base also exists under the pin key `"<base>+dw3-us"`. `outputs` has one
for every base. A hole's `sha1_by_base` has one only where the file differs, and a lookup falls back to the base's,
then to the default (`dwpatch.pinned_for`). The patchers pick the key from the World 3 disc's boot file
(`dwpatch.source_variant`): the command line, the desktop app (the same `apply`) and the browser
(`web/enginebuild/glue.py pin`). The browser engine's plan is recorded with the reference discs, so
`build_engine.py` adds what a World 3 USA build reads besides: its model files' own paths (`SOURCE_PATH_ALIASES`) and
the variant's records and deltas for the imports, overlays and species jobs (`VARIANT_INPUTS`). A package without `source_variants` (made before 0.0.5) never matches it, and
`tools/discs.py` stops such a disc there. A newer package made without `--source-variant` stops it before building
(`dwpatch.unrecorded_variant`), and a developer build from the variant never rewrites the reference species pins.

`make-release --source-variant dw2003=IMAGE` records them. tools/derive runs once with that disc in place of the
European one on the USA disc. A base whose derived files are its own (the six regional ones) then gets its reference
files with the files that run changed put in, when `tools/patcher/variantreuse.py` proves that is what its own run
would make: the files the variant changed are the same on every base, and the derive steps fed by the source discs
(`SOURCE_STEPS` and what reads them) never read a file of the base's own (the bundle build's `--record` inputs).
Otherwise tools/derive runs on each of those bases too, all at once (`--variant-jobs`, the CPUs shared); the log
says which way and why. Then one disc is written per base. The publication gate requires an output for
every base with every variant, and refuses a source release list that rebuilds one release's files from another's.

## Checks

- Input: the image is identified by its SYSTEM.CNF and checked against its redump size and SHA-1; a missing file, a
  `.cue` naming the wrong file, an unsupported CHD, ECM or archive, a 2048-byte `.iso`, another game or region, a modified dump:
  each has its own message. Single-disc, unencrypted PBP and supported CD-ROM v5 CHD images are decoded to raw sectors before these checks.
  The desktop app, CLI and browser accept cdzl/cdlz, zlib/lzma and uncompressed CHD hunks, including self references.
  They concatenate raw data/audio tracks, swap audio samples to BIN order, discard subcode and
  four-frame track padding, and preserve stored pregaps (virtual gaps add no BIN sectors).
  Parent CHDs, v1–v4 headers, cooked tracks, GD-ROM/multisession layouts and hunks using cdfl
  (FLAC) are explicitly refused. Convert those with `chdman extractcd` first.
  CHD uses the PBP session cache (source size and mtime), temporary-space check, cancellation
  and cleanup on desktop. The browser reads CHDs in slices in a conversion worker, decodes one hunk at a time
  (local JavaScript LZMA1; native raw deflate), and streams output to OPFS or compacted Blobs.
  Map and hunk CRC16 checks protect extraction; stored EDC bytes are preserved.
  `node web/test/chd.mjs` and `node web/test/chd-browser.mjs` exercise generated fixtures without disc data.
- The patch file's SHA-1 against the manifest; every rebuilt file against its SHA-1 for that base (a mismatch names
  the files and writes nothing); the output's SHA-1 against the release's (written as `.part`, renamed only when it
  matches), then a `.cue`.

## Commands

```
# Low-level packaging; tools/release.py supplies these inputs and runs the gates.
python3 tools/patcher/dwpatch.py make-release --original '/path/World (USA).bin' \
    --variant everything=build/everything.bin --base 'jp1=/path/World (Japan) (Rev 1).bin' \
    --source-disc 'dcb=/path/Card Battle.bin' --source-disc 'dw2=/path/World 2.bin' \
    --source-disc 'dw2003=/path/World 2003.bin' -o build/release
# In the unpacked release folder:
python3 dwpatch.py apply '/path/World (USA).cue' \
    --source-disc 'dcb=/path/Card Battle.bin' --source-disc 'dw2=/path/World 2.bin' \
    --source-disc 'dw2003=/path/World 2003.bin' [-o OUT]
python3 dwpatch.py check DISC.bin                                  # only the input check
python3 dwpatch.py info
python3 dwpatch.py clear-cache                                     # delete the steps kept between runs
```

make-release records which of our files the derive build opens (that becomes `bundle/`), verifies the bundle alone
rebuilds every hole byte for byte, writes the patch and the audit, and applies the package to each `--base` disc
(their output SHA-1s go in the manifest). `apply` copies `bundle/` to a temporary folder, writes the base disc's files
the build reads into it, runs `python3 -m tools.derive build --recipe everything`, checks every hole and streams the
patched disc. The browser runs the same jobs in Pyodide workers (`web/README.md`).

### Steps kept between runs

`apply` keeps each derive step's files, as the step left them, in a folder of the player's own, and on the next run
puts back, instead of making, every step whose files are all there with the SHA-1 the release has for them. A run after
a stopped or failed one makes only the steps that had not finished; an update makes only the steps whose files changed
(and the steps that edit a file of theirs in place after them). The bytes are the release's either way.

- make-release runs derive with `--hashes` (the isolated verification for the bases that read the USA bytes, each
  regional base's own run, and the same per source variant) and writes `derive-steps.json`: per pin, `{step: {file:
  SHA-1}}`. A pin without one, or a package from before it, keeps nothing.
- apply passes `--keep FOLDER --reuse TABLE` to derive build (`tools/derive/stepstore.py`). A step's files are hashed
  and copied in the step's own process as it ends, before a later step can edit one in place; a file goes into the
  store under a temporary name and is renamed only when its SHA-1 is right, and is checked again when it is put back,
  so a stopped copy or a damaged file is never used. A step that writes a file an earlier step made (plan on the
  models, retouch and story on the maps) is made again whenever a step it comes after is.
- The build runs in the folder's `tree/`, not in apply's temporary folder, and its `build/` stays there between runs:
  a step writes files it does not name that a later step reads, so derive keeps a step only when its last run in this
  tree made the release's files (`derived/kept/STEP.json`). The bundle and the disc's files are written again each
  run and removed after a good one; a disc with another pin starts the tree empty.
- Every hole is still checked. When one comes out different, or derive stops, with kept steps, apply builds every
  step again without them before it reports an error.
- The folder: `%LOCALAPPDATA%\Horizon Patcher\derive-steps` on Windows, `~/Library/Caches/Horizon Patcher/derive-steps`
  on macOS, `$XDG_CACHE_HOME/horizon-patcher/derive-steps` (`~/.cache`) on Linux, `$HORIZON_PATCHER_HOME/cache/
  derive-steps` when that is set. It holds one release's build (about 0.6 GB of step files and a 2.3 GB tree):
  after a good run every step file the release does not name is removed. With less than 4 GB free on its disk it is
  emptied and nothing is kept. `apply --no-cache` keeps nothing, `--cache DIR` uses another folder, `clear-cache`
  empties it (the tree too). One apply uses it at a time: the folder's `lock` file is held while it builds (the system
  lets it go when the program ends, however it ends); a second apply (the window's while a command runs) keeps nothing,
  and `clear-cache` refuses until the first ends. It holds files made from the player's own discs: it never leaves
  their computer and nothing in it is uploaded.

## The desktop app

`tools/patcher/gui.py` is the same apply with a window: Horizon Patcher, built for Windows, macOS and Linux by
`.github/workflows/desktop.yml` and attached to each release as `Horizon-Patcher-Windows.zip`,
`Horizon-Patcher-macOS.zip` (one universal2 app for Apple silicon and Intel) and `Horizon-Patcher-Linux-x86_64.tar.gz`
(a folder with the program, a `.desktop` launcher and the icon; built on Ubuntu 22.04 for its older glibc, with Tk and
Horizon Play inside, so it needs no python3-tk; the Linux job builds Horizon Play itself, as `player.yml` does, rather
than wait for that workflow). Unpack it and run `Horizon Patcher`, or the `.desktop` file. The workflow then attaches
`horizon-desktop.json` (the three files' sizes, SHA-256 and signing) and redeploys the site, which offers them from
then on (Windows and macOS are required, Linux is optional: releases up to v0.0.10 have no tarball)
(web/README.md, "The desktop app downloads"). Players need no Python. The players'
side is in [release/README-players.md](release/README-players.md#the-desktop-app).
All three apps carry Horizon Play ([player.md](player.md)), for the installers below.

What the patcher makes is chosen in its **Make** box: five buttons side by side, each with its system's logo
(`tools/patcher/app/platform-logos/`, Bootstrap Icons, MIT), its system's name and the file type under it:
**PlayStation** (.bin / .cue, the disc image for emulators and the console), then the installers with that disc
inside: **Android** (.apk), **iPhone** (.ipa, unsigned: docs/player.md), **Windows** (.exe), **Mac** (.dmg on a Mac, .zip elsewhere) and **Linux** (.run). Each
button asks for the folder to save in (starting at the last one chosen). Nothing is downloaded before the first press: it fetches
the release, builds the disc into the cache folder (`disc/` beside the packages, about 900 MB, with `built.json`
naming the discs and package it came from) and keeps it there. Every press after it, in this run or a later one,
uses that disc while the discs and the package are the same: PlayStation copies it into the folder, an installer
button puts it inside the installer it writes there. The patcher does not carry their templates: each is a release asset
(`Horizon-Play.apk`, `Horizon-Play-iOS.ipa`, `Horizon-Setup.exe`, `Horizon-Play-macOS.zip`, `Horizon-Play-Linux-x86_64.tar.gz`), downloaded
from the same release as the game package when a button is first used (`desktop.template`), checked against the digest
GitHub publishes for the asset, and cached by tag in the settings folder (`templates/<tag>/`), so later builds and
offline runs reuse it. The progress bar shows the download, then the build. With no network and nothing cached, or with
the asset missing from that release, the stage label says so and the button stays. The templates are not in
`horizon-checksums.json`. On Linux the **Linux installer (.run)** button reuses the Horizon Play the patcher carries and downloads nothing. A Mac patcher builds the Mac app from its own bundled Horizon Play and writes a `.dmg`; on
Windows and Linux the button writes `<disc>-Mac.zip` from the downloaded template, which Apple has not signed, so on
the Mac the first open is right-click then Open. Each output is the player's own disc plus the template, for their
computers only. Details in [player.md](player.md#a-setup-wizard). The browser builder makes the same four after its build
(web/README.md, "Installers with the disc inside").

- **Same code path.** The app downloads the release package, checks it, and loads the package's own `dwpatch.py`
  (with its `isowriter.py` and `fontcopy.py`) from the package folder: the apply is the command line's, from the same
  release. dwpatch's interface for it (`GUI_API = 1`): `apply_disc(disc, {game: image}, output, release)` runs
  `apply` without printing and raises `PatchError` with the player's message (its `log` attribute names the log);
  `status()` is the progress bar's state (`Screen.state()`: fraction, phase, elapsed, the estimate of the time left);
  setting `CANCEL` (a `threading.Event`) raises `Stopped` at the next progress tick or derive output line, and in the
  0.1 s poll of a silent derive step, so derive's processes are killed and nothing is written. The command line never
  sets it. A package whose dwpatch has no `GUI_API` (packages made before it) is refused with a message.
- **Discs.** Four slots, as on the web page, from `web/data/discs.json`: a file goes to its game's slot by its
  SYSTEM.CNF boot file, whatever slot it was given to ("Add discs..." takes several). Digimon World must be its redump
  dump (SHA-1); a source game that is not the redump dump (another rip, a 2048-byte `.iso`) is taken and its files
  are checked by the build, as on the command line. Unusable files get the page's own explanations (`why.*`,
  `works.*`). `.cue` files are resolved to their `.bin` for all four (the importers read images).
  Single-disc, unencrypted `.pbp` images are converted to temporary `.bin` files in the app cache,
  with progress and cancellation. They are reused while the PBP size and modification time match, and removed
  on failure or app exit. Conversion checks for at least 700 MB free (or the decoded size, if larger);
  the build’s existing temporary/output space checks apply to the remaining free space. Multi-disc and encrypted
  PBPs are refused. Supported CHD v5 images use the same cache. Archives and ECM are not read here (the browser reads both); the app says so.
  No drag and drop (Tk has none without an extension).
- **Settings** (`settings.json`): Windows `%APPDATA%\Horizon Patcher`, macOS `~/Library/Application Support/Horizon
  Patcher`, Linux `~/.config/horizon-patcher`. The discs are remembered by path, size, modification time and
  SHA-1; on the next start a disc that moved or changed empties its slot with the reason. Packages are kept in
  `%LOCALAPPDATA%\Horizon Patcher\packages` (macOS: the same folder as the settings; Linux `~/.cache/horizon-patcher`),
  the newest two. `HORIZON_PATCHER_HOME` moves both (tests). `app.log` there has the app's own errors.
- **The package.** The window has no release box and nothing goes to the network until a make button is pressed.
  Then the app asks GitHub for the latest release of the repository it was built from (`build-info.json`,
  written by the build from `GITHUB_REPOSITORY`), downloads `horizon-checksums.json` and `horizon-package.tar.gz`,
  checks the archive's SHA-256 against the asset digest GitHub reports, then unpacks it file by file: only regular
  files and folders, no path out of the folder, every file's SHA-256 equal to `horizon-checksums.json` `package`,
  nothing missing or extra, else nothing is kept. A newer release is downloaded first; offline, the package already
  there is used. For an already cached tag, a make button fetches only the small checksums file
  first. The cache records the verified `package` map in `.verified-package.json`; older caches are hashed once
  (excluding generated Python bytecode). An unchanged map avoids downloading the archive. A changed map stages
  and verifies the complete replacement before swapping folders, with rollback if replacement fails and recovery
  on the next install if the app stops between renames. Offline or failed refresh keeps the old package usable
  and logs the reason in `app.log`. TLS uses the system's certificates; a frozen macOS Python has no
  OpenSSL certificate folder, so the app uses the certifi bundle frozen into it (a build-time dependency only), else
  `/etc/ssl/cert.pem`.
- **The window.** Every longer text wraps at the width it gets, the window never gets narrower than its buttons
  and names need, and on a screen too short for it the content scrolls (the scroll bar shows only then). tkinter/ttk
  with the platform's theme (Windows: per-monitor DPI awareness for sharp text), the icon
  drawn from `web/favicon.svg` by `tools/patcher/app/make_icons.py` (PNG, ICO and ICNS, standard library only). The
  eleven languages: the page's strings (`web/i18n/<lang>.json`) where they fit, the app's own in
  `tools/patcher/app/i18n.json`; the system's language first, then the menu's choice is remembered. The build shows
  derive's step in the page's words, the percentage, the time so far and left, Stop, and at the end "Open the folder"
  and "Open the log". The free space of the temporary folder (the build tree, about 700 MB; 2 GB asked) and of the
  output folder (1 GB) is checked before the build starts.

### From a terminal: everything at once

`tools/patcher/make_cli.py` does what the make buttons do, with no window: the discs in, the patched disc and every
installer out. The frozen app runs the same code when `--make` comes first.

```sh
python3 tools/patcher/make_cli.py DW1.cue DCB.cue DW2.cue DW2003.cue --out OUT        # disc, .apk, .ipa, .exe, Mac, .run
"/Applications/Horizon Patcher.app/Contents/MacOS/Horizon Patcher" --make DISC... --out OUT   # the same, frozen
python3 tools/patcher/make_cli.py DISC... --out OUT --only disc,apk                    # some of them
python3 tools/patcher/make_cli.py DISC... --out OUT --package horizon-package.tar.gz --templates TEMPLATES/
```

The discs go in any order and are recognised as the window's drop recognises them; all four are needed. The package
is the latest release's unless `--package` names a file, and the templates are that release's unless `--templates`
names a folder that holds them under their release names (`Horizon-Play.apk`, `Horizon-Play-iOS.ipa`, `Horizon-Setup.exe`,
`Horizon-Play-macOS.zip` or a Horizon Play `.app`, `Horizon-Play-Linux-x86_64.tar.gz`): CI's artifacts, for a build
that is not released. The disc is built once and kept in the cache folder, as the window keeps it
(`HORIZON_PATCHER_HOME` moves that folder). Progress goes to stderr, one line per thing made to stdout; the exit code is
0 when everything asked for was made. (The Windows app is a windowed program: run from a terminal it prints nothing,
but its exit code and files are the same.)

### The frozen app is its own Python

dwpatch starts `sys.executable` as Python: `-m tools.derive ...` (macOS, Linux), `-c GATE tools.derive ...` with
one byte on stdin (Windows: the job object gate), and `TOOL.py ...` (the Japanese disc's localize tool); derive
then starts its workers with multiprocessing's spawn on Windows and macOS. In the frozen app `sys.executable` is the
app, so `gui.py` calls `multiprocessing.freeze_support()` first (a spawned worker runs there and exits) and then
`desktop.python_shim()`, which runs those three forms as CPython would (`sys.argv`, `sys.path[0]`, `__main__`,
the exit code) before any window is made. The whole standard library is frozen in (the package's bundle imports what
it needs at run time), the app runs in UTF-8 mode (`-X utf8`, as dwpatch asks of derive with `PYTHONUTF8`), and it
is a folder rather than one file: every derive process and worker is the app again, and a one-file app would unpack
itself to a temporary folder each time. For `-c` the shim puts the current folder's path first in `sys.path`, not
`''` as CPython does: PyInstaller sets `multiprocessing.process.ORIGINAL_DIR` to None, which multiprocessing puts in a
spawned worker's `sys.path` in place of `''`, and derive's workers under the Windows gate hung (found by the CI
self-test). `HORIZON_TRACE=FILE` makes every start of the app (the window, derive, each worker) write a line there.

### Building and testing it

```sh
python3 tools/patcher/gui.py                         # from a checkout: Python 3.10+ with tkinter (also Linux)
python3 tools/patcher/gui.py --self-test --download  # the CI checks, from source
python3 -m pip install pyinstaller                   # in a virtual environment: not a repository dependency
python3 tools/patcher/app/build.py                   # -> build/desktop/dist/ (macOS: --universal2)
"build/desktop/dist/Horizon Patcher/Horizon Patcher" --self-test --download --gui
(cd tools && python3 -m unittest test_desktop_patcher)
PYTHONPATH=tools python3 -m unittest tools.test_chd
```

`--self-test` (tools/patcher/selftest.py) needs no disc and no window unless `--gui`: UTF-8 mode; the app as Python
in its three forms, `-m` and `-c` running a module that spawns workers, from a folder with spaces; `dwpatch.derive_run` (the Windows gate
and job object, or the POSIX process group) on a stand-in derive that spawns workers; the TLS store; with
`--download` (or `--package DIR`) every standard-library module the package's Python files import, `info`, `check`
and `apply_disc` refusing a file that is not a disc with the player's message, and the package's real tools/derive
starting in this Python and stopping at its first missing disc file (not at a missing module); with `--gui` the
window in all ten languages, filled with long texts and file names, at its natural and its narrowest size, with no text or button cut (`gui.clipped`). CI runs it on the frozen Windows app (as a windowed program, with no console), on the
frozen macOS app natively and, when the runner has Rosetta, its Intel half, and from source on Linux.

The app can ship derive's optional C module (tools/native: `tools/native/build.py`, then `app/build.py --native
FILE`; CI builds it with clang on Windows, universal2 on macOS, gcc on Linux, and first checks it against the Python
functions with `tools/native/test_equivalence.py --random N`). It goes in as a binary (macOS signs it with the app);
apply copies it into the build tree's tools/ (`dwpatch.copy_native`), where tools/derive/crmath.py loads it only if
the tree's mirrored sources (`crmath.MIRRORED`, always in the bundle) hash to the ones it was built from: an older or
hotfixed package runs in Python. If a file then comes out different from the release, apply builds again in Python
(`DW_NATIVE=0`, which also turns the module off anywhere). The self-test loads it, and with `--expect-native` (CI, a
tag's own package) asserts that the package's sources take it. PRs that touch those sources run this workflow.

Package extraction rejects case-colliding file and directory names on every platform.
The package self-test also loads its real story declarations through several path
spellings, including drive and directory case changes and 8.3 directory aliases
on Windows. The compiler
must load each file once: otherwise absolute imports from lowered Python can
repeat the base prelude's declarations. This compiler fix belongs in the release
package's `bundle/tools/dws/gen.py`; rebuilding only the desktop executable does
not change the package assets; a corrected package must also be published. The app then detects its changed checksums.

`desktop.yml` runs on pull requests that touch the patcher (artifacts only), on a pushed `v*` tag, and by hand with
an optional existing tag. With a tag, the `attach` job uploads both zips to that tag's release (drafted before the
tag is pushed, see [releasing](release/releasing.md)); without one nothing is published. It needs no disc and no
secret; the macOS job signs and notarizes only when the owner's signing secrets exist and the run is not a pull
request, and otherwise builds an unsigned app with a warning in the log. Signing:
[releasing](release/releasing.md#code-signing).

## What the release still carries that is not ours

Models, textures, localized signs and tournament banners are rebuilt from the
player's discs. Program files use per-base binary differences; raw program
literals and delta extras are eliminated by the current packaging path. Differences
are transformed data, so that observation alone does not establish authorship.

The mandatory gate inventories payload literals, mapping bytes, delta extras and
out-of-source differences, and independently audits reconstructed data. Retained
regional mappings and unavailable source tables can still block publication. Read
the exact package's `literal-gate.json` and reconstructed-data report; a diagnostic
build that exits with a refusal is not publishable. The later audit sections
explain the evidence and limits. Inventories from private snapshots cannot substitute for an
audit of this tree's actual package.

## Release save compatibility

`make-release` runs `tools/dev/saves/releases.py check` before packaging. The stripped
save corpus in `tools/dev/saves/corpus/` preserves published saves without the game's
header artwork. `--save-check-emu` also loads each save in the target disc using the
2 MB emulator checker. See [save format](reference/save-format.md#every-releases-save).

## Relocated code copies

Format 3 packages copy moved code from each player's base disc and apply address
fixups recorded by `tools/patcher/reloc.py`. The `fix` table XORs only changed
address fields after a code copy. An `o` operation reuses a range of an earlier
output file, including identical overlay runs. These operations reduce literal
bytes in the package while preserving the output disc.

## Release versions

A release is an **annotated git tag `vMAJOR.MINOR.PATCH`** on the commit it is built from; the owner sets it when he
wants a release. One rule gives every build its version and date, `tools/version.py` (`python3 tools/version.py`
prints both):

| HEAD | version | date (UTC, YYYY-MM-DD) |
|---|---|---|
| the commit of the latest tag `vX.Y.Z` reachable from it | `X.Y.Z` | the tag's |
| N commits after that tag | `X.Y.Z-dev.N+HHHHHHHH` (the first 8 hex digits of HEAD) | HEAD's commit date |
| no Git executable or checkout metadata | `0.0.0-dev+unknown` | unknown |
| no tag yet | `0.0.0-dev.N+HHHHHHHH` (N = the commits of HEAD) | HEAD's commit date |

Only HEAD and the tags count, not uncommitted changes: one commit builds one disc. Lightweight tags and other names
(`v1.0.0-rc`) are ignored. Where the version shows:

- **the game**: "v0.1.0" in the bottom left corner of the title screen (Press Start) and of the title menu, small and
  grey (patch 0257; `tools/build-full.sh` gives `tools/version.py game` to the executable's make as `MOD_VERSION`, a
  fixed 32-byte array, so a new version changes those bytes of `SLUS_010.32` only). Field START pause also shows the
  same string at (16, 8), above the clock, with the same grey and shadow (patch 0288). Empty `MOD_VERSION` draws
  nothing in either place; all ten languages share the string. The executable is authored: the
  package carries it and apply checks its SHA-1 like every other file, on every base;
- **the package**: make-release writes `version` and `date` into `manifest.json` (`--version` still overrides the
  version, never the date); apply's first line and `info` print `TITLE VERSION (DATE)`;
- **the web page**: `web/build-engine.sh` copies them into `engine/current.json` (`release_version`, `release_date`;
  `version` stays the engine's own hash, the page's cache key), and the page's footer shows "v0.1.0 · 27 Oct 2026",
  the date in the page's language (`Intl.DateTimeFormat`).

Use the [release pipeline](#release-pipeline) to build, verify and package. Public deployment follows [Pages releases](release/releasing.md).
Tag creation remains explicit; the pipeline accepts an existing annotated tag.
The low-level `make-release` and engine commands above describe individual stages,
not an alternative to the pipeline's checks.

## Release pipeline

From a clean developer checkout, use `python3 tools/release.py v0.1.0`. The owner must already have created the
annotated tag on HEAD. The command never creates or moves tags. Omit the tag for a development commit; if HEAD
is exactly a release, supply its tag explicitly. Run this from the checkout that should supply the deployed page.

```sh
python3 tools/release.py --dry-run                     # print the whole job, no writes/builds/deploy
python3 tools/release.py --preflight-only              # real clean/version, save-file and fast unit checks only
python3 tools/release.py v0.1.0 --save-check-emu        # full release and USA browser check; no deployment
# Optional deployment to your own server (separate from GitHub Pages):
python3 tools/release.py v0.1.0 --deploy
# Explicit GitHub publication opt-in, after all checks succeed:
python3 tools/release.py v0.1.0 --publish --notes-file /absolute/path/release-notes.txt
```

For a cut from an already verified final proof, `--prepare-reuse` seals the exact git tree,
package, seven retained output images, audit metadata and engine. After tagging the same
tree, `--reuse-from HANDOFF` restamps the fixed title buffer, recomputes all executable
deltas and output pins, and reruns publication, seven streamed writer comparisons, an
isolated Python 3.10 USA writer and the independent browser checksum. It performs no
native build or graph recording. All mismatches fail closed. See the commands and
retention requirements in the [v0.0.1 owner checklist](release/v0.0.1-owner-checklist.md#fast-cut-from-a-verified-final-proof).

Prerequisites are the normal native developer setup ([building.md](building.md)): this checkout's USA `extracted/`, built
`.tools/mkpsxiso`, the Python dependencies listed in the build guide, the `dw-build` Docker image, and a decomp repository with
generated `asm/`, `build/us/psx/generated/` and `external/psyq_headers/`. `DECOMP_REPO` defaults to this checkout's
`decomp/`; it is read as a seed. The command creates its **own detached decomp worktree**, at the parent repo's pinned
gitlink commit, applies every patch of `mods/patches/series` in that order, and copies the generated inputs. It never prepares,
resets or builds the shared decomp checkout. Browser prerequisites are those of `web/test/suite.sh` (Chromium and
puppeteer-core); deployment needs the existing nginx destination permissions. `web/build-engine.sh` continues to
use its shared Pyodide download cache; the pipeline sets `ENGINE_WORK` to `OUT/engine-work` for private scratch
trees. Use a deployment destination you control.

Input paths come from environment variables (all accept absolute paths or `~`):

| Variable | Default |
|---|---|
| `ISOS` | `build/isos/digimon-world` |
| `DW1_US_IMAGE`, `DW1_EU_IMAGE`, `DW1_FR_IMAGE`, `DW1_DE_IMAGE`, `DW1_ES_IMAGE`, `DW1_IT_IMAGE`, `DW1_JP1_IMAGE` | the corresponding standard `.bin` filename under `ISOS` (see `web/test/suite.sh`) |
| `SOURCE_ISOS` | `build/isos` |
| `DCB_IMAGE` | `$SOURCE_ISOS/digital-card-battle/Digimon Digital Card Battle (USA).bin` |
| `DW2_IMAGE` | `$SOURCE_ISOS/digimon-world-2/Digimon World 2 (USA).bin` |
| `DW3_IMAGE` | `$SOURCE_ISOS/digimon-world-2003/Digimon World 2003 (E) [SLES-03936].bin` |
| `DW3_US_IMAGE` | `$SOURCE_ISOS/digimon-world-2003/Digimon World 3 (USA).bin` (the source variant: `make-release --source-variant`) |

The sequence is: clean tree/tag and file save gate; fast unit regressions; input SHA-1 inventory; private C patch
replay; source-disc extraction; the recipe's everything build with original **2 MB** settings; `heapcheck.py` and
the story compiler's heap check using the final executable map; offline `tools/selftest.sh`; `make-release` with
all seven bases and three source discs, and the seven again with World 3 USA (its file save gate always runs); standalone shipped-patcher applies for USA, Japan Rev 1 and Europe with World 3 USA, checked against the manifest; engine build into a new candidate folder;
the browser suite's USA runner served locally with that candidate, requiring both success and an independent OPFS
SHA-1 matching the package manifest; package-only tarball; unchanged checkout/version check. `--deploy` additionally runs `web/deploy.sh`; it is off by default.
Offline selftests run with the original tool defaults, with disc recipe settings cleared from their environment.
Every command must succeed before the next step starts. Existing selftest or heap failures block deployment;
the command does not waive them. No emulator is launched unless an emulator option is given.

`--save-check-emu` also Continues/resaves every published save through make-release's emulator gate.
`--record-save /absolute/path/seed.mcd` additionally runs `tools/dev/saves/releases.py add`, including its emulator
checks, into a private copy at `OUT/save-corpus/`. Review and commit only the new `.json`/`.mcd` pair afterwards,
as described above; this preserves the tagged checkout during the build. `--skip-browser` explicitly skips the
USA browser gate. `--jobs N` sets derive concurrency (default 4); the native executable builder keeps its existing
make limit. The sequence runs only one heavy stage at a time.

`--out DIR` must name a new folder (default `build/releases/<UTC timestamp>/`). It retains the package, candidate
engine, tarball, optional save corpus, browser log and `summary.json`. The summary prints every step's elapsed
seconds, total time, input and output SHA-1s, and a SHA-1 for every packaged/engine file, including on a late
failure. Native outputs are under `build/release-<folder-name>*`; decomp and per-language trees remain available
for inspection. Delete those explicitly when no longer needed, unregistering the private decomp worktree with
`git -C "$DECOMP_REPO" worktree remove <OUT>/decomp` first. A failed run is never resumed in place: use a new output
folder after fixing the cause.

Engine records are cached locally at `build/release-records/<SHA256>/`. The fingerprint covers every bundled
derive input, base/source IDs and engine recorder/scheduler source. Identical graph inputs reuse USA/JP1 records;
any potentially graph-changing input gets a fresh folder. This is deliberately conservative: dynamic file reads
can change without changing job names. Literal patch/executable or release metadata changes alone do not invalidate
the records. No unvalidated older `RECORDS` directory is accepted from the environment.

Deployment and publication are off by default. Preparation alone writes only local artifacts. `--publish` requires an owner tag and an existing notes file, pushes only that tag
to `origin` (`--remote` can select another configured Git remote), then calls `gh release create --verify-tag` with
the packed **package**, never a source or output image. GitHub CLI must target the same repository as that remote.
It never changes repository visibility or site access policy. Deployment leaves the site's hosting
configuration unchanged.

## 13. Literal provenance and a final copy pass

`audit.txt`'s historical word **authored** is an encoder eligibility flag. It includes the rebuilt original program;
it is **not** evidence that every byte is our own work. `lit_usa` is only the subset of literals previously found in
USA code files but unavailable through the regional relocation maps. Audit the **entire literal blob**, including
translated overlays, buffers and language banks.

The developer tools below inventory every literal operation by destination file, byte offset, length, operation
index, blob offset and SHA-1. Their evidence files contain offsets/hashes rather than game bytes:

```sh
python3 tools/patcher/literal_audit.py scan --release build/release-pkg \
  --isos /path/to/player-discs --output build/literal-evidence
python3 tools/patcher/literal_provenance.py --release build/release-pkg \
  --evidence build/literal-evidence --build build/everything \
  --image build/everything.bin --decomp decomp
python3 tools/patcher/literal_audit.py refine --release build/release-pkg \
  --evidence build/literal-evidence --output build/release-refined
```

`scan` needs a C++17 compiler on a POSIX developer host. It indexes every 16-byte window of every literal, scans every
byte alignment in the official `.bin`/raw `.iso` files under `--isos`, and verifies exact matches before extending
them within file/literal boundaries. It searches logical files across sector boundaries, license data, and complete
raw images (including directories, headers and unallocated areas), and a complete sector user-data view
for archives omitted from the ISO directory tree (notably DW3). Fan patch/translation folders are excluded;
unreadable image candidates are listed in `scan-errors.json`. Every supported DW1 base must match its manifest
SHA-1. Uniform windows use the longest source run, avoiding thousands of tiny zero-copy records. Both overlapping
seeds and final fragments shorter than 16 bytes are retained when a verified 16-byte seed proves them.

`literal_provenance.py` splits the original literal operations further at match and linker input-section boundaries:

- **a:** new patch symbols absent from the pinned decomp source, authored replacement text, and generated layout,
  version, startup and padding records;
- **b:** original-derived functions and C program tables, plus reconstructed PsyQ library code/data. This is a
  conservative provenance category: an original function that our patches modify stays here. Its measured byte
  count is the complete literal extent mapped to that original-derived symbol, **not** a measurement of unchanged
  original instructions or an assertion of exclusive authorship;
- **c:** exact bytes found on a searched disc. Equality proves availability, not historical authorship or copyright;
- **d:** unresolved/mixed provenance, including short inherited buffer fragments and the Latin font
  compression tables (patch 0245 combines original game glyphs and authored glyphs);
- **e:** known third-party Japanese font material and generated encoding tables, from Fusion Pixel under the
  source-declared SIL OFL 1.1. This extra class avoids calling a licensed third-party font our own or unknown.

Matches take priority over the other categories. Section attribution is checked against the retained build's actual
binary bytes; differing post-link data stays unresolved except for the explicit generated layout/version fields.
`scan` also writes `mapping-literals.json` / `mapping-literal-totals.json` for hex data and fills in the regional
DW1 mappings and the DW3 USA normalization mapping. Those bytes are outside the DWP blob and must not be missed.
The refinement pass inventories them; it does not rewrite frozen import recipes.

Retain the build's language executables, linker maps, `derived/plan.json`, text banks and `lang/` outputs. Review
`provenance.json` and its input hashes (add `--refined-release build/release-refined` after refining for before/after totals); these source/symbol rules are evidence aids, not publication clearance.

`refine` rechecks the source hashes and every proposed range. It replaces only the intersection available on **every**
supported base, using the existing `r` operation with each base's own file/offset. The reserved source name `@raw`
addresses byte ranges in the input image, so license/directory/sector bytes can also supply copies; the shipped
reader seeks and reads just those ranges. `@userdata` similarly addresses the 2048-byte data portions of
sectors, crossing their raw headers when necessary. It compacts the remaining literals
and updates the patch checksum/size. The tool ships its current standalone reader, which the browser engine also uses. Neither needs a new opcode,
external package or native library. The compressed patch may grow because copy metadata replaces compressible literal bytes.
The original audit is explicitly retained as `audit-before-refinement.txt`; `runs.csv` and
`literal-refinement.json` describe the refined payload.

For an older release with an obsolete dependency bundle, `refine --bundle-from PACKAGE` can adopt a verified
standard-library-only bundle and its writer/players guide (the refinement tool supplies the current reader). It requires identical extraction lists, builder options, source-disc requirements and
all derived-file sizes/SHA-1s, including base-specific hashes. An old donor may still contain newer Python syntax;
compile its `bundle/tools` with Python 3.10 and apply the syntax-only DW2 diagnostic fix from `tools/dw2mmd.py`
when needed, recording the override hash separately. The donor manifest hash is recorded. Independently
apply and verify the resulting package; identical manifest claims alone do not validate a new bundle.

An exact match confined to another regional disc cannot become a copy from a disc the player does not own. Such
ranges remain class c and must be reported explicitly. Do not disguise their contents as XOR fix-ups. Before
publication, compare every assembled file (including the rewritten executable table and license) against the
unrefined package on every supported base, check disc hashes with the actual writer, and exercise standalone
Python 3.10 without NumPy/Pillow and the browser writer. Remaining b/c/d ranges and the separate mapping-data inventory need a decision or
further work. This pass does not change any game bytes.

## 14. Mandatory literal gate and changed-build proof

Format-3 `make-release` runs `tools/patcher/literal_gate.py` after every variant,
bundle and standalone runtime file is complete. It includes the existing Japanese
font source/OFL notices. The everything frontend accepts only format 3 and its
derive recipe. An incomplete/audit-only manifest cannot receive a pass.

The gate freshly searches DWP literals, every base's binary-delta extras, and
inline mapping data throughout `bases/` and `bundle/`. Diff bytes addressing no
source are literals too (bspatch adds them to zero). Adjacent literal operations
are joined. Sources include logical ISO files, license data, raw sectors and the
complete sector-data plane. Known canonical regional/import mapping fragments
are also checked below the scanner's **16-byte seed** size. Source coordinates,
lengths and hashes go into `literal-gate.json`, never game-byte dumps. That report
binds the current manifest, patches, JSON, runtime and selected derive-plan hashes.

`delta_audit.py` also reconstructs program data and discovers its objects from
the current linker maps. It measures equal/different bytes for every base's
actual delta controls. Inherited data with fewer than 25% equal bytes over at
least 16 diff bytes requires exact witnesses on that player's four inputs;
mixed Latin font tables and inherited buffer objects always require verified sources. Missing witnesses
block publication and are listed by file, symbol, base, size and hash in
`delta_audits`. Licensed Japanese font data remains class e. These conservative
checks do not establish the provenance of every transformed byte; in particular,
passing a similarity threshold is not evidence of authorship.

The encoder searches complete pointer-bearing data records for exact copies of
their non-pointer fields. When a coarse assembly object differs, it also tries
the sized records retained in the current ELF. All non-pointer fields must
match together in one source layout, with at least 16 matching bytes in total;
individual fields may be shorter than the scanner seed. Copies use the pinned
corresponding file on each player's disc. Pointer fields still require current
ELF relocation evidence, and the gate still audits the complete coarse object
and its gaps. No release-specific refinement is needed for these short fields.

`codecopy.audit_literals(payload, build_dir, base_paths, plan=selected_plan)` must
freshly return any remaining literal ranges eligible for a per-file delta as
`{file, offset, length}` dictionaries. The builder passes its actual selected
variant manifest/plan. A three-argument query is accepted only when its freshly
read recorded plan exactly equals that selected plan; overrides require explicit
plan support. Any match or eligible range blocks publication. Missing
audit support, dead blob bytes, invalid controls, unknown operation/mapping
schemas and stale evidence cannot pass. Inline mapping data outside a source-aware
audit backend is unresolved class d and blocks publication, including short runs. New mods and imports use their current
build outputs, with no frozen function/range lists or exemptions. The native
scan needs C++17 when searchable literals remain; applying stays plain Python
3.10/Pyodide without NumPy or Pillow.

On failure, inspect the report, replace disc literals with source copies or
player-side derivation, and regenerate missing delta coverage from the current
manifest. Extend the inventory before adding an operation schema. Do not waive a
failure, reuse another release's pass, hide assets in address fixups or alter the
target merely to pass. Report exact unavailable-source sizes. The report counts
`short_literal_bytes`: arbitrary sub-seed runs and transformed provenance are
not cleared by byte matching. Conventional difference blocks are not raw
literals; a passing scan is not proof of exclusive authorship of their source.

Run the regressions with:

```sh
PYTHONPATH=tools python3 -m unittest test_literal_gate test_changed_build_proof -v
```

The changed-build harness selects an original function from the current map and
pinned C source, inserts a 16-NOP block, and changes an authored `say` string.
Use private disposable source trees under this worktree's `build/`, not shared
references; do not add the test edit to the shipping patch series.

```sh
python3 tools/patcher/changed_build_proof.py prepare \
  --build ../literal-2/build/reference --decomp build/changed-decomp \
  --story build/changed-source/story/mods/what-the-island-forgot \
  --output build/changed-edits.json
# Build these edited sources normally; retain independent images for every base.
python3 tools/patcher/changed_build_proof.py prove \
  --release build/changed-package --build build/changed \
  --baseline-build ../literal-2/build/reference \
  --baseline-image ../literal-2/build/reference.bin \
  --bases build/base-inputs.json --references build/changed-reference-images.json \
  --edits build/changed-edits.json --output build/changed-proof \
  --source-disc dcb=/path/to/dcb.bin --source-disc dw2=/path/to/dw2.bin \
  --source-disc dw2003=/path/to/dw2003.bin
```

Both input JSON files map every advertised base key to an absolute image path.
`prove` requires changed/moved functions and story containers, reruns the gate,
loads the shipped reader, compares every emitted file/license SHA-1 against the
independent images, then checks every streamed whole-disc SHA-1/size. XA and
license checks use the actual sector encoder, including EDC/ECC normalization.
Derived holes are independently hash-checked cached inputs; this is reconstruction,
not a fresh derive. Run under real Python 3.10 for that compatibility proof.

For real WebAssembly, run
`node tools/patcher/changed_build_wasm.mjs /absolute/pyodide-runtime /absolute/config.json`.
The JSON gives absolute `release`, `bases`, `references`, `glue` (`web/enginebuild`),
and new `output` paths, plus `source_discs` as `game=/absolute/image` strings.
It runs the shipped reader on all bases in Pyodide, forbids NumPy/PIL imports,
verifies gate input binding/cached holes, and records disc hashes/sizes. This uses
NodeFS and the browser's in-process tool adapter; it is not a browser-page/OPFS or
full-derive test. A prepared harness or synthetic pass is not a completed changed
full-build proof.

For a negative publication regression, `prove --expect-blocked` requires a fresh
gate refusal and then runs identity checks while retaining that refusal. The
WASM config uses `expect_blocked: true` for the same diagnostic. Neither option
changes the package gate or makes a blocked package publishable.

## Regional data provenance

The package reconstructs inherited buffers, fonts, UI records and item parameters
from the selected player's regional disc. Linker addresses are generated from
current relocation evidence; authored text and semantic fields are regenerated
from their source recipes. The mandatory publication gate independently checks
source pins, destination bounds, generated fields and all seven regional outputs.
Unknown data remains a release blocker. No original buffer subtraction payload
is bundled.

The [regional reference pins](reference/font-table-pins.json) retain the reviewed
output hashes and original 2 MB gameplay results. These reference images use the
previous version stamp; a new release generates and verifies its own manifest.
The fixed font capacities retain 187,888 bytes of heap, with all 320 checked
archive setups fitting and a minimum margin of 5,856 bytes.

### v0.0.7 Windows Chinese-resource package hotfix

The original bundled derive plan records Chinese resource sources with the host's
`os.path.relpath`. On Windows this produces virtual keys such as
`@zh/lang\LZ028.SCN`; the package checks `@zh/lang/LZ028.SCN` and reports a
missing resource as a checksum mismatch. This affects every disc region on
Windows. The browser's POSIX filesystem and Linux/macOS use forward slashes.

The reader accepts these existing bundle keys, and new plans write portable
resource paths. To repair v0.0.7 without changing the game, replace only
`dwpatch.py` in its `horizon-package.tar.gz` with the corrected reader and update
that file's SHA-256 in the companion `horizon-checksums.json` package map. Verify
all archive entries against that map before replacing both release assets. Keep
the manifest, payload, bundle, engine and output checksums unchanged. A desktop
app rebuild alone cannot fix this: the app loads the package's reader.

Desktop apps built with cache refresh detect a corrected package map for an already cached tag when a make button is pressed. Older apps keep their tag cache. Players using those apps can import the corrected
archive through the app's package-file chooser, with its matching checksums file
beside it, to bypass that cache. Alternatively, close the app and remove only the
cached `packages/v0.0.7` directory before downloading again. Until the corrected
package is available, use the website patcher with the same discs; changing DW3
region does not fix Windows paths.
