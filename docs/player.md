# Horizon Play

Horizon Play lets players start the game without installing or setting up an emulator. It is a small program
(`tools/player/horizon_play.c`, SDL2 + OpenGL) that loads the [SwanStation](https://github.com/libretro/swanstation)
libretro core and boots the patched disc with the free OpenBIOS. Its settings are fixed:

| Setting | Value | Why |
|---|---|---|
| RAM | 8 MB | extra heap headroom; the game still runs in 2 MB ([real hardware](../README.md)) |
| CPU | 250 % | smoother play; the title screen's settings panel detects both and hides itself |
| Renderer | OpenGL (GLES 3 on Android), internal resolution = display height / 240 (2x-8x, Android 2x-3x; the menu's settings or `--scale N`) | sharp 3D at full screen |
| BIOS | OpenBIOS (`system/openbios.bin`), no fast-boot patch | no Sony BIOS is needed or shipped |
| CD | reads 20x, seeks instant (`CDROM_ReadSpeedup` 10, `CDROM_SeekSpeedup` 0), the core's fastest | the shortest loads; the core keeps music and movie sound at 1x |
| Memory card | slot 1, `duckstation_shared_card_1.mcd` in the user's data folder, written by the program each second it changed and when the app goes to the background | survives updates of the app |
| Second player | a second memory card put in the saves folder as `duckstation_shared_card_2.mcd` is slot 2, and from then the second controller connected is player 2's alone (the keyboard, the touch pad and every other controller stay player 1's). The two-player CARD BATTLE of the title screen asks for both. With no such file there is one card and every controller is player 1's, as before | read at the start |
| Screen | a resizable window in the picture's shape (4:3, or the wide picture's width x 240); moving the mouse shows the cursor and the menu button (where the touch pad has it, top middle) for 2 s, then both fade out (a left click shows the touch pad and presses what is under the cursor; a Mac trackpad's touches are not taps); F11 / Alt+Enter toggles full screen (`--fullscreen` starts in it); Android: full screen | |
| Pace | the screen's refresh (vsync); near the console's 59.82 Hz the sound is stretched by under half a percent to follow it, steering its queue to 60 ms. A frame the machine was too slow for (heavy loads) is caught up: the next one runs without being shown | no stutter in the music, no missed refreshes |

The program carries no game data. It plays the disc that the patcher builds from the player's own disc.

## Where players get it

- **Windows and macOS:** inside the desktop patcher (on Windows with the Visual C++ runtime's three DLLs beside
  `horizon-play.exe`, which the core needs and a clean Windows lacks) (`desktop.yml` builds it and passes `--player` to
  `tools/patcher/app/build.py`). The patcher uses it for the installers it makes (no Play button: the player
  installs the game with one of them, or plays the disc image in an emulator).
- **Linux:** `Horizon-Play-Linux-x86_64.tar.gz` (`player.yml`), built on Ubuntu 22.04. Run
  `./horizon-play DISC.cue` once. With no argument it opens the last disc it played.
- **iPhone and iPad (in progress; boots and runs on an iPhone with iOS 26):** `tools/player/ios`, built on a Mac by `ios.yml` into an
  unsigned template, `Horizon-Play-iOS.ipa`; `tools/patcher/ipa.py` puts the disc inside it
  (`Digimon World Horizon.bin/.cue` in the app, found as on macOS). iOS runs only apps signed for the device, so the
  player signs it with AltStore, SideStore, Sideloadly or Xcode (a free Apple ID: refresh every 7 days; the bundle id
  `com.dw1horizon.play` keeps the saves). The core is the same SwanStation with the cached interpreter
  (`swanstation-ios.patch`, and `CPUExecutionMode=CachedInterpreter` set by the host): iOS lets no program run code it
  wrote, so there is no recompiler; with the 250 % CPU setting the first measure on that phone, just after the start, was 60 fps (5.5 ms of core time a frame).
  Built with the 27 SDK, the program is marked as 26 (`build_ipa.py`): without it iOS kills an app with no UIScene life
  cycle at launch, and SDL 2 has none. The card lives in the app's
  Documents folder, shown by the Files app (`UIFileSharingEnabled`): EXPORT has it written there, IMPORT takes an
  `import.mcd` put there. The disc can also stay out of the IPA (small, quick to refresh): copy `Digimon World Horizon.cue` and
  `.bin` into that same folder with the Files app, Finder or AirDrop, and the app plays them. No in-place update: the notice only names the new release.
  After a build, the patcher's **iPhone (.ipa)** button (desktop and web) writes `<disc>.ipa`: the template is the
  release asset `Horizon-Play-iOS.ipa` (`desktop.yml`), so it works from the first release that has it.
- **Android:** after a build, the desktop patcher's **Android app (.apk)** button writes `<disc>.apk` next to the disc
  (`desktop.make`, `tools/patcher/apk.py`; the template is the release asset `Horizon-Play.apk`, downloaded on demand). It is Horizon Play for Android (`tools/player/android`, arm64,
  Android 7+; on the home screen "Digimon World Horizon", as the Mac app and the Windows shortcuts) with the built disc
  added as `assets/horizon.bin`, stored and page aligned. The player copies it to the
  phone and installs it: the game starts at once, with nothing to choose. The app reads the disc in place, through the
  core's VFS (`--embedded APK OFFSET SIZE`), so the phone keeps one copy. The patcher signs it (APK Signature Scheme
  v2, standard library only) with one shared key, `tools/patcher/android-key.json`, public on purpose: it protects
  nothing, it only makes every APK, from any computer, install over any other and keep the saves. An APK signed with
  another key (`apk.py --key`) has to replace the app; Android then offers to keep its data (`hasFragileUserData`). Saves, logs and options live in
  `Android/data/com.dw1horizon.play/files/saves`. Each time the card is written the app also copies it to
  `Documents/Digimon World Horizon/Digimon World Horizon.mcd` (MediaStore, no permission on Android 10+; Android 7-9
  ask once for storage) when it holds a save, which an uninstall leaves on the phone; a new install cannot write over
  the old copy, so its own is `Digimon World Horizon (1).mcd` and so on. Android 11+ gives a new install no access to files
  an old one made, so the copy is not read back on its own: a start with no card in the saves folder first offers
  IMPORT (the file picker, opened at that folder) or NEW GAME, then the touch or controller question. The template APK alone (`desktop.yml`'s `horizon-play-apk`
  artifact) asks once for a patched `.bin` and copies it into the app's folder.

