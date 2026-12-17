#!/usr/bin/env bash
# Offline self-test of the toolchain: no emulator, about a minute.
# Checks that every tool still reproduces the original files byte for byte
# and that every DWS example compiles. The checks that read your disc's files
# need extracted/ (tools/extract.sh) and are skipped without it; the checks
# that need the decompilation (decomp/, a prepared submodule) likewise.
#   tools/selftest.sh
set -u
cd "$(dirname "$0")/.."
PY=python3; [ -x .venv/bin/python ] && PY=.venv/bin/python
OUT=${DW_SELFTEST_OUT:-build/selftest}; mkdir -p "$OUT"
REPORT=${DW_SELFTEST_REPORT:-}
report_errors=0
if [ -n "$REPORT" ]; then mkdir -p "$(dirname "$REPORT")"; : >"$REPORT"; fi
PATCHED=${DW_SELFTEST_DECOMP:-build/decomp-dev}
pass=0; fail=0; skip=0
DISC=0; [ -f extracted/SLUS_010.32 ] && DISC=1
DECOMP=0; [ -f decomp/config/us/symbols.txt ] && DECOMP=1
report_step() {  # STATUS NAME LOG EXIT SECONDS ERROR [COMMAND...]
    [ -n "$REPORT" ] || return 0
    if ! "$PY" - "$REPORT" "$@" <<'SELFTEST_REPORT_PY'
import json, sys
from pathlib import Path
report,status,name,log,code,seconds,error=sys.argv[1:8]
row=dict(name=name,status=status,log=str(Path(log).resolve()) if log else None,
         exit=int(code) if code else None,seconds=int(seconds),command=sys.argv[8:])
if error:row['error']=error
if status=='blocked':row['blocked_by']=[error]
with open(report,'a') as stream:stream.write(json.dumps(row)+'\n')
SELFTEST_REPORT_PY
    then report_errors=$((report_errors + 1)); fi
}
skip() {  # skip NAME WHY
    printf '  skip  %s (%s)\n' "$1" "$2"; skip=$((skip + 1))
    report_step blocked "$1" "" "" 0 "$2"
}
disc() {  # disc NAME CMD...: run only with extracted/
    if [ "$DISC" = 1 ]; then run "$@"; else skip "$1" "needs extracted/"; fi
}
both() {  # both NAME CMD...: run only with extracted/ and the decompilation's symbols (git submodule update --init)
    if [ "$DISC" = 1 ] && [ "$DECOMP" = 1 ]; then run "$@"; else skip "$1" "needs extracted/ and decomp/"; fi
}
run() {   # run NAME CMD...
    local name=$1; shift
    local started=$SECONDS code=0
    if "$@" >"$OUT/$name.log" 2>&1; then
        printf '  ok    %s\n' "$name"; pass=$((pass + 1))
    else
        code=$?
        printf '  FAIL  %s (see %s)\n' "$name" "$OUT/$name.log"; fail=$((fail + 1))
    fi
    if [ "$code" -eq 0 ]; then
        report_step ok "$name" "$OUT/$name.log" "$code" "$((SECONDS - started))" "" "$@"
    else
        report_step failed "$name" "$OUT/$name.log" "$code" "$((SECONDS - started))" "selftest check failed" "$@"
    fi
}
echo "toolchain self-test"
run story-imports "$PY" -m unittest tools.test_dws_imports
if [ "$DISC" = 1 ] && [ ! -f text/us/dialogue.json ]; then
    run original-text-bank "$PY" -c 'from pathlib import Path; from tools.dws import textx; Path("text/us").mkdir(parents=True, exist_ok=True); textx.write_bank(textx.extract(), "text/us/dialogue.json")'
fi
disc scnasm-roundtrip  $PY tools/dws/bytecode/__main__.py check extracted/SCN/DG.SCN extracted/SCN/MAPHEAD.SCN
disc dwmap-roundtrip   $PY tools/dwmap.py roundtrip
disc mmd-roundtrip     $PY tools/mmd.py roundtrip
disc mmd-anim-roundtrip $PY tools/mmd.py anim-roundtrip
disc sound-roundtrip   $PY tools/sound.py roundtrip
disc sound-spu-budget  $PY tools/sound.py spu-budget
DERIVED=${DW_SELFTEST_DERIVE:-build/wtif}
if [ -f "$DERIVED/DIGI.DAT" ] && [ -d "$DERIVED/species" ]; then
    run species-archive "$PY" tools/dev/check_species_archive.py "$DERIVED"
    disc record-original-deltas "$PY" tools/audit_recordoriginals.py --from "$DERIVED" --check --out "$OUT/record-original-deltas.json"
