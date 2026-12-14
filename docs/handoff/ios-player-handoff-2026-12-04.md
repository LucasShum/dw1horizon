# Horizon Play for iPhone and iPad: handoff (2026-12-04)

## Update 2026-12-14: it runs on a device
A recent iPhone, iOS 26, built on a Mac, disc 0.0.12 in the app's Documents folder. The sections below this one are
the notes from before (draft PR #926 is now #1118).

- **Fixed:** `card_import.c` was missing from the iOS sources (link error); iOS's sandbox refuses `shm_open` (the core
  maps an unlinked temporary file); the screen is SDL's own framebuffer, not 0; with the 27 SDK the program is marked as
  linked with 26, or iOS kills it at launch for having no UIScene life cycle.
- **Speed:** one 600-frame measure just after the start: 60 fps, core 5.5 ms a frame (worst 8.4) at CPU 250 %, scale 2.
  Measure again in longer play before deciding on the CPU option.
- **Install:** Xcode's automatic signing works. Sign with the full `<team>.com.dw1horizon.play` as
  `application-identifier`, not the team profile's `<team>.*`: iOS refuses an upgrade that changes it. The disc was copied with `xcrun devicectl device copy to --domain-type appDataContainer`.
- **Since then:** a disc inside the IPA (`ipa.py`) installs and boots; the app has its icon; the desktop and web patchers
  have an iPhone (.ipa) button; `desktop.yml` builds the template and attaches it to a release.
- **Not checked yet:** the picture and the sound by eye and ear, touch pad, rotation, saves and quick saves, card import
  and export, online; an unsigned IPA given to Sideloadly, AltStore or SideStore (installs so far were signed here with
  `codesign`); the new CI job on a release tag.
- **Later:** SDL with UIScene (or SDL 3) instead of the SDK mark; CI (`macos-15`) not seen green yet.

Branch `ios-player`, draft PR #926. Written on Linux with no Xcode, so **nothing here has been compiled for iOS or run
on a device yet**. The first job is to get it building on the Mac and running on an iPhone.

## What exists
- `tools/player/horizon_play.c`: `HORIZON_IOS` (from `TargetConditionals.h`) and `HORIZON_PHONE` (Android or iOS: full
  screen landscape, touch pad shown, scale cap 3). iOS loads the core from `Frameworks/swanstation_libretro.dylib`,
  keeps saves in `$HOME/Documents` (the Files app shows it), forces `CPU_ExecutionMode=CachedInterpreter` and
  `FastmemMode=Disabled` (no JIT on iOS). Card EXPORT only writes the file there; IMPORT takes `import.mcd` from that folder.
- `tools/player/CMakeLists.txt`: an `elseif(IOS)` branch (SDL static, GLES 3, `ios/Info.plist.in`, no updater sources).
- `tools/player/swanstation-ios.patch`: the core's CMake builds no recompiler when `IOS`.
- `tools/player/ios/build_ipa.py`: on a Mac, builds host and core for `iphoneos` arm64 with Makefiles (no Xcode
  project, no signing) and zips an **unsigned** `Horizon-Play-iOS.ipa`. Needs `--openbios` (build it on Linux:
  `python3 tools/player/build.py --openbios-only openbios.bin`, or take the `openbios` artifact of `ios.yml`).
- `.github/workflows/ios.yml`: runs that on `macos-15` and uploads the template as artifact `horizon-play-ios`.
- `tools/patcher/ipa.py`: puts the disc into the template as `Digimon World Horizon.bin/.cue` inside the app
  (the host finds that cue beside itself, as the macOS app does). Tested with a dummy IPA only.

## First steps on the Mac
1. `gh run list --branch ios-player` and read the `ios` job's log, or run `build_ipa.py` locally. Expect compile
   and link errors in both the host and the core (SwanStation's CMake has never been built for iOS; look at
   `dep/` and `src/common` first, and at what `SDL2-static` needs to link on iOS).
2. Check the IPA: `Payload/Horizon Play.app/horizon-play` is arm64 with an iOS `LC_BUILD_VERSION`, the dylib is in
   `Frameworks/`, `system/openbios.bin` is there.
3. Add the disc with `ipa.py`, sign with AltStore/SideStore/Sideloadly (a free Apple ID is enough) and install.
4. Look at `horizon-play.log` through the Files app and fix what fails: the dylib load (an iOS dylib may need to be
   signed and loadable by the signing tool), the GLES 3 context, the audio, the touch pad, rotation.

## Open questions
- **Speed**: the cached interpreter against the 250 % CPU option (`swanstation_CPU_Overclock` in the `fixed` table of
  `horizon_play.c`). Measure the frame rate on the real device; lower it for iOS if needed.
- **JIT**: a device with JIT enabled (StikDebug) could use the recompiler, but the iOS patch removes it. A later option.
- **Updater**: none on iOS. The in-place updater is `update_desktop.c` (desktop) and `update_android.c` (Android); an
  IPA cannot replace itself, and a new IPA has to be signed again. The new-version notice (GitHub API check in
  `horizon_play.c`) still works and the WEBSITE card opens the release page. Sideloading tools can refresh the app.
- **Patcher**: no button yet in the desktop patcher (`desktop.make`, `tools/patcher/gui.py`); the template is not
  published with a release (`desktop.yml` has the Android pattern to copy: download the template on demand).
- **Docs**: the "iPhone and iPad" bullet in `docs/player.md` says "in progress"; update it as it becomes true.

## Next phases (decided 2026-12-04, in this order)
1. **Get 0.0.12 running on a device** (the steps above). The disc may stay out of the IPA: copy
   `Digimon World Horizon.cue/.bin` into the app's Documents folder (Files app); the host plays it from there.
2. **Disc updates over the air.** iOS runs only code signed for the device, so the host and the core cannot be replaced
   by the network (a new IPA, rarely). The game content is data: reuse `update.c` (manifest `horizon-update.txt`, zstd
   `--patch-from` chain, SHA checks) with an iOS download layer (`NSURLSession` in a small `.m`; there is no `curl`),
   writing the new disc into Documents. No "replace the program" step: when a release needs a new host the notice says
   to install the new IPA.
3. **A WebView layer for what changes often** (menu, settings, updater, online lobby and matchmaking, news, texts): HTML
   and JS in a `WKWebView` over the SDL view, downloaded as a content pack with hashes checked like the patches, and a
   `WKScriptMessageHandler` bridge to the native side (save, battle start, apply patch). The frame loop, the touch pad
   and the online per-frame sync stay native. Not the whole emulator in WebAssembly: no JIT, and 700 MB does not fit
   Safari's memory. Do it only after phase 1 shows the emulator plays well on the device.