OpenBIOS needs about 840 frames to reach the game's first picture (1800 without the fast CD). Horizon Play runs those
frames as fast as the machine can, with no sound and a black screen (the BIOS's own start, its cube, is not shown), and returns to normal speed at
the first lit picture after frame 400 (frame 3000 at the latest): about 3 seconds on a PC, 8-9 on a mid-range Android
handheld. `--no-fast-start` boots at normal speed.

## Building

```
python3 tools/player/build.py --out build/player/bundle            # Linux (needs gcc-mipsel-linux-gnu for OpenBIOS)
python tools/player/build.py --openbios openbios.bin --out ...      # Windows / macOS (an OpenBIOS built on Linux)
python3 tools/player/build.py --universal2 --openbios ... --out ... # macOS, Apple silicon + Intel
python3 tools/player/android/build_apk.py --out Horizon-Play.apk  # Android template (ANDROID_HOME, NDK, JDK 17; no Gradle)
python3 tools/patcher/apk.py Horizon-Play.apk DISC.bin OUT.apk   # the template with a disc inside
```

It checks out SwanStation and OpenBIOS (PCSX-Redux's `nugget`) at the commits pinned in `build.py`, and puts
`tools/player/swanstation-horizon-wide.patch` on the core (`checkout_swanstation`: the tree goes back to the pinned
commit first unless it already holds exactly that patch, so a second build keeps the core's objects; `build_apk.py`
uses the same). It builds the
core, OpenBIOS (with `OPENBIOS_SHELL=shell`: the default shell gave a black screen) and the program, with SDL2
fetched by CMake at a pinned hash and linked statically.

The patch adds the **wide picture** to the core, off unless `swanstation_GPU_HorizonWide` is `true` (read when the
disc is loaded; only the OpenGL and software renderers take it). With it on: video memory is 1024 x 1024 (drawing
area, offset, primitives, fills, copies, uploads and the display start take 10-bit Y; GP1(05h) bit 19 is Y's tenth
bit); bit 11 of a texture page (GP0(E1h) and the polygons' tpage) adds 512 to the page's Y (no texture disable; CLUTs
stay below 512); GP1(10h) index 0Fh answers `0x485A0000 | width` (`swanstation_GPU_HorizonWideWidth`, 426 by
default); GP1(20h) with a width W (1-720) shows W pixels a line from the display start whatever
GP1(08h) and the horizontal range say, the same lines and the same pixel shape as the 4:3 picture, and reports the shape W/240; W = 0, GP1(00h) or a reset give the normal picture
back. Its save states carry a `GPU-HorizonWide` marker, the width and the whole 2 MB of video memory, and load only
with it on; with it off the core and its states are as before.

The Press Start screen and the title menu show our own 320x240 pictures (`content/title/`); with the wide picture on, the
side strips of the same art (`ETCNA/TITLEW1.TIM`, `ETCNA/TITLEW2.TIM`, 112 px each side, made by
`tools/title_stamp.py`) are read right after the picture (`modTitleSidesLoad`, main.c) into VRAM (64,0), CLUT (0,255),
the old frame buffer area the wide core leaves free, and drawn beside it. Without the wide picture nothing reads them.

Test flags: `--windowed` (the default; kept for old launchers), `--frames N` (stop after N frames), `--press "frame:button:len,..."` (libretro joypad ids),
`--screenshot FILE.ppm`, `--no-disc` (boot the BIOS alone), `--set KEY=VALUE` (override a core option),
`--touch` (the touch pad from the start), `--ask-card` (the new install's IMPORT / NEW GAME
question), `--window WxH` (a window
of that size), `--no-fast-start`.
`HORIZON_PLAY_DEBUG=1` prints the core's log. The saves folder also gets `horizon-play.log` (the core's log, the
OpenGL version and the speed every 30 seconds) and reads `options.txt` (`KEY=VALUE` lines, core options to override).

## Controls

Keyboard: one of three layouts, chosen on the keyboard screen of the menu (below), or the player's own:

- **RetroArch** (the default): arrows, Z Cross, X Circle, A Square, S Triangle, Q/W L1/R1, E/R L2/R2, Enter START,
  Backspace or Right Shift SELECT.
- **DuckStation** (its default keys; its left stick's W/A/S/D move the D-pad here): arrows or W/A/S/D, K Cross,
  L Circle, J Square, I Triangle, Q/E L1/R1, 1/3 L2/R2, Enter START, Backspace SELECT.
- **ePSXe**: arrows, Z Cross, X Circle, S Square, D Triangle, W/E L1/R1, Q/R L2/R2, V START, C SELECT.

Any pad SDL knows is laid out like a PlayStation pad and read by position, whatever its labels say: the bottom face
button is Cross on every pad, a Nintendo-layout one too. The left stick also moves. One Android handheld's built-in
controller (USB 2022:3001), whose buttons SDL reports swapped, gets its own defaults until `controls.txt` has `pad`
lines. Any other joystick works too, read raw: buttons 0-3 Triangle, Circle, Cross, Square, 4-7 L2, R2, L1, R1, 8-9 SELECT, START, the first hat and the
first two axes as the D-pad. The first time such a joystick is connected, the button setup below opens by itself
to fit it to its own layout; once set, `joy device=` in `controls.txt` keeps its
SDL GUID and it is not asked about again. A phone's tilt sensor is not taken for a joystick.

**The menu:** SELECT and START pressed together, at any moment (neither reaches the game), the round button at the
top of the touch pad, or on a computer Escape or a right click (F11 or Alt+Enter switch full screen). The game waits under it. It shows big pictures, each with a word under it, in the language in use (see Languages below); a tap, the mouse
or the pad's arrows with Cross, Circle or START choose, Triangle (or Escape) goes back:

- ▶ back to the game.
- 🎮⌨️ the controls: two cards. There is no touch card: a tap anywhere (or a left click on a
  computer) shows the touch pad.
  - **CONTROLLER**: ✔ keep its buttons, or ✎ set them (below).
  - **KEYBOARD**: a drawn PlayStation controller with the key of each of its 14 buttons beside it, and under it the
    cards RETROARCH, DUCKSTATION, EPSXE and CUSTOM. Moving between the cards shows each layout's keys on the
    controller; the card of the layout in use has a check mark and is chosen first (CUSTOM when the keys match no
    layout). Choosing a layout uses it at once and saves it; the screen stays, its tick on the new one (the back arrow leaves). CUSTOM asks a key for each button in turn, the button lit
    on the controller and a ten-second bar under it; after that, or at any moment, a click or tap on one button (or
    the arrows and Cross) asks a key for that one alone. A key already on another button moves to the button being
    set. Escape and F11 cannot be taken. Escape or the back arrow stops the asking. When the asking ends (the last
    button set, or ten seconds with no key) no button stays lit; an arrow lights one again.
- 💾 the memory card: export or import. On Android both open the system's file picker. On a computer, export opens
  the saves folder (the card is `duckstation_shared_card_1.mcd`) and import waits for a card file dropped on the
  window. The card in use is copied first to `duckstation_shared_card_1.backup-DATE.mcd` in the saves folder, then the
  game starts again to read the new one. An import takes, whatever the file's name (`card_import.c`,
  `test_card_import.py`):
  - a whole 128 KB card, raw (`.mcd`, `.mcr`, `.srm`...), DexDrive (`.gme`), VGS (`.vgs`, `.mem`) or PSP (`.vmp`): it
    replaces the card;
  - one save, `.mcs`, `.psv` (PlayStation 3) or `.psx` (Action Replay): it is added to the card and the other saves
    stay (a save of the same name is replaced);
  - a `.zip` with any of those.

  Anything else is refused with a message that says why (a save state is not a memory card: save inside the game).
- ⚙ settings, in four sections (each a screen of cards, the back arrow returns to the sections): DISPLAY (resolution, aspect ratio, auto resolution, PGXP, texture filter), GAME AND SOUND (game speed, volume, auto pause), TOUCH (only with a touch screen: button size, opacity, edit layout, movement) and SYSTEM (language, auto update, screenshot, diagnostics). **Resolution**: the 3D's internal resolution, 1X (the console's own, 240 lines) to 4X (8X on a
  computer). It changes at once and goes to `settings.txt` in the saves folder (`scale N`); with no choice the program
  takes the screen's height / 240 (2X-3X on Android, 2X-8X on a computer: 4X is too much for some handheld GPUs while
  the game loads: one tested drops to 41 fps there, 59 at 3X). `--scale N` and `options.txt` still win
  at start. Where there is a touch screen, two more cards set the touch pad: **Button size** (SMALL 75 %, MEDIUM 100 %,
  LARGE 115 %, HUGE 130 %; sizes change, no control moves) and **Opacity** (FAINT 25 %, LIGHT 50 %, SOLID 75 %, FULL
  100 %). They go to `settings.txt` too (`touch_size P`, `touch_opacity P`). **Movement** chooses the touch pad's direction control: D-PAD (the cross), JOYSTICK (a round base and a knob that follows the finger, which keeps it wherever it slides; a push past a third of the radius is a direction, diagonals included), or BOTH (the default: upper joystick and lower D-pad shown together, each independently movable in EDIT LAYOUT), kept as `stick 0|1|2`. A third card, **Edit layout**, dims the
  game and lets controls be dragged anywhere, made smaller or bigger (50 % to 200 %, `-` / `+`). The four
  face buttons, L2 with L1 and R2 with R1 move and grow together; SPLIT frees each one of a group (JOIN groups
  it again). RESET
  puts the chosen window shape's controls back, DONE (or Escape) returns to the menu. Landscape and portrait keep
  separate layouts (turn the phone upright with auto-rotate on and the picture goes on top with the controls below it; the shoulder buttons and the menu button sit under the picture; a wide picture shows its 4:3 middle there; an iPhone keeps clear of the island and the home bar; with auto-rotate off an Android phone keeps the game sideways) (`touch_item SHAPE CONTROL SET X Y SCALE`, one line per changed control, `touch_split SHAPE GROUP` per split group; `--edit-layout`
  opens it at start, for tests). The touch pad also includes a 3X fast-forward button (hold for 3X, double-tap to lock, tap to unlock), a Hold-Turbo modifier (hold it and tap any face or shoulder button to toggle turbo; default 3 core frames per half-cycle, tuned with `turbo_frames=N` in `options.txt`), and a disk button that pops out quick-save (`SV`) and quick-load (`LD`) circles bound to the last quick-save slot used in the menu (`qs_slot` in `settings.txt`, default Slot 1). The menu button sits next to SELECT and can also be moved in EDIT LAYOUT.
  **Auto update** (where the update is offered, last card): YES (the default) or NO, kept as `auto_update 0|1` in
  `settings.txt`; see "Auto update" below.
  **Aspect ratio**: AUTO (the default: the screen's own shape, in landscape; with `--window WxH` the window's), 4:3
  (the original picture), 16:9, 16:10, 18:9 or 20:9. The game asks the core at its start how wide it may draw, so a
  new choice needs a start: on a computer the screen says so (RESTARTING TO APPLY IT...) and the program starts again by itself after 2.5 seconds, with the same arguments (the memory card is saved first; progress since the last in-game save is not kept); on Android it says FROM THE NEXT START. It goes to `settings.txt`
  (`wide auto|off|16:9|16:10|18:9|20:9`). The width is round(240 x ratio), even, kept within 320-544; 328 or less is
  4:3, so AUTO on a 4:3 screen is the original picture. `swanstation_GPU_HorizonWide` and
  `swanstation_GPU_HorizonWideWidth` in `options.txt` or `--set` win over it. With the wide picture on, the scale is
  kept within the GPU's largest texture / 1024 and the resume snapshot records the width (a snapshot made with
  another width is left out).