else
    skip species-archive "needs the everything build (DW_SELFTEST_DERIVE)"
fi
if [ -f "$DERIVED.bin" ] && [ -f "$DERIVED/exe/SLUS_010.32.elf.map" ] && [ "$DISC" = 1 ]; then
    run npc-originals "$PY" tools/npc_originals.py "$DERIVED"
else
    skip npc-originals "needs a built disc image and extracted/ (DW_SELFTEST_DERIVE)"
fi
run npc-originals-tests "$PY" -W ignore tools/test_npc_originals.py
run battle-audit      $PY -W ignore tools/test_battle_audit.py
run patch-series      $PY tools/patch_series.py check                     # mods/patches/series, the patch files and index.md agree
# executable code that runs before an overlay is read reaches nothing in it (v0.0.13's two-wild battle freeze), and
# the training overlays reach no other overlay (v0.0.13's training freeze after loading a save)
run overlay-residency-tests $PY -m unittest tools.test_overlay_residency
if [ -f "$PATCHED/build/us/psx/gcc/SLUS_010.32.elf" ]; then
    run overlay-residency $PY tools/overlay_residency_check.py "$PATCHED/build/us/psx/gcc/SLUS_010.32.elf"
else
    skip overlay-residency "needs a linked executable ($PATCHED)"
fi
run caption-translations $PY -m tools.localize.captions
run caption-translation-tests $PY -m unittest tools.test_caption_translations
run technique-timing-tests $PY -m unittest tools.test_technique_timing
run buster-dive-tests $PY -m unittest tools.test_buster_dive
run finisher-balance-tests $PY -m unittest tools.test_finisher_balance
run unique-finisher-tests $PY -m unittest tools.test_unique_finishers
run patch-series-tests $PY tools/test_patch_series.py
run map-script-max-tests $PY -m unittest tools.test_map_script_max   # the tools' DG.SCN entry limit is the executable's
run script-buffers-tests $PY -m unittest tools.test_script_buffers   # the audit fails an oversize DG.SCN/MAPHEAD, passes a fitting one
# the finished build's own DG.SCN / MAPHEAD.SCN of every language (a derived build, as in the release selftest)
if [ -n "${DW_SELFTEST_DERIVE:-}" ] && [ -f "${DW_SELFTEST_DERIVE}/derived/exe-facts.json" ]; then
    run script-buffers-built $PY tools/script_buffers.py "$DW_SELFTEST_DERIVE" --maphead-max "$($PY -c 'import json,sys;print(json.load(open(sys.argv[1])).get("maphead_script_max") or 0x6800)' "$DW_SELFTEST_DERIVE/derived/exe-facts.json")"
else
    skip script-buffers-built "needs a derived build (DW_SELFTEST_DERIVE)"
fi
run update-edges-tests $PY -m unittest tools.update.test_release_discs tools.update.test_make_update   # disc cache + update edges gate
run lang-slot-verify-tests $PY tools/test_lang_slot_verify.py
if [ -f "$PATCHED/src/main/main_menu.c" ]; then
    run training-bonus-host $PY tools/dev/playtest/training_bonus_host.py "$PATCHED"
    run save-capacity $PY tools/dev/saves/capacity.py "$PATCHED"
    run save-inline $PY tools/dev/saves/inline.py "$PATCHED"
    run dirt-pile-collision $PY tools/dev/playtest/dirt_pile_collision.py "$PATCHED"
    run tamer-step-out-host $PY tools/dev/playtest/tamer_step_out_host.py "$PATCHED"
    run tamer-grace-host $PY tools/dev/playtest/tamer_grace_host.py "$PATCHED"
    run drop-reach-host $PY tools/dev/playtest/drop_reach_host.py "$PATCHED"
else
    skip save-capacity "needs prepared patched decompilation"
fi
if [ -d decomp/src ]; then
    run patch-series-apply $PY tools/patch_series.py check --apply          # the whole series applies to the pinned decomp
