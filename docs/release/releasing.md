# Releasing

An annotated `vMAJOR.MINOR.PATCH` tag names a release. `tools/version.py` supplies
its version, UTC tag date and source commit. Push the tag to run
`.github/workflows/release.yml`: validate the prepared artifacts, assemble and test
the static site, deploy with `actions/deploy-pages`, then publish the draft GitHub
Release with the package attached. Manual dispatch accepts the same existing tag
and retries publication. CI installs Python 3.10 and no Python packages.

## What still requires local discs

This is a publication workflow, **not a disc-free reproduction of the game**.
The checkout can generate the page and its disc metadata without discs:

```sh
python3 tools/release_pages.py page --out build/page-preview
python3 -m http.server --directory build/page-preview
```

The preview has no playable engine. CI never deploys that preview.
`tools/release.py` cannot produce a playable package without all seven registered
DW1 bases, the three source games, extracted USA files, the pinned decomp and the
native toolchain. `make-release` computes patches, output pins and the bundle by
reading those inputs. `web/build-engine.sh` records USA and Japan Rev 1 builds
and source extraction; even cached records do not eliminate all disc reads.
Do not upload discs, extracted trees, native outputs or build caches to Actions.

Prepare locally on the **exact public repository commit and annotated tag**.
Artifacts from the private development repo have a different commit and will be
refused, even if their version text matches. The reviewed public source snapshot needs its own build. Use the local release pipeline and its heap/save/native/browser gates
as described in [the patcher guide](../patcher.md#release-pipeline), retaining the
verified `package/` and `engine/` outputs. The current full pipeline includes a configured local deployment step. For Pages
preparation, use the individual native/package/engine commands in that guide
instead; `--dry-run` previews the pipeline without running it.

The player patcher, source replay and browser engine require neither NumPy nor
Pillow. Python 3.10+ supplies the native replay dependencies.

The existing patch format also documents game-derived literal bytes in patches
and base mappings ([details](../patcher.md#what-the-release-still-carries-that-is-not-ours)).
This workflow does **not** remove or certify those bytes. The owner must resolve
that publication boundary before uploading playable artifacts. Filename and
checksum validation cannot establish copyright provenance. An authored-source
page can be tested now; a copyright-free playable release is not proven here.

## Before the cut

Use `--quiet-machine` for a timed cut: pause other builds, emulator suites,
model conversions and release jobs before starting. The flag records that step;
it does not stop unrelated processes. Start with a new output directory and keep
all gates enabled:

```sh
ISOS=/path/to/digimon-world SOURCE_ISOS=/path/to/source-discs \
  python3 tools/release.py --keep-going --jobs 8 --base-jobs 4 --save-check-emu \
  --ending-card /path/to/private-before-final-fight.mcd --quiet-machine \
  --out build/releases/candidate
```

This runs the full local cut without tagging, publishing, pushing or deploying.
For an existing annotated release tag, give the tag as the positional argument.
The ending card must Continue immediately before the final fight on screen 225;
keep that fixture private. The ending gate plays the final battle and clear save,
checks that the ending's executable code matches the disc, then captures five
minutes of credits. It assists only battle HP. The journey and published-save
checks use independent emulator ports, starting at `--emu-port-base` (38410 by
default), and original 2 MB RAM. Inspect the resulting quiz and credits images.

Once the fresh native disc and heap checks pass, packaging overlaps the full
offline selftest and the emulator gates. Standalone replay and engine construction can continue once packaging succeeds,
even when an independent gate fails. Every required gate must pass before the
cut is complete or publication can proceed. Per-job logs and elapsed
times are retained under the cut directory. Packaging still runs its published-
save file check; `--save-check-emu` runs the emulator save check as a concurrent
required job. No gate is removed by this reordering.

`make-release --base-jobs` bounds the base reconstructions and the USA World 3
source derivation together. Results merge in the original base order. Each derive
gets a share of the available CPUs. The scheduler also reserves 8 GiB for the
controller and gates, allowing `--worker-memory-mib` (6144 by default) per worker
against Linux's available memory; on systems without that reading it uses one
worker. Worker process-tree peak RSS and phase times go to the private
`package-timing.json`, outside the player package. Binary deltas run in bounded
processes and merge in their original file/base order. Web-engine USA and Japan
recordings run in separate processes, at most two concurrently. They overlap the
three standalone player replays after packaging; the replays share the CPU budget
with those two recordings. Browser verification starts once packaging and engine
construction pass; every standalone replay pin remains required before cut
completion or publication.

Release caches live in `build/release-derive-cache`, separate from developer and
player caches. Retain that directory at the same absolute path between cuts, or
select a retained private location with `--derive-cache`; its locked staging paths
are part of incremental cache identities. Launcher/session metadata is removed
from the replay environment, while unknown build settings remain keyed. Source recording keys hash every supplied input file, directory
inventory, recipe, source-disc contents, environment and interpreter/runtime
sources. Each snapshot file is SHA-256 checked before any restoration. A changed recording
key can still reuse audited unchanged steps, including their original input traces;
cache bookkeeping is excluded from those traces. Regional steps use the existing audited derive cache in locked stable staging directories:
each cut starts from fresh inputs, checks recorded reads, absent probes and
directory listings, and verifies every restored artifact. Code and runtime inputs
are part of those keys. Unit code fingerprints exclude unused regression entry points;
any such helper actually imported by a builder is still keyed. Changed dependencies rebuild their consumers; conservative
code fingerprints can rebuild more than the minimum. Story archives also hash the supplied source trees, directory inventory and modes, and generated model archive before workers start; this covers helpers and data loaded before audit recording. Binary deltas have separate
keys for source bytes, target bytes, algorithm and native producer. Cache entries
are private and must never enter publication archives.

The isolated bundle verification initially runs from scratch with only the allowed
disc files. Output pins, standalone replays, browser verification and the literal
gate remain required. The script-buffer gate (`tools/script_buffers.py`, step `script-buffers`, also run on every standalone image) opens
the finished discs in `reconstructed/` and fails the cut if any DG.SCN entry exceeds the executable's MAP_SCRIPT_BUFFER or a MAPHEAD.SCN its
MAPHEAD_SCRIPT_BUFFER (an oversize script hangs the next screen change); the selftest repeats it on the build's own files of every language
(`script-buffers-built`, which runs with `DW_SELFTEST_DERIVE`). Recovery may reuse a completed gate only after checking its
input fingerprint and all recorded output hashes. `--no-derive-cache` disables recording, derive and delta caches;
`--base-jobs 1 --no-derive-cache` is available for focused debugging. Scheduler
and recorder tests compare sequential and parallel bytes on small inputs. The
full isolated gate compares every USA derived file with the canonical sequential
recording; reconstruction and standalone replays must match the native USA image
and every declared regional/source-variant output pin. Whole manifests include
measured times. Record cold timing during the real cut; validation uses one full
keep-going pass and verified resumes.

### Player updates: the disc cache and the update edges gate

The in-game updater (`docs/player.md`, `tools/update/make_update.py`) can only update a disc that has a path of `edge`
lines in `horizon-update.txt` to the new release's disc of the same key. Every tagged cut therefore:

- **keeps its 14 output discs** (`us de es eu fr it jp1`, each also `+dw3-us`) in the disc cache, step `release-discs`:
  `CACHE/<version>/<key>.bin` plus `discs.json` (each key's SHA-1, from the package manifest) and the cut's
  `horizon-update.txt` (replaced by the published one when `--publish` publishes). `CACHE` is `--release-discs`, else
  `$HORIZON_RELEASE_DISCS`, else `release-discs/cache` beside the main checkout. The discs are copied and checked, never
  hardlinked, so a later rewrite of the cut folder cannot change them.
- **reads the previous version's discs from there**: with no `--update-from`, a tagged cut uses
  `CACHE/<previous tag's version>/` and stops at once, before building, when any of its 14 discs is missing. Older cached
  versions whose discs have no path to the new disc get a direct edge too.
- **fails without every edge** (step `update-edges`, before `archive`, `complete` and publishing; also in
  `release_pages.py prepare --update OUT/update`, which copies the manifest and deltas into the prepared folder): for each
  of the 14 previous-version discs the manifest must lead to the new disc of the same key (an unchanged disc needs no
  edge), every edge of the previous manifest must still be there, each new disc needs its `current` line, `latest` must be
  the new version and the four `player` lines must exist (checked against `--player-assets` when given). The failure
  lists every `missing update edge: <previous version> <key> (<sha1>)`. Discs of older versions without a path are
  warnings only. `--allow-missing-update-edges` (release.py and `release_pages.py prepare`) is the only way past it and
  is recorded with the missing list in `update-edges.json`.

When the previous version's discs are missing (a new machine, a lost cache), rebuild them from that release's
`horizon-package.tar.gz`: `python3 -I dwpatch.py apply BASE.bin --source-disc dcb=... --source-disc dw2=...
--source-disc dw2003=... -o OUT/<key>` for each base, with the World 2003 disc for `<base>` and the World 3 USA disc for
`<base>+dw3-us`; name the images `<key>.bin` and run
`python3 tools/update/release_discs.py store X.Y.Z DIR PACKAGE/manifest.json --manifest horizon-update.txt` with the
release's published manifest. `release_discs.py check-cache X.Y.Z` and `release_discs.py gate MANIFEST
PACKAGE/manifest.json` run the same checks by hand.

Play the disc once: `tools/dev/playtest/journey.py DISC.cue OUTDIR` from a new game to a reload. The checks that need no
emulator cannot see a story that is missing from a disc: a new game hung on main for a day with every gate green.

## Recovering a failed cut

Start real cuts with `--keep-going`. The driver records explicit dependencies in
`recovery/plan.json`, runs independent steps after a failure and marks consumers
of failed inputs as **blocked by** the failed step. Packaging records its own
bundle, isolated verification, encoding, base reconstruction and source-variant
checkpoints in `package-state/`. Nothing is published automatically.

At the end, `failures.json` and `failures.txt` list every failed or blocked driver
step and the individual packaging/selftest failures, including commands, logs and
exit codes. Packaging also retains its detailed list in
`package-state/failures.json`; `selftest-steps.jsonl` records every offline check. Each worker has a separate log; completed
round reports and copies of their logs remain under `rounds/`. A failed round
exits nonzero even when its independent work succeeded.

Fix all reported failures, run focused tests and commit the fixes in the same
worktree. Then resume the **same output directory**:

```sh
python3 tools/release.py --resume --out build/releases/candidate
```

Resume restores the original gate options, including the ending-card fixture and
published-save emulator check. It refuses to remove required browser/full-cut
gates or change the tag. On an untagged validation cut, the initial game version
stays fixed while each round records its actual source commit. A tagged release
still requires its exact clean tagged checkout; update the release tag through
the normal release procedure when a committed fix changes that checkout.

Each step fingerprints its source/data/configuration inputs, environment, runtime
and relevant phase code. Native version stamping stays in the compiler environment;
asset recording keys its executable facts and source inputs. Encoder keys exclude
observed timing fields. Conservative tool inventories can invalidate several
consumers after a tool-source edit. Successful completion markers contain SHA-256 hashes of
all declared outputs and structured cached results. Resume rehashes them before
reuse; missing, modified or partial outputs rerun their step. Failed, blocked and
changed steps rerun, while unchanged verified successes are retained. The final
completion gate rechecks every output and checks that inputs did not change during
the round. Keep the worktree, private inputs, output directory and recovery state
in place. `prepared-decomp/` is the immutable patched input tree; native compilation
owns the separate `decomp/` tree, including its generated headers, assembly and
objects. The selftest uses that native tree and its own `selftest/` output folder.
A release selftest with skipped checks fails. Do not build manually inside the
prepared tree, hand-copy partial artifacts or delete markers to force success.
Only one round may use an output directory at a time.

Story graph recording currently runs serially on its canonical working tree.
The unproven parallel story batches are disabled. Existing bounded independent
workers remain enabled. Validation separates correctness from performance: use
focused sequential/parallel byte comparisons and a full keep-going pass with
verified resumes; measure the true cold duration during the next real cut.

## Engine source

`--publish` also publishes the engine as readers see it: after the GitHub release it rebuilds the branch `horizon`
from the tag's patch series and pushes it with the tag `horizon-vX.Y.Z` to the decompilation fork (`dw_decomp` of
`--remote`'s owner, or `--engine-remote URL`). A release is not finished until that step passed. By hand, for a release
whose step failed, from a checkout of its tag:

```sh
tools/engine_tree.sh build
DW1H_PUBLISH=1 tools/engine_tree.sh push vX.Y.Z FORK_URL
```

The branch is generated: each build dates every commit now and replaces the published branch. It holds text only:
`tools/patch_series.py check` rejects a patch that carries a binary or a Python cache file. Add the release's row to
[compatibility.md](../mods/compatibility.md).

## Changelog

Before tagging, commit the release's entry in `web/content/changelog.json` as the
last change. An AI session reads what changed since the previous tag, writes
bullets for players and translates them into all ten page languages. Use
`tools/changelog_sources.sh PREVIOUS_TAG` to print PR titles and bodies, commits
without a PR and the diff stat; without an argument it uses the newest `v*` tag.
The helper reads Git and GitHub only, writes to stdout and needs no discs.

Use plain names, with no history labels, story spoilers, patch numbers, internal
names or names of people. Include one `upgrade` line in every language saying
whether saves from the previous version work and whether the required discs
changed. Empty New, Changed or Fixed groups are fine.

Both preparation and assembly require the tag's version in the changelog. The
English entry supplies the GitHub release notes. On a tag push or manual dispatch,
assembly reads `web/content/changelog.json` from the checked-out tag. The later
page copy reads that file from the workflow commit (main for a page-only dispatch,
the tag for a dispatch from that tag). The page hides entries newer than the
engine's `release_tag`; previews without that metadata show all entries.

For Discord #updates, share `https://dw1horizon.com/#changelog-X.Y.Z`
(no `v` in the fragment), for example
`https://dw1horizon.com/#changelog-0.0.6`. The page opens that version and scrolls
its heading into view, including when the fragment changes on an already open
page. Other entries keep their current/default state. Each version's `#` link
copies its full URL; if clipboard access is unavailable, it still works as a
normal link with the browser's copy-link menu.

All ten page languages use this same URL: English (`en`), Spanish (`es`),
Brazilian Portuguese (`pt-br`), French (`fr`), German (`de`), Italian (`it`),
Japanese (`ja`), Catalan (`ca`), Simplified Chinese (`zh-hans`) and Indonesian (`id`). There are no
language paths or query parameters: the page uses the saved language choice,
then the browser's languages, then English. The shared URL does not force the
recipient's language. Unavailable versions leave the page's default entries alone.

## Stage the verified artifacts, then publish

Before the final release commit and local gates, freeze the reviewed wiki working
copy for the new tag (substitute the version being cut):

```sh
python3 tools/wiki/articles.py freeze v0.0.8
git add web/wiki/articles/released/v0.0.8
git commit -m 'Freeze wiki articles for v0.0.8'
```

Run the release gates against the resulting commit, then tag it. The release
tools consume an existing tag; they do not create tags or modify their sources.
See [wiki release model](../wiki.md#release-model-and-routes).

After the local gates and publication review pass, start with a clean checkout
(including no untracked report), and an owner-created annotated tag on HEAD:

```sh
git tag -a v0.0.1 -m 'Digimon World Horizon 0.0.1'
python3 tools/release_pages.py prepare v0.0.1 \
  --package /absolute/path/to/package --engine /absolute/path/to/engine \
  --out build/pages-upload
```

Preparation reads only those artifact directories, never discs. It writes
`horizon-package.tar.gz` (unpacks directly to the player package files),
`horizon-engine.tar.gz` (current.json and one engine folder), and
`horizon-checksums.json` (SHA-256 of every payload file), plus `horizon-media.tar.gz`
(the showcase clips: a flat archive of `.mp4` and `.jpg`) and
`horizon-maps.tar.gz` (the map gallery: flat `map-NN.png` and `.jpg`). Create a **draft** Release
for this tag in the new public repo and attach these three files. For example,
using GitHub CLI from that repo:

```sh
gh release create v0.0.1 --draft --target "$(git rev-parse HEAD)" \
  --title 'Digimon World Horizon 0.0.1' --notes 'Prepared; awaiting CI validation.'
gh release upload v0.0.1 build/pages-upload/horizon-package.tar.gz \
  build/pages-upload/horizon-engine.tar.gz build/pages-upload/horizon-checksums.json \
  horizon-media.tar.gz horizon-maps.tar.gz
git push origin refs/tags/v0.0.1
```

Keep the tag annotated: if GitHub already created a lightweight remote tag,
resolve that before publication. Alternatively push the annotated tag first,
stage the draft assets, then manually dispatch the failed workflow with that tag.
The workflow does not push, create or replace tags. Missing assets, lightweight
tags and identity mismatches fail before any deployment. Existing published
assets support a deployment retry. Avoid manually dispatching an old tag unless
an intentional rollback is wanted. Serialized runs prevent simultaneous deploys;
they do not enforce semantic version ordering.

CI downloads only the five named assets, validates them without executing their
code, regenerates `data/discs.json`, and copies tracked page assets. Developer
clips, tests, engine build tools and ignored files are excluded. The showcase
clips come from `horizon-media.tar.gz`. The engine's
embedded manifest must match the package byte for byte. The built site preserves
`web/CNAME` and includes `.nojekyll`. Pyodide, plan and packs are served from the
same origin; browser code never needs to fetch GitHub Release assets across CORS.
The engine archive remains attached for reproducibility and deployment retries.
CI replaces the draft title/notes with the version, date and commit, after Pages
succeeds. A failed final publication step can be retried by manual dispatch.

**Only the latest engine is served.** Immutable `engine/<hash>/` paths keep the
service worker cache valid. A cached old page can lose access to uncached old
packs after a deployment; reload before building if a release changes. Historical
engine archives remain on their Releases, not on Pages. The site builder limits
the site to 900 MiB and each file to less than 100 MiB. No COOP/COEP headers are
required by the current worker/OPFS implementation.

## Online battles server

Two release steps keep online fights working, described in `server/online/DEPLOY.md` ("At each release"):
`tools/release.py` checks, after the disc build, that the referee package installed on the server was made from this
release's battle code (`tools/online/check_deploy.py`; with `--publish` a mismatch stops the cut, and
`--skip-online-check` overrides). After publishing, `--publish` updates the online server itself when it runs on this
machine (`ONLINE_STATUS_URL` is a loopback address that answers; `tools/release_online.py`): it builds the build's
package (`build/NAME-online`, `tools/online/make_kits.py`) if the build left none, then, with the health monitor's
maintenance file held, runs `online-server -install`, drops `-allow-dev` from the unit, writes the version to
`~/online/min-version`, restarts `online-battles` and requires `check_deploy.py --url ... --version X.Y.Z` to pass.
On a failure it restores `~/online/referee.previous`, the unit and the minimum, and prints what is left by hand (the
cut then ends FAILED although the release is published). `--skip-online-install` opts out, and a server that is not
local gets the steps printed only. Paths follow `ONLINE_HOME` (default `~/online`), `ONLINE_UNIT`, `ONLINE_SERVICE`
and `ONLINE_MAINTENANCE`. Only the plain driver does this; `--keep-going`/`--resume` cuts do not run the online steps.

## The desktop apps

Pushing the tag also runs `.github/workflows/desktop.yml`: it builds Horizon Patcher for Windows and macOS from the
tag's source, self-tests both (no discs), and its `attach` job uploads `Horizon-Patcher-Windows.zip` and
`Horizon-Patcher-macOS.zip` to the tag's release, the draft staged above (it waits up to ten minutes for it). It
does not publish the release or touch Pages; `release.yml` does that and does not wait for the apps. If the apps
come later or fail, run "Desktop patchers" by hand with the tag: it rebuilds and replaces both zips. The apps take
the latest release's package themselves, so an older app keeps working with newer releases as long as their
patcher keeps `GUI_API = 1` ([the patcher guide](../patcher.md#the-desktop-app)).

## Code signing

Unsigned apps open only after a warning (Windows SmartScreen, macOS Gatekeeper); the players' README says how to
get past it. Signing removes the warning and nothing else changes.

**macOS (Developer ID, outside the App Store).** The macOS job signs every binary of the app with the hardened
runtime and a secure timestamp (PyInstaller, inside out, then the bundle), with only the entitlement in
`tools/patcher/app/entitlements.plist`, sends it to Apple's notary service (`xcrun notarytool submit --wait`),
staples the ticket to the app (`xcrun stapler staple`) and zips the stapled app with `ditto -c -k --keepParent`. It
does this when these repository secrets exist and the run is not a pull request; without them it builds the app
unsigned and says so in a warning:

| Secret | What |
|---|---|
| `MACOS_CERT_P12` | the Developer ID Application certificate with its private key, a `.p12` file, base64 |
| `MACOS_CERT_PASSWORD` | the `.p12` file's password |
| `ASC_KEY_ID`, `ASC_ISSUER_ID`, `ASC_KEY_P8` | an App Store Connect API key for notarytool: its key ID, the issuer ID, the `.p8` file's text |

Making them, once (no Mac needed; OpenSSL on Linux does the key and the certificate request):

1. The private key and the certificate signing request:

   ```sh
   openssl genrsa -out developer-id.key 2048
   openssl req -new -key developer-id.key -out developer-id.csr -subj "/emailAddress=YOUR_APPLE_ID_EMAIL/CN=YOUR NAME"
   ```

   Keep `developer-id.key` private (not in any repository).
2. At [developer.apple.com](https://developer.apple.com/account/resources/certificates/add) > Certificates > **+**,
   choose **Developer ID Application** (the Account Holder must do this; choose the G2 Sub-CA if asked), upload
   `developer-id.csr` and download `developer_id.cer`.
3. The `.p12` with the certificate, its private key and Apple's intermediate certificate (so the CI keychain can
   build the chain). `-legacy` makes the older encryption macOS's `security import` reads (OpenSSL 3's default can
   be refused):

   ```sh
   curl -sO https://www.apple.com/certificateauthority/DeveloperIDG2CA.cer
   openssl x509 -inform der -in developer_id.cer -out developer_id.pem
   openssl x509 -inform der -in DeveloperIDG2CA.cer -out DeveloperIDG2CA.pem
   openssl pkcs12 -export -legacy -inkey developer-id.key -in developer_id.pem -certfile DeveloperIDG2CA.pem \
       -name "Developer ID Application" -out developer-id.p12          # asks for the .p12 password
   base64 -w0 developer-id.p12 > developer-id.p12.b64                    # macOS: base64 -i developer-id.p12
   ```

   (With OpenSSL 1.1, leave out `-legacy`.)
4. The API key: [App Store Connect](https://appstoreconnect.apple.com/access/integrations/api) > Users and Access >
   Integrations > App Store Connect API > **+**, a name, access **Developer**. Download the `.p8` (only once) and note
   the Key ID and the Issuer ID shown above the list.
5. The secrets: GitHub > the repository > Settings > Secrets and variables > Actions > **New repository secret**,
   or with GitHub CLI:

   ```sh
   gh secret set MACOS_CERT_P12 < developer-id.p12.b64
   gh secret set MACOS_CERT_PASSWORD                    # type the .p12 password
   gh secret set ASC_KEY_ID --body KEYID
   gh secret set ASC_ISSUER_ID --body ISSUER-UUID
   gh secret set ASC_KEY_P8 < AuthKey_KEYID.p8
   ```

   Then delete the local copies you do not need. The certificate lasts five years; renewing it means steps 1 to 3
   and `MACOS_CERT_P12`/`MACOS_CERT_PASSWORD` again.

Check a signed build with "Desktop patchers" run by hand (no tag): the log shows `codesign --verify`, the notary
status `Accepted` and `spctl` saying `source=Notarized Developer ID`.

**Windows.** The Windows exe carries version information (product "Digimon World: Horizon Patcher", the release's
version as file and product version, company and description: `tools/patcher/app/build.py`) and is built from the
tag's source in GitHub Actions, the unsigned zip kept as the workflow artifact `Horizon-Patcher-Windows`. That is
what [SignPath Foundation](https://signpath.org/)'s free signing for open-source projects asks for; the project's
[code signing policy](../code-signing-policy.md) is drafted. SignPath signs only projects whose app was already
released unsigned, so the first releases ship it unsigned. Once the project is accepted, the commented
`signpath/github-action-submit-signing-request` step in `desktop.yml` is filled in (with the token SignPath gives as a
repository secret) and the release takes the signed zip; the attribution SignPath requires then goes into the
policy and the README, worded as SignPath's terms give it.

## Owner setup, once

1. Publish the reviewed snapshot as a new root with the approved pseudonym and
   empty author/committer email. Audit tags, refs and nested histories separately;
   do not expose private ancestry. Set the actual repository URL in the build guide.
   In Settings → Pages choose **GitHub Actions**. Allow the `github-pages`
   environment to deploy the release tags as well as manual runs; review any
   environment protection rules. The workflow uses the repository's
   `GITHUB_TOKEN`: contents read for assembly, Pages/OIDC write for deployment,
   contents write only for final Release publication. No personal token or discs.
2. In Settings → Pages set the custom domain to `dw1horizon.com`. The checked-in
   CNAME alone does not configure a custom domain for Actions deployments.
3. At your DNS provider, configure four `A` records for `@`:
   `185.199.108.153`, `185.199.109.153`, `185.199.110.153`, `185.199.111.153`.
   Remove conflicting old apex/IPv6 records. If desired, point `www` with a CNAME
   to `<owner>.github.io` (no repository path). An apex cannot use that ordinary
   CNAME; use the four A records above. DNS changes belong to the owner.
4. Wait for GitHub's DNS check and certificate provisioning, then enable
   **Enforce HTTPS**. Verify https://dw1horizon.com/ and `engine/current.json`.

See GitHub's [custom workflow documentation](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages)
and [custom domain records](https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/managing-a-custom-domain-for-your-github-pages-site).

## Page-only changes

The page comes from the commit running the workflow; the engine, package and disc metadata
always come from the tag. To publish a page change without a new release, merge it to `main`
and run the workflow from `main` with the current tag. The run refuses a commit whose `web/content/changelog.json` has no entry for that tag (a page-only run from a `main` older than the changelog entry once removed it from the live page and broke its `#changelog-X.Y.Z` links). The run regenerates release notes
from the tag's English changelog entry. v0.0.1 predates this: a run on that tag still writes
the old text, so restore its notes afterwards (`gh release edit TAG --notes-file ...`). The Pages check does not cover
the clips or the box art: the clips are release assets and the browser fetches the box art from
libretro-thumbnails.