- ⏻ quit.

Under the cards the main screen shows the program's version (`tools/version.py`, given to CMake as
`HORIZON_VERSION` by `build.py` and `build_apk.py`; `DEV` when built by hand).

**A newer release:** at each start the program asks GitHub's API for the latest release of its repository (Android:
`assets/releases.txt`, written by `build_apk.py`; Windows, macOS and Linux: `HORIZON_REPOSITORY`, given to CMake by
`build.py`; both take `--repository`, else `GITHUB_REPOSITORY`, else the checkout's origin, and `none` for no check).
When that release's X.Y.Z is higher than the program's own, a screen says "NEW VERSION V… AT DW1HORIZON.COM" once,
as soon as the game is past its start and no other screen is open. The check repeats every 6 hours while the program
stays open (one at a time, a failure is silent; `--check-every SECONDS` shortens it for tests): a release found later
shows the screen again at the next such moment. Each found version is said once; LATER silences it until a newer
one is found or 24 hours of running have passed, so a session left open for days is reminded daily. Every system has three cards: UPDATE, WEBSITE
(the patcher there makes the new version from the player's disc; a full-screen window is minimised first) and LATER;
installs from before the updater (0.0.11 and earlier) only have DOWNLOAD and LATER. The line also stays in
the menu above the version. Offline or refused, nothing shows, and a
development build (a version with `-dev`) never shows it: its number follows the nearest tag on its branch, not the
latest release. Besides the check, the network is used by the update below: Android in Java (`INTERNET` permission),
Windows with WinHTTP, macOS and Linux with the system's `curl` (without it, no notice). `--new-version TAG` shows the
screen in tests (no check is made with `--frames` or `--press`).

**Updating in place (Windows, macOS, Linux):** UPDATE (`tools/player/update.c`, `update_desktop.c`, `update.h`; the
design is `docs/handoff/player-updates-design.md`) makes the new version from the disc the player already has, without
the patcher. It reads `horizon-update.txt` from the release, hashes the disc's `.bin` (SHA-1), and finds the shortest
chain of patches to the latest release (breadth first; a disc that is none of the published ones gets no chain and the
screen says so). Each patch is a zstd `--patch-from` file (window log 31) with a SHA-256 in the manifest; it is
downloaded to a `.part` file that a restart continues, checked, and applied with the old disc as the decoder's reference
(memory-mapped read-only), decoding straight into a memory-mapped `<disc>.new` (`ZSTD_d_stableOutBuffer`: the file is
sized first with `posix_fallocate`, so a full disk fails cleanly, and written pages are released as they go), so both
discs are file-backed and the system can evict them: the program's resident memory stays near 130 MB while patching a
894 MB disc (it was 1.75 GB with the decoder's own window; where the map cannot be made the old streaming path is the
fallback). The result is kept only if its SHA-1 is the one recorded. Each verified step commits: the current disc is
renamed aside, the new one renamed in, then the old one deleted, and the next patch starts from it. The peak is two
discs plus a patch, and a failure or cancel at step k leaves the disc of step k-1 in place and playable; the error says
which version it reached, and a retry plans again from the disc. Then the program's archive named by the manifest `player` line is
downloaded and unpacked with the system `tar`. The free space is checked first (one disc, the biggest patch, the archive
three times and some margin). Only the zstd decoder is added to the program (pinned in `CMakeLists.txt`, licence in `licenses/`).
The progress screen shows the step, a bar and the megabytes; CANCEL or the back arrow stops it and removes the partial
files. The game is saved and unloaded when UPDATE starts (a disc cannot be replaced while the emulator holds it). After the
last disc the program files are replaced and the program starts again (LATER after a failure starts it too, on the
disc reached). Locked files are renamed to `.hzold` (Windows renames the running exe) and removed at the next start. On macOS the bundle is signed again
(`codesign --force --deep -s -`) and opened with `open`. Saves are never touched. Work files live in
`.horizon-update` beside the disc and the stage folder `.horizon-update-stage` beside the program; the manifest is not
signed, only its hashes are checked, so it is as trusted as the release it comes from. Android uses the same
`update.c`, see below.

**Updating in place (Android):** the notice has three cards there too, UPDATE, WEBSITE and LATER. UPDATE saves the card
and opens `UpdateActivity` (Java, plain SDK; the game's process ends, so the disc is not in use). It reads
`releases/latest/download/horizon-update.txt` of the repository in `assets/releases.txt`, hashes the disc the player
has, asks the native library `libhorizonupd.so` (`update_android.c`, JNI class `Updater`: SHA-1/SHA-256, the manifest's
path planner, the patch apply) for the chain of patches, and checks the free space first (the new disc beside the old
one, the patches and the app, with a message that says how many MB are needed and free). Each patch is downloaded with
`HttpsURLConnection` into a `.part` file that a later try continues (`Range`), checked against its SHA-256, and applied
into `files/disc/horizon.bin.new`; a chain keeps the intermediate discs only until the next patch has used them. The old
disc is either `files/disc/horizon.bin` or, in an APK the patcher made, `assets/horizon.bin` read in place inside the APK
at its offset; it is not touched. When the last disc has been checked it is renamed to `files/disc/horizon.bin`, the
cue is written, and the file `files/disc/updated` records that the app should play that disc. Then the template APK of
the release (`player android` line of the manifest, `Horizon-Play.apk`) is downloaded, checked (SHA-256, and it must be
this app's package), and handed to the system installer: `ACTION_VIEW` on `content://com.dw1horizon.play.updates/`
(`UpdateProvider`, a read-only provider for that one file, standing in for androidx's `FileProvider`: no support
libraries). The app declares `REQUEST_INSTALL_PACKAGES`; if "install unknown apps" is off for it, the screen opens that
setting (`ACTION_MANAGE_UNKNOWN_APP_SOURCES`) and goes on when the player comes back. The new template is signed with the
shared key (`build_apk.py` now signs with `tools/patcher/android-key.json` by default, converted to what `apksigner`
takes; `HORIZON_KEYSTORE` still overrides), so it installs over the old app and the saves stay; the old APK's 900 MB are
freed by the install, and the new app, which has no disc inside, finds `files/disc/horizon.bin`, its cue and `updated`,
and starts the game at once (`LauncherActivity`). Choosing another disc by hand removes `updated`. If the installer is
cancelled the new disc stays and the next UPDATE skips straight to the install. Later updates patch
`files/disc/horizon.bin` the same way (new file, rename). Android shows the screen's strings in English and Spanish
(`res/values*/strings.xml`).

**Auto update:** with AUTO UPDATE on (the default) a newer release found by the check is downloaded while the game
plays, so that UPDATE only applies it. On a computer (`update_desktop.c`, `upd_bg_start`) one worker thread at low
priority (its `curl` child at the same niceness; the thread yields between blocks, and the game's frames come first)
fetches `horizon-update.txt`, hashes the disc, plans the chain and checks the space (the same check as UPDATE) before
fetching anything; if there is not enough, nothing is downloaded and the notice is the ordinary one. Then it downloads
each patch and this system's program archive into `.horizon-update`, the same `.part` and resume layout UPDATE uses,
checking each file's SHA-256 as it completes (a wrong file is fetched once more from the start). Files of an earlier plan
are removed; a newer release found meanwhile discards the old plan's files and plans again; files already verified on
disk (name, size, SHA-256) are reused after a restart. The connection does not matter: there is no Wi-Fi-only rule.
When everything is there the notice's first card reads UPDATE READY; while it downloads the notice and the menu show
DOWNLOADING UPDATE n PERCENT. Accepting a ready update makes no request: the manifest kept in `.horizon-update` is used,
the patches are applied with a commit per step and the program is swapped as usual; a file that is missing or no longer
verifies is silently fetched again. The setting is SETTINGS, AUTO UPDATE (YES or NO). With NO nothing is downloaded until
UPDATE is accepted, as before, and a download in progress stops at once. On Android `BackgroundUpdate` (Java, a daemon
thread in the game's process) does the same into `files/update` (the folder `UpdateActivity` uses, whose `download()`
already skips a verified file): it reads `auto_update` from the same `settings.txt` every second, keeps `ready.txt` and
the manifest when all is there, and `HorizonActivity.updateReady` / `updatePercent` are what the menu shows;
`UpdateActivity` uses the kept manifest and so makes no request.

Tests: `python3 tools/player/test_update.py PATH/TO/horizon-play` builds synthetic discs, makes the patches with the
`zstd` command, and runs `horizon-play --update-selftest MANIFEST DIR OLD OUT` (chains, shortcut, already latest,
unknown disc, corrupted patch, wrong checksums, damaged manifest) `--update-selftest-commit` (the committing chain in place: a failure at step 2 leaves step 1's disc, a retry finishes,
the peak is under three discs) and `--update-swap-selftest` (the program swap and the
`.hzold` cleanup, saves untouched), comparing byte for byte. `--update-test DIR` runs the whole flow in the real menu
from a folder holding `horizon-update.txt` and the assets, updating the disc in place and stopping when the program is staged (the program is not installed);
`--update-test-slow MS` pauses at each progress report so a screen can be photographed. `--update-test-url URL`
makes the files come from a server (`http://127.0.0.1:PORT`, the manifest's `latest` still being the found release); with
`--frames` the game logs `pace: frame N, 120 frames in X ms, slowest Y ms`. `tools/player/test_background_update.py
BUNDLE DISC.bin` (under `xvfb-run`; needs `zstd`, `xdotool`, `scrot` and a program built with its X11 video driver) runs
the auto update scenarios against a loopback server that logs every request: auto update off, the frame pace with and
without the download, UPDATE READY applying with no request, corrupt and half files, a newer release in mid-download,
and the setting kept through the menu and a restart. The Windows and macOS swap and
restart are written but have only been run on Linux for the shared parts.

**Where the player left off:** Android may end an app it has sent to the background, and the game would lose what
was played since its last save. So when the app goes to the background the whole machine is written to `resume.state`
in the saves folder (about 11 MB, through a `.new` file), and a start that finds it goes on from that moment, without
the start's black screens. The file lives only while the app is away: it is deleted when the app comes back by itself,
as soon as it has been loaded, on QUIT and when a memory card is imported, so an old moment never comes back over a
newer save. Its header ties it to this program's version and this disc's size, and the memory card stays the one on
file (the snapshot's copy of the card is not used). `--suspend-at N` keeps it at frame N and ends, as Android would.

**The first start** asks nothing about the controls: the keyboard (RetroArch's keys), every controller and the touch
pad all work at once. On Android the touch pad shows from the start when no controller is connected; elsewhere a tap
or a click shows it. Choosing CONTROLLER or KEYBOARD in the menu writes `mode pad` to `controls.txt` (an older
`mode touch` still starts with the touch pad shown).

**Setting the buttons** (✎): the game waits and the drawn PlayStation controller lights each of its buttons in turn
(the pad's four directions, Cross, Circle, Square, Triangle, L1, R1, L2, R2, SELECT, START): press the key, controller
button, hat or axis wanted for it. The back arrow at the top left (a click or tap) or Escape stops it and leaves the
buttons as they were. The first press decides whether the keyboard, the controller or the other joystick is being set;
one input cannot take two buttons. Nothing pressed for ten seconds stops it there, the buttons already pressed kept.
However it ends, the menu shows the controller with nothing lit, "CHOOSE A BUTTON TO CHANGE IT": an arrow lights a
button, and confirm (or a click or tap on it) asks for that one alone; an input another button had swaps with it. The
choice goes to
`controls.txt` in the saves folder (`pad cross=a`, `key cross=Z`, `joy cross=b2` / `h0.1` / `a1-`: SDL's controller and
key names, a raw button, hat direction or axis side), which can also be edited by hand. (`tools/player/controls.c`,
`menu.c`)

**Touch:** with touch chosen, a touch pad is drawn over the picture (a D-pad, the four face buttons, L1/L2/R1/R2,
SELECT, START and the menu button; several fingers at once, the D-pad in eight directions). It steps aside when a
controller button or a key is pressed and comes back at the next touch. `--touch` shows it from the start on any
system. (`tools/player/overlay.c`: drawn at start into one texture, no image files.)

## A setup wizard

A Windows setup program that installs Horizon Play and the game in one go, made the way the Android APK is. CI
publishes an **empty template** as a release asset, `Horizon-Setup.exe` (`desktop.yml`, artifact
`horizon-setup-template`): an NSIS wizard and Horizon Play, **no game data**. On the player's own computer the desktop
patcher downloads it (cached by tag), appends the disc it just built to a copy and writes `<disc>-Setup.exe` next to
the disc (**Windows installer (.exe)** button, `desktop.make`, `tools/patcher/setup_exe.py`). That file holds the player's disc, so it stays on their computer.

```
python3 tools/player/installer.py --player "Horizon Play" --out Horizon-Setup.exe        # the template (makensis)
python3 tools/patcher/setup_exe.py Horizon-Setup.exe DISC.cue DISC-Setup.exe              # the template plus a disc
```

`installer.py` runs `makensis` from the PATH, from `Program Files (x86)\NSIS` (preinstalled on the Windows runner; the
workflow installs it with choco if not), or in a Docker `ubuntu:24.04`. `setup_exe.py` (standard library, streamed,
one `.bin` per disc) copies the template and appends the `.bin`, the cue text (its FILE renamed to
`Digimon World Horizon.bin`) and a fixed 24-byte trailer: bin size (u64), cue size (u32), format version (u32), the
magic `HZSETUP1`, little endian. The template is built with `CRCCheck off`: NSIS reads only the data length its first
header records, so the appended bytes are ignored, but its CRC check covers the whole file and would be the one thing
to object to them.

The wizard (English or Spanish) installs for the current user, without administrator, into
`%LOCALAPPDATA%\Programs\Digimon World Horizon`, adds desktop and Start menu shortcuts that open the disc, and an entry
in Windows' installed apps. NSIS cannot copy 600 MB quickly, so after the player files it runs
`horizon-play.exe --unpack SETUP DIR` (`unpack_setup` in `horizon_play.c`: reads the trailer, writes the `.bin` and `.cue`
through `.new` files, renames them; nonzero exit and a message on stderr when the trailer is missing, wrong or a write
fails), and aborts the install with a message if it fails. A template run with no disc appended says so at the start
(`.onInit` reads the last 8 bytes for the magic) and quits before installing anything. The last page offers **Play now**.
The uninstaller removes the install folder with the disc; the saves stay (`%APPDATA%\Horizon\Horizon`). A silent
`Setup.exe /S /D=DIR` works (the CI check runs it, then `Uninstall.exe /S`). The macOS patcher does not carry the
template (the macOS job would have to wait for the whole Windows job): make the setup on a Windows computer.

## A Mac app, and a Linux installer

On a Mac, the desktop patcher's **Mac app** button (`desktop.make`, `tools/patcher/mac_app.py`) writes
`<disc>-Mac.dmg` next to the disc: a disk image with `Digimon World Horizon.app` and an Applications link to drag it
to (`hdiutil create -format UDZO`). The app is a copy of the Horizon Play .app the patcher carries, with the disc added
in `Contents/Resources` as `Digimon World Horizon.bin` and `.cue`; Info.plist names it "Digimon World Horizon" and the
bundle id stays, so both apps share the saves (`SDL_GetPrefPath("Horizon", "Horizon")`, `~/Library/Application
Support/Horizon/Horizon`, not tied to the bundle). Started with no disc argument, Horizon Play first looks for
`Digimon World Horizon.cue` beside its core (`SDL_GetBasePath`: the Resources folder in a Mac app, the program's own
folder elsewhere) and plays it, and only then falls back to `last-disc.txt`. The CLI
(`python3 tools/patcher/mac_app.py "Horizon Play.app" DISC.cue OUT.zip`) makes a zip that keeps symlinks and execute
bits; a `.dmg` needs a Mac.

Signing: adding files breaks the bundle's seal, so on a Mac the copy is signed again ad hoc (`codesign --force --deep -s
-`, with the quarantine mark removed). That replaces the template's Developer ID signature and its notarization: the
app runs on the Mac that made it, but one copied to another Mac (or made by the CLI elsewhere, which cannot sign at
all) needs `xattr -cr "Digimon World Horizon.app"` once, or right-click then Open. `desktop.yml`'s macOS job makes a
dummy-disc dmg, mounts it, compares the bin, runs `codesign --verify` and tries a short launch.

**Linux:** `python3 tools/patcher/linux_run.py Horizon-Play-Linux-x86_64.tar.gz DISC.cue DISC-Linux.run` writes a self
extracting installer (`tools/patcher/linux_run.py`): a short POSIX sh header and a tar.gz at a recorded byte offset, with
the Linux player bundle (`player.yml`'s tarball) and the disc as `Digimon World Horizon.bin/.cue`. `./DISC-Linux.run`
installs without sudo into `${XDG_DATA_HOME:-~/.local/share}/digimon-world-horizon` (`--target DIR` changes it),
writes `digimon-world-horizon.desktop` in `~/.local/share/applications` with the icon beside the game, copies the
launcher to the desktop folder when `xdg-user-dir DESKTOP` has one (trusted through `gio` where possible), and leaves
`uninstall.sh` (`--uninstall` runs it): it removes only what the installer put in the folder and the launchers, and
keeps the saves (`~/.local/share/Horizon/Horizon`). In a terminal it asks whether to start the game; a double click
starts it (`--no-start` never does). `player.yml` makes one from a dummy disc, installs it, compares the bin, checks
that the player finds the disc with no argument, and uninstalls. The desktop patcher has a **Linux installer (.run)**
button (`desktop.make`) that downloads the release's `Horizon-Play-Linux-x86_64.tar.gz` (attached by `player.yml`) and
builds it. On Windows and Linux the Mac button writes `<disc>-Mac.zip` from the release's `Horizon-Play-macOS.zip`
(`ditto --keepParent`); it cannot be signed there, so on the Mac the first open is right-click then Open.

## Languages

The menu and the overlays (settings, quick saves, the update notice and its errors, the controller screen, the
pause and resolution notes) come in the ten languages of the game: English, Spanish, Brazilian Portuguese, French,
German, Italian, Japanese, Catalan, Simplified Chinese and Indonesian. The language in use is, in this order:

1. the choice in SETTINGS, LANGUAGE (AUTO, or one language written in its own name), kept as `language CODE` in
   `settings.txt` (`auto`, `en`, `es`, `pt-br`, `fr`, `de`, `it`, `ja`, `ca`, `zh-hans`, `id`);
2. the language the game is set to, read from the newest save on the memory card (the 8th byte of the options it keeps, docs/reference/save-format.md). A
   language changed in the game's OPTIONS but not saved yet is not seen until the game saves;
3. the system's language (the first of the user's preferred languages that is one of the ten; Indonesian also as its old code `in`);
4. English.

The texts are one table, `tools/player/lang_strings.def`, one row per text with the ten languages side by side;
English is the reference, the short menu wording reuses the game's own terms, and a row written `S(` has one text for all of them. Rows starting `MB_` are the system's message boxes (the system draws those in its own font).
Android's own screens (the launcher and the update screen) use `android/res/values*/strings.xml`, in the same ten
languages (Indonesian in `values-in`, the code Android uses), and follow the same choice in SETTINGS (otherwise Android's language).

**Drawing:** the overlay has no pre-drawn words. Text is UTF-8 and every capital letter is made from the 5x7 dot font
(the Latin-1 letters the languages need, the accents drawn over or under it) when the overlay starts, one cell per
character, so a new language only needs its characters in the font. Japanese and Chinese characters are 12x12
shapes from Fusion Pixel (SIL OFL 1.1, see THIRD-PARTY.md): the subsets the game already carries plus 12 characters
only the menu needs, cut by `tools/player/gen_lang_glyphs.py` into `lang_glyphs.c` (only the characters the table
uses). The overlay's texture is 1024 x 4096 (16 MB; a graphics chip that cannot make a 4096 texture cannot run it).
A word wider than its card first narrows to 75 %, then breaks into two or three lines (after a space, or between
Japanese and Chinese characters with the usual rules for punctuation), and a single long word narrows until it
fits. Card pictures that are words (the language names, the volume levels) are never broken, only narrowed.

**What is not translated:** the game itself (it has its own language option), file names and paths in the
messages, the version number, and the text of an operating system error (`SDL_GetError`, a Java exception) when one
is shown inside a message. Traditional Chinese systems get Simplified Chinese.

**Tests:** `python3 tools/player/test_lang.py [horizon-play]` checks that every text exists in all ten languages, that
the `%d`/`%s` fields agree, that every character is in the font and `lang_glyphs.c` is current, and (with the
program) the choice order, the locale names and the memory card parsing (`horizon-play --lang-selftest`).
## Online

Online battles (design: docs/handoff/online-battles-plan.md; the server is `server/online/`, deployed with `server/online/DEPLOY.md`). Horizon Play has
no room screens of its own: rooms are made, joined and started from the game's own menu (the online NPC in the Arena
lobby of File City). The player only carries the network and picks the fight sent on start. Every release build is made with
the project's server (`tools/player/build.py` and `android/build_apk.py` pass `-DHORIZON_ONLINE_URL`, `ONLINE_URL` in
build.py, and fail the build if the configuration lacks it: 0.0.13 shipped without it and Hagurumon's menu never opened),
so online is on unless `online=off` is in `options.txt` (or `--online off`). A build made without it (`--online-url none`,
for tests) has it off unless the player is given a server: `--online wss://HOST/ws` or `online=wss://HOST/ws` in
`options.txt` (`online=default`: the server the build was made with). `tools/player/test_online_default.py` guards this.

- The game talks to the player through the lobby block at 0x80700C00 (beside the mailbox): its room commands (create,
  join with a code, start, leave) and the room's state. The player carries each command out once, every frame.
- The fight sent on start is the first forest arena of `online_arenas.h` whose first fighter is the partner now in the
  game (read from its memory), else the first forest arena. `--online-arena NAME` (`online_arena=`) picks one instead.

For tests and the command line, `--online-room new` (or `online_room=new`) creates a room and starts the match when a
second player joins (with `--online-arena NAME`, that arena's fight; else an empty start the game ignores), and
`--online-room CODE` joins one; `--online-ca FILE` (`online_ca=`) trusts another root (a test server's self-signed
certificate). `--qs-script` ops for the link: `until:members=N|phase=N|results=N|code` (waits up to 60 s for its state)
and `sleep:MS`.

- `online_net.c` runs a network thread: one WebSocket connection (`online_ws.c`, our own RFC 6455 client over the
  system's sockets, TLS by mbedTLS 3.6.8 fetched by CMake at a pinned hash; `-DHORIZON_ONLINE_TLS=OFF` builds
  without, ws:// only). It says hello with the version and the install key, keeps the connection with a ping every
  15 s, and reconnects with backoff (1 s doubling to 30 s, with jitter) under the same key, so the server puts the
  player back in its match. A version the server refuses stops the tries until an update.
- The install key: 16 random bytes in `online.key` in the data folder, made on first use. It is never logged and the
  diagnostics zip does not take it; the server only shows a hash of it (the player's public id).
- Every console frame the main thread writes the mailbox header at 0x80700000 when it is not there (magic HZON,
  version 1; also after a reset, a quick load or a resumed snapshot) and moves frames between the game's rings and
  the network thread's queues (`online_queue.c`); the host-link flag tells the game the connection is up. Nothing is
  written to the game's memory with online off. Quick saves and loads are refused while the game says an online
  fight is running.
- What the player is told: `on_notice` (online_net.c) turns the server's answers into a short message that the host draws
  over the game for 15 s (`overlay_set_notice`, English capitals, up to two lines): the server refused this version
  (it names the minimum version it sent), a match ended for reason 4 (the game builds differ: update), the server is
  closed for maintenance or full, or no connection could be made. Host-drawn, so it costs no game text, heap or overlay bytes.
- Test: `tools/player/test_online_net.c` (its first comment has the commands) starts the server and plays a match
  between two players' simulated mailboxes over ws://, and over wss:// with a self-signed certificate: room, join,
  every tick in order, a deliberate wrong hash answered with a desync, one player's connection dropped mid-match and
  resumed with the missed ticks, the server killed and started again with both players back under the same ids.
  Linux only was run; the Windows (Winsock, BCryptGenRandom), macOS and Android paths compile from the same files but
  were not built here.

## Licences

See [THIRD-PARTY.md](../THIRD-PARTY.md). The core is GPL-3.0 and ships as its own library with its source linked in
`NOTICE.txt`. The host is MIT.

## Quick saves

The menu's QUICK SAVES keeps the whole game as it is at one moment, in eight slots, and puts it back later. It is not the
memory card: the card is never part of a load, so a load cannot undo a real save. A slot shows the picture at the moment
it was made, the date and time, and the version.

- A slot is the file `quicksaves/slotN.hqs` in the player's data folder (beside `settings.txt`), so it survives
  updates. Android keeps it in the app's files folder. Writing goes to a `.new` file first and then replaces the slot.
- File: `HZQSAVE\0`, a 256-byte little-endian header (format, time, disc SHA-1, build id, version, sizes, CRC-32), the
  thumbnail (RGB, at most 256x192), the game's snapshot (zstd) and the game's own save image (a compatible-save blob, 8 KB, the bytes a memory card save writes; empty for a slot taken
  on a game with no mailbox).
  Sizes are checked before anything is allocated.
- The menu: pick a slot; an empty one saves at once, a used one offers LOAD, SAVE (asks before overwriting) and DELETE
  (asks). The cards are not reachable during an update or an error screen, nor before the game has started.
- A slot loads as a snapshot only on the disc (SHA-1, worked out after the start and cached in `quicksaves/disc-id.txt`
  by size and time) and the program build it was made with, and it comes back exactly.
  The build id is the core's hash, the picture width and the snapshot size. WIDE AUTO measures the screen once and keeps
  the width in `settings.txt` (`wide_auto N`) until the shape is chosen again, because the size a phone or a desktop
  reports can differ between starts and a slot only fits the width the game was started with. A slot that does not match
  logs both build ids in `horizon-play.log`; the menu does not call a slot old before the disc id is worked out.
- The game's own copy: the game keeps a mailbox in its memory (`MOD_QS`, patch "Quick saves in Horizon Play"). A save asks
  it for a fresh save image, which the game builds with its card-save code, but only when the player is free (no battle,
  no dialogue, no menu); otherwise the slot keeps the last image the player took in such a moment (asked every minute or so
  while playing, with no menu open). The snapshot is taken first, so the slot keeps its exact moment.
- A slot from another version asks LOAD SLOT N ANYWAY? (the slot's line still says OLDER VERSION). YES puts the game's own copy through the game's
  card-load code, which brings the map, the tamer's place, the partner, the money and the stats back as that version
  stores them (what this version no longer has is dropped). If the game is not free then (a battle, a dialogue), the
  screen says NOT NOW and nothing changes. A slot with no image still says THIS QUICK SAVE IS FROM AN OLDER VERSION.
- Tests: `test_quicksave.py EXE` (format round trip, mismatch, delete, overwrite, damaged files); `test_quicksave_restart.py EXE CORE DISC.cue` (a save loads in the next run under another reported screen size); `--qs-script
  "frame:save|load|delete:N,frame:dump:FILE,frame:shot:FILE,frame:poke:ADDR=VALUE,frame:mailbox:x"` and `--qs-disc-id SHA1` drive a real run headless
  (`--frames N --press ...` to reach the menu); a RAM dump after a load is byte-equal to the dump at save time.

## Game speed

SETTINGS has a GAME SPEED card (the name is the one constant `LABEL_GAME_SPEED` in `overlay.c`) with X1 (NORMAL, the
default), X2 (FAST) and X4 (FASTER), kept in `settings.txt` as `speed 1|2|4`. It is separate from the CPU speed
setting. At X2 and X4 the main loop runs that many of the game's frames for each one shown, with the input read once per
shown frame, on desktop and Android alike. By default, fast-forward sound stays on using a 1-pole low-pass filter, fractional downsampler and short fade-in
to avoid aliasing and clicks (**Fast-forward sound** in GAME AND SOUND, `ff_sound 1|0` in `settings.txt`). `--speed N` sets it for one run (tests); at the
end of a run the log says `core frames: A for B shown`. Test: A is 1, 2 or 4 times B, and the memory after 750 shown
frames at X2 (375 at X4) is byte-equal to the memory after the same number of game frames at X1.

## Volume, auto pause, auto resolution

SETTINGS has these cards after AUTO UPDATE (names are constants in `overlay.c`); each is kept in `settings.txt`.

- VOLUME: 0 (MUTE), 25, 50, 75 or 100 percent, key `volume`. The level scales the samples before they are queued, so
  the dynamic rate control and the pacing by the sound are untouched. 0 is the mute (there is no separate switch).
  `--audio-selftest` and the test measure the level: at 50 the RMS of the written sound is half, at 0 it is exactly zero
  and the file has the same length.
- AUTO PAUSE: YES (default) or NO, key `auto_pause`. When the window loses the focus (or is minimised, or Android sends
  the app away) the game and its sound stop and the picture is dimmed with a PAUSED line; they go on from the same game
  frame when the focus is back. It is its own flag, apart from the one that decides whether `resume.state` is kept. On
  Android NO cannot keep the game running in the background: SDL blocks the app's loop there, so the setting changes
  nothing. `--focus-test LOST_MS:GAINED_MS` pushes synthetic focus events for the test.
- PGXP: YES or NO (default), key `pgxp`. DuckStation's geometry correction: the core's `swanstation_GPU_PGXPEnable`,
  applied at once.
- TEXTURE FILTER: OFF (default), JINC2 or XBR, key `filter` (`off`, `jinc2`, `xbr`): the core's
  `swanstation_GPU_TextureFilter` (`Nearest`, `JINC2`, `xBR`), applied at once. The core has one filter for textures and
  sprites alike, so it also softens the 3D models, the HUD and the text, not only the map backgrounds (the maps are
  fixed 2D pictures: the resolution setting does not sharpen them). JINC2 keeps the grass and the other textures of the
  backgrounds and is the cleaner of the two; XBR gives them a painted, oil-like look. Known limit: JINC2 (and Bilinear) show a
  faint seam where two 128-pixel background tiles meet, because every sample is held inside its own tile; OFF has none.
  The older `xbr 0|1` line of `settings.txt` is still read (1 is XBR) and is rewritten as `filter` at the next save; if both
  lines are there `filter` wins. A line in `options.txt` for either option wins at the start. Both filters are heavy: a weak
  phone may need a lower resolution, and a GL driver without dual-source blending shows OFF whatever is chosen.
- AUTO RESOLUTION: YES (default) or NO, key `auto_res`. The scale chosen in RESOLUTION is the ceiling. Once a second the
  loop counts the game's frames; three seconds in a row below 88 percent of the console's rate lower the scale by one
  step of the RESOLUTION list (never below the first) and a RESOLUTION LOWERED line shows for three seconds. After a clean
  stretch (97 percent or more, 30 seconds) the scale goes up one step; a step up that is undone within 30 seconds doubles
  the next wait (up to 10 minutes), and one that holds for a minute resets it, so it cannot oscillate. It is inactive at GAME
  SPEED X2 and X4, while paused, while the menu is open, while the game starts (8 seconds) and for 5 seconds after any
  change, and a window that had a pause or the menu in it is dropped. The automatic scale is never written to
  `settings.txt` and never changes the chosen one; choosing a scale in the menu, or AUTO RESOLUTION NO, goes back to the
  chosen scale at once. A scale change is live (an option the library reads again at the next frame, no new start of the
  renderer): measured here on a software renderer, 2 to 6 gives one frame of about 80 ms against 20 ms normally and the
  picture is then 1920 x 1344; a real GPU was not measured. Test flags: `--pace-test` (a `--frames` run keeps the
  console's pace), `--synth-slow MS[:UNTIL_FRAME]` (a delay per frame of MS times the scale), `--ar-wait MS` (the first
  clean stretch) and `--scale-at FRAME:SCALE` (the menu's change at a frame). `test_settings_pack.py` shows a slow
  machine stepping 4, 3, 2 and settling, the recovery up to the chosen scale, the borderline machine's tries getting
  further apart, and NO and X2 doing nothing.

## Screenshot and diagnostics

- SCREENSHOT writes a PNG of the game's picture (the whole rendered picture, at the scale in use, without the menu) to the
  `Screenshots` folder in the data folder (`horizon-STAMP.png`); on Android it is exported to Pictures/Digimon World Horizon. PNG, deflate with
  fixed Huffman codes and a zip writer are in `zipw.c` (no zlib is linked): a 2987 x 2240 picture is about 1 percent of
  its raw size and is pixel-identical to the picture. A short result screen names the file.
- DIAGNOSTICS writes one zip (`Diagnostics/horizon-diagnostics-STAMP.zip`, `diag.c`, `zipw.c`) that a player can send: `report.txt` (versions, machine, graphics, free
  space, the disc's checksum and size, a few game values read at the American disc's addresses, `settings.txt`, the last
  log lines), `log.txt`, `screenshot.png`, `memory-card-1.mcd`, `main-ram.bin` (the whole 8 MB) and `state.bin`
  (a serialized snapshot of the machine, video memory included, which the library does not expose in any other way).
  Everything is scrubbed first: the home folder, user name, computer name, the data folder and the disc path become
  labels such as `<data>`, `<disc>` and `<home>`, IP addresses are blanked, in the texts and in the binaries (the
  scrubber works on bytes and keeps lengths). `--diag-selftest` checks the scrubber; the test plants a user name, a home
  folder and a computer name and finds none of them in any entry.
- Video recording was left out: nothing the program links encodes video, and writing an encoder is a different project.

## Updates

Players move from one release to the next without the source discs, using a delta per output disc
(`docs/handoff/player-updates-design.md`). The release side lives in `tools/update/make_update.py`.

- **What a release makes.** For each base disc the cut built, `update-<from>-<to>.zst` (a `zstd --patch-from` delta from
  the previous release's disc of the same base to this one, about 5 MB for a 938 MB disc), and `horizon-update.txt`, the
  manifest listing every edge ever published (`edge` lines), the latest version and the per-platform program archives
  (`player` lines). Both go up as release assets.
- **Where the previous discs are cached.** Every tagged cut copies its 14 output discs to the disc cache,
  `CACHE/<version>/<key>.bin` (`us`, `de`, `eu`, `jp1`, `eu+dw3-us`, ...; `tools/update/release_discs.py`), and the next
  tagged cut reads them from `CACHE/<previous version>/` (or from `--update-from DIR`, `DIR/<key>.bin` and
  `DIR/horizon-update.txt`), makes the deltas, checks every one (it must apply to the cached disc and give the recorded
  SHA-1) and attaches the files. The cut keeps the output disc of every base and source variant (`dwpatch make-release
  --keep-outputs`). A disc that did not change gets no edge; every disc of the release still gets a `current` line, so it
  is recognised as up to date. The update edges gate (docs/release/releasing.md) fails the cut when any disc of the
  previous version has no path to the new one. `--player-assets DIR` records the program archives
  (`Horizon-Play-Linux-x86_64.tar.gz`, `-Windows.zip`, `-macOS.zip`, `Horizon-Play.apk`) as `player` lines; the
  workflows build them after the tag, so download them from the release first (or add them later with
  `make_update.py players`) and upload the manifest last.
- **By hand.**

  ```
  python3 tools/update/make_update.py add --from-disc OLD.bin --to-disc NEW.bin --to-version 0.0.13 --out OUT
  python3 tools/update/make_update.py add --prev-manifest OUT/horizon-update.txt ...   # later bases and versions
  python3 tools/update/make_update.py add-player OUT/horizon-update.txt --platform windows Horizon-Play-Windows.zip
  python3 tools/update/make_update.py check OUT/horizon-update.txt OUT DISCDIR...      # every edge applies
  python3 tools/update/make_update.py plan OUT/horizon-update.txt FROM_SHA1            # shortest path to the latest
  ```

  Tests: `python3 -m unittest tools.update.test_make_update tools.update.test_release_discs`.