else
    skip patch-series-apply "needs decomp/ (git submodule update --init decomp)"
fi
if [ -f "$PATCHED/src/main/evolution.c" ]; then
    run evolution-selection-host $PY tools/dev/playtest/evolution_selection_host.py "$PATCHED"
else
    skip evolution-selection-host "needs prepared patched decompilation"
fi
run walk-rookie       $PY tools/walk_rookie.py --check mods/patches/WALK-AS-ROOKIE-in-the-field-a-partner-past-Rookie-is.patch  # WALK AS ROOKIE's table = the evolution tree
if [ -f "$PATCHED/src/main/model.c" ]; then
    run walk-rookie-line-host $PY tools/dev/playtest/walk_rookie_line_host.py "$PATCHED"  # the Rookie of the partner's own line first
else
    skip walk-rookie-line-host "needs prepared patched decompilation"
fi
run species-format    $PY tools/species.py fmt --check                      # content/species in the canonical layout (docs/mods/species.md)
run species-lint      $PY tools/species.py lint --quiet                     # what the game cannot handle (docs/mods/species.md)
if [ -d "$DERIVED/species" ]; then
    run species-lint-tests env SPECIES_TEST_CONTENT="$DERIVED/species" "$PY" tools/test_species.py
else
    skip species-lint-tests "needs generated species (DW_SELFTEST_DERIVE)"
fi
run species-off       $PY -W ignore tools/test_species_off.py              # JSON-only level, stats and path overrides
run native-map-collision $PY tools/test_map_collision_edits.py
run fi-info-clock     $PY tools/test_fi_info.py
disc care-bubble-art $PY -m unittest tools.test_care_bubble_art tools.test_care_badge
disc battle-icon-art $PY -m unittest tools.test_battle_icon_art
disc item-icon-art $PY -m unittest tools.test_item_icon_art
if [ -f "$PATCHED/src/main/mod_feed.c" ]; then
    run buff-caps-host $PY tools/dev/playtest/buff_caps_host.py "$PATCHED"
    if grep -q modCapGain "$PATCHED/src/main/item.c"; then
        run mega-ceiling-host $PY tools/dev/playtest/mega_ceiling_host.py "$PATCHED"
    fi
    run merit-cards-host $PY tools/dev/playtest/merit_cards_host.py "$PATCHED"
    run cards-host $PY tools/dev/playtest/cards_host.py "$PATCHED"
    run cards-content $PY -m unittest tools.test_cards
    run care-badge-host $PY tools/dev/playtest/care_badge_host.py "$PATCHED"
    run hpmp-care-host $PY tools/dev/playtest/hpmp_care_host.py "$PATCHED"
    run quick-care-host $PY tools/dev/playtest/quick_care_host.py "$PATCHED"
    run care-menu-read-host $PY tools/dev/playtest/care_menu_read_host.py "$PATCHED"
    run player-menu-read-host $PY tools/dev/playtest/player_menu_read_host.py "$PATCHED"
else
    skip care-badge-host "needs a prepared developer tree"
    skip hpmp-care-host "needs a prepared developer tree"
    skip quick-care-host "needs a prepared developer tree"
    skip care-menu-read-host "needs a prepared developer tree"
    skip player-menu-read-host "needs a prepared developer tree"
fi
run systemw-label-tests $PY -m unittest tools.test_systemw
disc evolution-tree   $PY tools/test_evo_tree.py --practical
disc evolution-tree-guard $PY -W ignore::ResourceWarning tools/test_evo_tree_guard.py
run starter-quiz      $PY tools/starter_quiz.py
run starter-quiz-tests $PY tools/test_starter_quiz.py
run language-picker-tests $PY -m unittest tools.test_language_picker
run localization-audit $PY -m tools.localize.check --json "$OUT/localization-audit.json"
run localization-tests $PY -W ignore::ResourceWarning -m unittest tools.test_localize_check
run chinese-authoring-tests $PY -m unittest tools.test_chinese
run world-gates $PY tools/world_audit.py
run world-gates-tests $PY -W ignore tools/test_world_audit.py
run city-residents $PY -W ignore::ResourceWarning -m unittest tools.test_city_residents tools.test_city_recruitment
run recruit-screen-tests $PY -W ignore::ResourceWarning -m unittest tools.test_recruit_screens
if [ -f "$DERIVED/DIGI.DAT" ]; then
    run city-compiled $PY -m tools.city_residents $(find "$DERIVED" -name DG.SCN -o -name MAPHEAD.SCN)
