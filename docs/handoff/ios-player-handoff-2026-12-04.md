# Horizon Play for iPhone and iPad: handoff (2026-12-04)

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