else
    skip city-compiled "needs compiled stories (DW_SELFTEST_DERIVE)"
fi
run flat-sprites      $PY -W ignore::ResourceWarning tools/test_flatsprite.py   # the pictures flattened Digimon turn into (tools/flatsprite.py)
if [ -f "$DERIVED/DIGI.DAT" ] && [ -f "$DERIVED/ALLTIM.TIM" ]; then
    run flat-sprites-built $PY tools/species.py --content "$DERIVED/species" flat-audit "$DERIVED/DIGI.DAT" "$DERIVED/ALLTIM.TIM"
else
    skip flat-sprites-built "needs a generated build (DW_SELFTEST_DERIVE)"
fi
run heap-tables       $PY tools/test_heap_tables.py                      # compact sector/size records remain lossless
run effect-targets    $PY -m unittest tools.test_effect_targets          # Nightmare Syndromer excludes its caster, Deadly Bomb is aimed
run npc-footprints   $PY tools/test_reach_policies.py
run npc-routes       $PY tools/check_npc_routes.py                     # every authored new-screen visibility state
run npc-route-mutations $PY tools/test_npc_routes.py
run entry-overlap     $PY tools/check_entry_overlap.py                  # no arrival starts the Tamer inside a body with no way out
run entry-overlap-test $PY tools/test_check_entry_overlap.py
run pickup-reach      $PY tools/maps/check_pickups.py --authored         # every item and chest of a new screen within comfortable reach
if [ -d "${DERIVED}-maps/screens" ]; then
    run npc-routes-built $PY tools/check_npc_routes.py --maps "${DERIVED}-maps/screens"
    run pickup-reach-built $PY tools/maps/check_pickups.py --screens "${DERIVED}-maps/screens"
fi
run npc-staging       $PY tools/test_npc_staging.py                     # actual model routes and transient allocation peaks
run web-i18n node web/test/i18n.mjs
run web-changelog node web/test/changelog.mjs
run release-pages $PY tools/release_pages_test.py
run online-deploy-check $PY tools/online/check_deploy_test.py
run release-online $PY tools/test_release_online.py                   # the local online server update after a publish: order and restore
run release-version   $PY tools/test_version.py
run derive-sum        $PY tools/test_pysum.py                             # tools/derive's sum() is CPython 3.12's, bit for bit
run derive-units      $PY tools/test_derive_units.py                      # a unit that fails stops the step at once, no worker left (fork, spawn)
run patcher-release $PY -m unittest tools.test_patcher_release_selection
run model-variants  $PY tools/test_model_variants.py                     # World 3 USA: the edit carry, its records, the pin keys
run variant-reuse   $PY tools/test_variant_reuse.py                      # make-release reuses the USA World 3 run only when provably the same
run patcher-publication $PY -m unittest tools.test_patcher_codecopy tools.test_patcher_datacopy tools.test_patcher_buffers tools.test_patcher_headermeta tools.test_patcher_literals tools.test_literal_gate tools.test_delta_audit tools.test_changed_build_proof
run build-cache       $PY -m unittest tools.test_build_cache tools.test_compiler_cache tools.test_derive_cache tools.test_native_build
run patcher-bundle    $PY tools/test_patchbundle.py                       # eager imports survive the recorded release bundle
both balance-original  $PY tools/balance.py verify --exe-dir extracted        # species.py extract -> encode == the disc's tables (27)
both balance-check     $PY tools/balance.py check --exe-dir extracted
run balance-map-outputs $PY -m unittest tools.test_balance_maps
run ground-pickup-ids $PY tools/test_ground_items.py
run efe-smooth        $PY tools/test_efe_smooth.py                       # smooth battle effects: the draw table against the handlers, the blend on the host
run vending-audit     $PY tools/test_vending_audit.py
run economy-audit     $PY tools/economy_audit.py                            # no repeatable conversion turns bits into more bits
if [ -f "$DERIVED/exe/SLUS_010.32.elf" ]; then
    run balance-int $PY tools/balance.py verify --exe-dir "$DERIVED/exe"
elif [ -f build/decomp-int/build/us/psx/gcc/SLUS_010.32.elf ]; then
    run balance-int $PY tools/balance.py verify
else
    skip balance-int "needs a balanced executable (DW_SELFTEST_DERIVE)"
fi
run evolution-chart-tests $PY tools/test_evo_chart.py
if [ -f "$DERIVED/DIGI.DAT" ] && [ -f "$DERIVED/exe/SLUS_010.32.elf" ] && [ "$DISC" = 1 ]; then
    run evolution-chart $PY tools/evo_chart.py "$DERIVED/DIGI.DAT" "$DERIVED/exe"   # every evolution route has its chart boxes
else
    skip evolution-chart "needs a built DIGI.DAT and executable (DW_SELFTEST_DERIVE)"
fi
disc dwtables          sh -c 'rm -rf "$2/tables" && "$1" tools/dwtables.py extracted/SLUS_010.32 "$2/tables" >/dev/null && for f in "$2"/tables/*.csv; do [ -f "docs/data/$(basename "$f")" ] || continue; cmp -s "$f" "docs/data/$(basename "$f")" || { echo "differs: $f"; exit 1; }; done' sh "$PY" "$OUT"
# Original-executable fixtures use the recorded original heap, independent of a local mod build.
# Current-image heap validation remains in the archive-backed image build checks.
disc dws-tests         env DW_HEAP_MAP=/dev/null $PY -W ignore tools/test_dws.py
disc dws-safety        $PY -W ignore tools/test_dws_safety.py
run dws-walk-targets  $PY -W ignore tools/test_dws_walk_targets.py
run dws-authored      $PY -W ignore tools/test_dws_authored.py
run island-story      $PY -W ignore -m unittest discover -s story/mods/what-the-island-forgot/test
for d in tools/dws/examples/*.dws; do
    n=$(basename "$d" .dws)
    exe=original; case $n in expanded-*) exe=story-state;; esac       # the engine tier 2 examples
    heap_map_arg=(); [ "$exe" != original ] || heap_map_arg=(env DW_HEAP_MAP=/dev/null)
    disc "dws-$n" "${heap_map_arg[@]}" $PY tools/dws.py check "$d" --build --exe $exe -o "$OUT/dws-$n.SCN"
done
run dws-fmt           $PY tools/dws.py fmt --check tools/dws/examples/*.dws tools/dws/examples/lib/*.dws
run dws-doctor        $PY tools/dws.py doctor
disc dws-types         $PY tools/dws.py types --check                     # typings/dw (the story language's stubs) is current
run python-compiles   sh -c "$PY -m py_compile tools/*.py tools/dws/*.py tools/dev/playtest/*.py content/models/*/*.py content/models/*/*/*.py"
disc dws-roundtrip     $PY tools/dws.py roundtrip
disc dws-readable      $PY tools/dws.py decompile-all --readable -o "$OUT/readable" --scripts 2,22,178,184
disc story-base-committed $PY tools/dws.py story-base --reproduce       # original generation + reviewed authored edits; both sides pinned
# story/base -> DG.SCN, MAPHEAD.SCN as the release ships it (text ours, mod executable). Only a derived build can: s212's
# Horizon edits need the wide register of its executable
if [ -n "${DW_SELFTEST_DERIVE:-}" ] && [ -f "$DERIVED/derived/exe-facts.json" ]; then
    disc story-build env DWS_RELAYOUT=1 SCNASM_PACK_ASCII=1 DW_EXE_FACTS="$DERIVED/derived/exe-facts.json" DW_MODEL_ARCHIVE="$DERIVED/DIGI.DAT" \
        $PY tools/dws.py story-build tools/dws/examples/dev-save.dws --mods none --text-source ours --exe mods --exe-dir "$DERIVED/exe" -o "$OUT/story/DG.SCN"
else
    skip story-build "needs a derived build (DW_SELFTEST_DERIVE)"
fi
both dwstest-offline  $PY tools/dev/story_test.py offline
run dw3-names        $PY tools/dw3_names_check.py                      # DW2003 imports named as the game names them (skips without $DW3_ROOT)
run map-reach-policies $PY tools/test_reach_policies.py
disc jungle-exit-body-box $PY -m unittest tools.test_trop02_exit
disc ogre-arrival-body-box $PY -m unittest tools.test_ogre02_arrival
disc cemetery-collision-body-box $PY tools/test_collision_pockets.py
run old-gallery-neck $PY tools/test_old_gallery_neck.py
run developer-contracts $PY tools/test_dev_contracts.py
run presented-frame-video $PY tools/test_presented_frames.py
run duckstation-protocol $PY -m unittest tools.test_duckstation_protocol
if [ -f "$PATCHED/src/main/main.c" ]; then
    run fps-auto $PY tools/test_fps_auto.py "$PATCHED"
    run fps-ladder $PY tools/test_fps_ladder.py "$PATCHED"
    run title-popup $PY tools/test_title_panel.py "$PATCHED"
    run screen-caption-cache $PY tools/test_screen_caption_cache.py "$PATCHED"
    disc bone-interpolation-host $PY -W ignore tools/dev/playtest/bone_interpolation_host.py "$PATCHED" "$OUT/bone-interpolation"
    run options-save $PY tools/test_cheats.py "$PATCHED"
    run difficulty-hard-host $PY tools/dev/playtest/hard_host.py "$PATCHED"
    run world-menu-fit env WORLD_FIT_SOURCE="$PATCHED/src/main/map.c" $PY -m unittest tools.test_world_fit
else
    skip fps-auto "needs prepared C tree (DW_SELFTEST_DECOMP)"
    skip fps-ladder "needs prepared C tree (DW_SELFTEST_DECOMP)"
    skip title-popup "needs prepared C tree (DW_SELFTEST_DECOMP)"
    skip bone-interpolation-host "needs prepared C tree (DW_SELFTEST_DECOMP)"
    skip options-save "needs prepared C tree (DW_SELFTEST_DECOMP)"
    skip difficulty-hard-host "needs prepared C tree (DW_SELFTEST_DECOMP)"
fi
run gallery-foregrounds $PY tools/test_gallery_foregrounds.py
run retouch-cutouts $PY tools/test_retouch_cutouts.py
run image-raster      $PY -m unittest tools.test_image
run sign-sprites      $PY -m unittest tools.test_signs
run image-dependencies $PY -m unittest tools.test_no_pillow
run numeric-replay    $PY -m unittest tools.test_arraymath tools.test_dcbplayer tools.test_texel
run patcher-python-only $PY -m unittest tools.test_no_numpy
run partner-species   $PY -W ignore -m unittest tools.test_partner_species
disc bakemon-translation $PY -W ignore::ResourceWarning -m unittest tools.test_bakemon_translation
run chinese-completeness $PY -m tools.chinese audit --layout
run chinese-runtime-assets $PY -m unittest tools.test_chinese
run dws-resource-tests $PY -W ignore -m unittest tools.test_dws_variants tools.test_dws_resources tools.test_dws_text_profiles tools.test_dws_bytecode tools.test_dws_text_sources tools.test_dws_story_testing tools.test_dws_spawns tools.test_dws_battle_moves
run status-portraits $PY -W ignore -m unittest tools.test_status_portraits
run partner-models $PY -W ignore -m unittest tools.test_partner_model_generators
run model-meshes $PY -W ignore tools/test_meshcheck.py                    # no see-through model (Cherrymon's closed back)
run reduction-audit $PY -W ignore -m unittest tools.test_reduction_audit tools.test_wargrowlmon tools.test_submarimon
run model-apis $PY -W ignore -m unittest tools.test_model_provider tools.test_modeldelta tools.test_imported_model_edit tools.test_recordoriginals
run sole-contacts $PY -m unittest tools.test_sole_contacts
run model-tools-python $PY -m compileall -q tools/models
run allocation-pools $PY -m unittest tools.test_allocation_pools
run check-links       $PY tools/checkrefs.py
run check-links-tests $PY tools/test_checkrefs.py
echo "$pass passed, $fail failed, $skip skipped"
if [ "$report_errors" -ne 0 ]; then echo "selftest reporting failed" >&2; exit 1; fi
if [ -n "$REPORT" ] && [ "$skip" -ne 0 ]; then echo "release selftest requires every check; skipped checks are blocked" >&2; exit 1; fi
[ "$fail" -eq 0 ]
