# Rewrite handoff · Guards Armor Replacer 3BA

Use [Large packs](README.md#large-packs) for commands and [pilot/inputs.json](pilot/inputs.json) for the reference and presets. Convert original BodySlide sources to Devourment 3BA. Keep the sibling pipeline and DV Bench separate. Their outputs are comparison material only.

## Current state · 2027-01-02

Read this first. Where older sections below disagree, this one wins. Windows and in-game results here were reported from the Windows PC and by Grey.

**Working rules**

* Start from the latest `main` and keep the existing sections of this file. `d5fdb3f` dropped a section, probably from a stale copy, and it had to be restored. Check the diff of this file before committing.
* Normal presets (Winter, Plus, Bustier XL) matter more than Prey. NPCs wear HXR Bustier XL, so it counts as a normal preset. Plain Bustier XL is already tested.
* Judge by pictures as well as scores. Scores give many false positives, and a score alone also missed the patches on the back of Beggar Clothes that the first layer-order placement caused.
* Deliver a re-conversion as a new, higher-priority MO2 patch mod holding only the changed files at the same relative paths. Never replace the existing conversion. To roll back, untick the patch and Batch Build again.

**Checked in game**

* Windhelm Soldier Heavy "looked mostly fine for a mobile blob" (Grey). The side of the chest looked fine, so the layer fix holds in game for this armor.

**Full Guards pack**

* 102 of 102 converted.
* Outfits with more than 5% of their cloth out of layer order from some angle fell from 54 to 4. All four are physics versions of Elite Stormlord and Elite Whiterun (sides of the chest). **Their in-game check is pending.**
* The review list fell from 82 to 13 with unchanged fits. Nine of the 13 are gloves and boots. The four gloves checked by picture looked clean.

**Known behavior, not being changed**

* Leg clipping while running: trousers follow the legs more closely than the skirt does. The fit and the body's bounce are not the cause. 34 of 77 layered outfits have legwear under a hanging piece, and about 25 clip visibly in a long stride at Bustier XL. Most of those also clip at the original slim shape. Reducing the growth of the hidden part of the trousers cut clipping by only about 15% at Bustier XL, so it was left alone.
* Some armors hide the body in game, so skin measured under them cannot be seen. At least 15 of 25 sampled Guards armors do. The earlier warning about skin strips at the Windhelm Soldier waist was wrong for this reason.

## Reporting-only visibility, flags & layer order after 5a036c9 (d5fdb3f)

No fitting or correction pass was modified; exported NIF, OSD and OSP files stay byte-identical to `5a036c9`. No outfit-specific rules were added, and active plugins are not added to recorded input hashes (`inputs.json`).

* **Plugin body-visibility detection (`body_visibility.py`, `bodyslide.py`, `batch.py`)**: Extracted `bodyslide.profile_dir()` for reuse. `body_visibility.load_armor_table()` reads active plugins once per run (warning once and falling back to `None` if unavailable, never failing conversion). `body_state()` saves `'own'`, `'hidden'`, `'shown'`, `'unused'` or `'unknown'` on `item['body_state']`. Only `'hidden'` turns skin scoring off; all other states keep it.
* **Unified flags & notes (`shared_fit.py`, `batch_review.py`)**: Added `review_findings(item, path=None) -> (reasons, notes)` as the single source of truth for `flags()`, `triage()` (keeping its 4-tuple return), and `build()`. For `'hidden'` bodies, every skin-based flag and stress peak is suppressed and `"Body hidden in game, skin not scored"` moves to notes (raw numbers remain in the review file). For all other states (including older runs missing `body_state`), only regressions vs. transfer flag (`> 0.1` pp near, `< -0.5` pp visible, `> 2` pp single view); high non-regressing scores move to notes. Process notes (`"Inspect center strap"`, `"Exterior correction skipped"`, `"Limited ordinary fit"`, `"... retained"`, `"Texture transparency not scored"`) live in notes; `"Unfitted piece"` remains a flag. `brief()` still counts `alpha` and records `body_state` counts (printing `| N unused` when nonzero), `notes`, and optional `layer_review` in `triage.json`.
* **Layer-order review flags (`layer_order.cjs`, `layer_order.py`, `shared_fit.py`, `batch_review.py`)**: Added optional `bodyShown` (default `true`) to `layer_order.cjs`; when `false`, skin rasterization and the skin check are skipped (omitted/`true` stays unchanged). Added `layer_order.review_order()`. For outfits with 2+ visible pieces, `shared_fit.review()` scores transfer vs. fit on ordinary presets (`xl` 1/1 and 1/0, `winter` 0.5/1 and 1/1, `plus` 0.5/1 and 1/1) across `layer_order.VIEWS`, passing `body_shown=False` only for `'hidden'`, and saves `item['layer_review']`. `review_findings()` flags `Layer order <pose> <view> (x%)` when worst view exceeds `5%` or regresses by `> 2` pp vs. transfer.
* **Tests updated/added**: Added `tests/test_body_visibility.py` (pure stdlib plugin reader tests covering slot 32, gloves, `femalebody` second addon, missing addon, unused path, later-plugin override, compressed records, `active_plugins()`/fallback, plus Node `layer_order.cjs` `bodyShown=false` vs omitted/`true`). Updated `tests/test_local_fit.py` line 74 (`fallback: 'seam'` for `"Unfitted piece"`, project `one` checking `overhang retained` stays in notes) and added `test_review_findings_hidden_body_regression_notes_and_layers`.
* **Known limits**: Reads the current load order only (does not parse SkyPatcher); `unused` meshes remain listed in `brief()` and notes.
* **Windows result (later)**: 161 tests passed and the 11 outfits were identical to `5a036c9`. See Current state for the Guards pack.
* **Original pre-check note**: This Linux container lacks `numpy` and `scipy`, so only `tests/test_body_visibility.py` (including Node `layer_order.cjs`), `node --check layer_order.cjs`, and Python syntax checks ran here. On Windows, put these changes on a branch if desired (left local and uncommitted here) and run `python -B -m unittest discover -s tests`, confirm exported NIF/OSD/OSP byte-identity to `5a036c9` across the 11 test outfits, verify the full Guards pack (expected 47 `hidden`, 32 `shown`, 23 `unused`, queue dropping from 82 to ~9 + 4 layer flags), and visually check every outfit leaving the queue with a large skin score.

## Layer-order pass moved later, after 6a334cb

`6a334cb` ran `follow_layers()` before `fit_layers()`. On Beggar Clothes it repaired the rear only partly, `fit_rear_stack()` then made no change, and the underwear showed through the back of the cloth (Winter 50%, larger at XL 100%).

* **Change (`shared_fit.py`)**: `follow_layers()` now runs after `fit_rear_stack()` and before `fit_prey()`, on `visible_parts`, with `rear_fixed` as the fixed pieces. `layer_order.py`, `layer_order.cjs` and the tests are unchanged.
* **Windows scratch-copy results (from the task brief)**: Out-of-order worst view at `9ace526` / `6a334cb` / moved: Beggar 1.2% / 3.5% / 0.3%, Fine Clothes 1.4% / 1.2% / 0.3%, Elven Cuirass 16.4% / 9.8% / 3.3%. The 77-outfit mean stays at 0.35%, with 7 outfits having a view over 3% (6 at `6a334cb`). Windhelm Soldier Heavy worst view is 3.4% (2.6% at `6a334cb`, 15.3% at `9ace526`).
* **Known limits**: The unit tests call `follow_layers()` directly, so they cannot catch a wrong position inside `fit()`. Windhelm Soldier still scores a strip of skin on each side of the waist from behind at Winter 50%, but the armor hides the body in game.
* **Windows acceptance (passed at `0ab66a4`)**: 156/156 tests and 11/11 outfit conversions, with the pictures checked. Merged to main as `5a036c9`.

## Clothing layer order after 9ace526 (6a334cb)

Per-piece fitting (`fit_piece()` and exterior) clears each garment from the skin independently, so an inner layer receiving a larger push can emerge through an outer layer that covered it at rest (e.g., Windhelm Chainmail, Markarth, Winterhold, Windhelm Soldier).

* **Change (`layer_order.py`, `layer_order.cjs`, `shared_fit.py`)**: Added `follow_layers()` right after the per-piece loop in `shared_fit.fit()`, before `fit_layers()` (since moved, see above). It links each vertex at rest to the closest underlying garment layer (`0.03` to `4` units), processes inner-to-outer, propagates ordinary slider corrections outwards (excluding `LOCKED | set(SIDES)`), and builds both `match` (full copy) and `lift` (never pulls back toward skin). Both run through `limit_edges()` and `dual_guard()`. `layer_order.cjs` scores mean percent skin near-occlusion plus rest-order inversions across `VIEWS` and ordinary `preset`/`loss` poses (intermediate weights included); the better candidate is kept only if `near + inv` drops by at least `0.01` pp and `near` rises by no more than `max(0.1, 0.1 * inv_gain)`. `best_strength()`, Prey passes, and guard rules are unchanged.
* **Windows scratch-copy results (reported by user)**: On 77 layered outfits (6 ordinary poses × 6 views), mean out-of-order dropped from `1.80%` (`9ace526`) to `0.35%` (transfer: `0.41%`), outfits with a view over 3% dropped from 32 to 6, and over 5% from 23 to 1 (no outfit got a worse mean). Worst views fell from 23.0%→0.8% (Windhelm Chainmail P), 22.0%→0.9% (Markarth Im), 19.6%→0.7% (Winterhold Light), and 15.3%→2.6% (Windhelm Soldier Heavy). Across the 11 full conversions, mean ordinary near-occlusion fell from `1.2136%` to `1.0175%` (Whitrun `4.914%`→`3.287%`, Dawnstar 1 `6.192%`→`5.670%`, Beggar `0.2757%`→`0.2810%`, other 8 within `0.007` pp). Prey attempts stayed unchanged on 10 of 11; Whitrun picked a different attempt (front visibility `96.6%`→`97.9%` at 100%, `98.9%`→`96.7%` at 150%). All 151 existing + 5 new tests passed with the patched module.
* **Known limits**: Runtime increased (Windhelm Chainmail 32s→73s; parallel average 16s→32s across mismatched worker counts). Pre-existing skin gaps (e.g., Dawnstar 1a chest sides) are unchanged. Bretonic Trimmed still has a 5.4% view with small hip skin patches at Plus 100%; Elite Solitude still has a 5.0% side view; Windhelm Soldier Heavy shows up to +1.2 pp skin from behind at Winter 50%.
* **Tests added (`tests/test_layer_order.py`)**: 5 tests covering outer-layer following, unchanged ordered layers (guards scoring step), fixed pieces, preserved growth records/inputs, and single-piece short-circuit.
* **Windows acceptance (done at `6a334cb`)**: 156/156 tests and 11/11 conversions passed, but pictures showed dark patches on the back of Beggar Clothes, fixed by the later move above. The original note follows. This Linux container lacks `numpy` and `scipy`, so only Python syntax checks and standalone Node `layer_order.cjs` verification ran here. Run `python -B -m unittest discover -s tests`, the 11-outfit conversion, the 77-outfit layered sample, and visual checks on Windows (Windhelm Chainmail, Markarth, Winterhold from behind; Windhelm Soldier, Dawnstar 1a from the side; Beggar from behind at Winter 50%).

## Exterior coverage scoring after 8d60cd2 (9ace526)

`shared_fit.fit()` previously kept whatever `dual_guard()` allowed from `propose()` without scoring coverage, while `propose()` solved only at 0% and 100% actor weight. On Beggar Clothes, removing extreme growth poses from the ordinary guard raised the exterior strength from 0.158 to 0.780, opening a gap beside the rope belt and sinking a cloth strip at Winter 50% from behind.

* **Change (`shared_fit.py`)**: Added `best_strength(body, m, n, tests, double, steps=(1., .75, .5, .25))` and called it right after `dual_guard()` on the exterior pass. It renders 100%, 75%, 50%, 25% and no edit across ordinary `preset*` and `loss*` poses (including intermediate weights) on the five `VIEWS`, keeps the lowest mean near-occlusion only if it beats no edit by at least 0.01 percentage points, and logs both `near` and `hidden` (mean hidden area at any depth, reporting-only) in `stats['exterior']['coverage']`. Short-circuits when `n is m`, no morphs changed, or no matching poses exist. No extra guard call is needed because linear blends between two accepted fits cannot exceed either endpoint's edge or seam gaps. Extreme growth poses remain out of the ordinary guard.
* **Windows scratch-copy results (reported by user)**: On 120 random outfits with exterior edits, outfits with a piece averaging over 0.05 pp worse than no edit fell from 41 (`8d60cd2`) to 0, and outfits with a view over 1 pp worse fell from 45 to 13. Across the 11 full conversions (25 poses × 9 views), mean ordinary near-occlusion fell from 1.2246% to 1.2136% (Beggar 0.3776% → 0.2757%; Dawnstar 6.1915% → 6.1918%; Whitrun 4.9147% → 4.9143%; Fine Clothes 0.1269% → 0.1347%; Elven 0.2780% → 0.2512%). Prey attempt names (`forward_bias/0.8`, `taper_std/1.0`) and 100/150 front visibility stayed within 0.03 pp. All 146 existing tests passed with the patched module.
* **Known limits**: Scoring uses mean near-occlusion, so a single bad view can survive if others improve (four Windhelm Soldier variants gained up to +12.8 pp from below at Plus 50% while improving on average; check by picture before adding a per-view veto). `hidden` is logged only (no gate). Adds one scoring render per piece with an exterior edit; runtime under matched load is unmeasured.
* **Tests added (`tests/test_local_fit.py`)**: Added 5 tests covering full-strength keep (same object, plus `n is m` shortcut and `growth` pose ignored), regression rejection, partial-strength overshoot, intermediate-weight-only regression, and input/growth-record preservation.
* **Windows acceptance (passed at `9ace526`)**: 151/151 tests and 11/11 outfits, with Beggar fixed. The original note follows. This Linux container lacks `numpy` and `scipy`, so only in-memory syntax checks and a standalone Node `robe_visibility.cjs` geometry verification ran here. Rerun `python -B -m unittest discover -s tests` and the 11-outfit offline comparison on Windows, and visually inspect Beggar (Winter 50%, behind) and Windhelm Soldier (Plus 50%, below).

## Ordinary fit priority after 5ba28b5

The [11-outfit offline comparison](reports/review_normal_refine/REVIEW.md) uses matched inputs, zaps and transfer pixels, 25 ordinary poses × nine angles per outfit. Mean near-occlusion fell from 1.3529% to 1.2246%. Dawnstar and Elite Whitrun account for most of the improvement. Blind Moth, Warlock and Farm 3 improved slightly. Five outputs have identical slider records. Beggar worsened by 0.088 percentage points on average, peaking at +1.344 from behind at Winter 50% weight, full gain. Check that angle in BodySlide before drawing conclusions about visibility. Its exterior correction strength rose from 0.158 to 0.780 when BVoreL 150 stopped limiting it.

Use the full matrix for the initial mixed fit, bridge, panel and dedicated Prey corrections. Relaxing the initial fit in the rejected review_normal_priority run lost Elven's Prey correction. Ordinary refinements exclude growth_combo and single growth above 100%. These remain measured separately as stress. Elven retained forward_bias/0.8 and both guards retained taper_std/1.0. All 146 tests passed. No MO2 deployment.

## Stabilization pass (post-Codex review of c8e410a)

Targeted stabilization fixing three demonstrated defects without adding new correction systems, fallback stages, drivers, or outfit-specific rules.

* **Underbust scoring regression fix (`underbust.py`)**: Previously `score(n)` counted only `((d > 0) & (d < 8)) | (was_covered & np.isnan(h))`, so pushing a shallow breakthrough (`gap = 7.9`) deeper past the cutoff (`d = 8.1`) scored as a complete improvement (`189 -> 0`), and deep rays moving closer to skin could register as new exposure. Now `was_bad_or_covered = np.isfinite(cover) & (gap < 8)` keeps baseline shallow or covered rays counted if exposed at **any** depth (`d > 0`) or missing (`np.isnan(h)`), while baseline deep rays (`gap >= 8`) stay advisory even if they move shallower and intentional openings (`np.isnan(cover)`) stay ignored unless a new shallow breakthrough (`0 < d < 8`) appears. `score(m)` matches the baseline `exposed` count exactly.
* **Candidate deduplication (`geometry.py`, `prey_fit.py`, `layers.py`, `underbust.py`)**: Added shared `geometry.field_fingerprint(*deltas, decimals=3)` returning a 16-byte `blake2b` digest over quantized contiguous `float32` displacement arrays (normalizing `-0.0` to `+0.0`). Replaced magnitude-only `round(norm, 3)` deduplication in `prey_fit.py`, `layers.waist_step()` (also skipping zero-motion steps), and `underbust.fit_underbust()` (covering both `Breasts` and `BreastGravity2` deltas). Equal-magnitude candidates with different directions or spatial distributions no longer collide.
* **Local tapering diagnostics (`panels.py`, `prey_fit.py`, `layers.py`, `underbust.py`)**: Because `panels.limit_edges()` always returns a fresh copy, object-identity checks (`limited is not trial`) falsely reported tapering when no edge was attenuated. `limit_edges()` now records `taper_applied`, `affected_vertices`, `minimum_scale`, and `rounds_used` alongside existing convergence/limiting-edge fields on every exit path. `prey_fit.py`, `layers.check_lining()`, and `underbust.fit_underbust()` now report `taper_applied` directly (with mock-safe fallback only when `diagnostics` is unpopulated); `underbust.fit_underbust()` preserves existing `min_strength` behavior via a separate `used_limit` flag so diagnostic fixes do not alter fitting decisions.
* **Intentionally unchanged**: Prey expansion coefficients and bounded schedule (`taper_std/1.0` through `per_layer_best`), dual-baseline guard rules, the 43°/0° underbust holdouts, Beggar Clothes (retained previous fit), and all `server.js` / `package.json` / `metadata.json` files were left untouched.
* **Unresolved limitations & Windows follow-up**: This Linux container lacks `numpy`, `scipy`, `pip`, `NiflyDLL.dll`, `D:/Modlists/JOJ/mods`, and `reports/review_c8e410a/`. Warlock Robe (`PlusOnBaphomet`, w=28), Blind Moth Priest Robe (`WinterOnBustier`, w=59), and Farm Clothes 3 (`WinterOnBustier`, w=59) require Windows re-measurement to confirm whether the 43° Winter 100 holdout rays started shallow (`< 8`) or deep (`>= 8`) and whether the safer `primary` edits still hold. Beggar Clothes and alpha transparency remain unscored limitations.
* **Tests executed here**: `python3 -B -m py_compile` on all modified Python files (results reported in turn summary). `python -B -m unittest discover -s tests` (including 8 new regression tests in `tests/test_safeguards.py`) and the 11-outfit Windows offline regressions were **not** executed in this container.
* **Performance & complexity**: Overall complexity slightly decreased/stayed flat (shared `field_fingerprint`, removed `prey_fit._fingerprint`, simplified `underbust.measure()` mask). Expected runtime impact is negligible (microsecond `blake2b` digests over already-computed deltas; slightly fewer false `duplicate_skipped` misses only when equal-norm distinct directions exist).

## Safeguards, expanded validation, filtering & fallbacks (post-Codex review of c8a864f)

* **Shared edge budget & dual-baseline guard (`geometry.py`, `panels.py`, `shared_fit.py`)**: Extracted `geometry.edge_budget()` and `geometry.seam_pairs()` as the single source of truth shared by `panels.limit_edges()` and `shared_fit.guard()`. `limit_edges()` no longer mutates input `n`/`n.morphs`, accepts cached `pairs`/`rest`, configurable `rounds`/`smooth_steps`, and precomputes per-pose limits outside the round loop. `guard()` now compares individual seam pairs element-wise (preventing a newly opened seam from hiding behind a larger pre-existing seam), distinguishes pre-existing over-budget edges/seams (allows preserving or reducing violations; blocks worsening), accepts cached topology from `fit()`, and records `limiting_pose`, `limiting_edge`, `limiting_seam`, `preexisting_over_budget`, `over_budget_reduced`, and `over_budget_preserved`.
* **Prey transfer-based local tapering & Elven recovery candidates (`prey_fit.py`)**: Added `originals=` and `fixed_names=` kwargs. Applies transfer-based `limit_edges()` aligned with `dual_guard` for **both mild and severe** candidates (removing the duplicate severe-only `limit_edges(m, m, ...)` call). Added cached per-piece topology/expansions, non-mutating clones, zero-delta/duplicate candidate skipping, a distinct bounded fallback schedule (`taper_std/1.0`, `taper_tight/1.0` with `smooth_steps=1`, `redistribute/1.0` keeping constrained edges pinned, `taper_std/0.7`, `forward_bias/0.8`, `taper_tight/0.5`, plus one `per_layer_best` mixed attempt evaluated on the full visible stack), and detailed `attempts_tried`/limiting geometry diagnostics.
* **False-positive filtering & fixed occluders (`layers.py`, `underbust.py`, `shared_fit.py`)**: Propagated `body=` through `refine_lining()` → `refine_waistband()` → `waist_step()` → `rear_crossings()` and `check_lining()`. Updated `underbust.measure()` to count only shallow front garment penetrations (`0 < gap < 8`) so moving intentional openings and back panels behind openings are not flagged, while still penalizing edits that pull previously covering fabric away (`was_covered & np.isnan(h)`). Added `center_focus/0.8` fallback and richer attempt logging in `fit_underbust()`. `shared_fit.fit()` now passes all visible pieces with `fixed_names` sets to `fit_rear_stack()`, `fit_prey()`, and `fit_underbust()` so excluded/protected pieces stay unmodified while remaining physically present as occluders.
* **Preset decoupling, intermediate growth & caching (`shared_fit.py`)**: `calibration()` now uses role-based `_primary_cases(cfg)` (with legacy fallback). `checks()` adds three representative intermediate-weight growth combinations (`growth_combo/winter_50_belly/0.6`, `growth_combo/plus_50_belly_giant/0.6`, `growth_combo/plus_50_bvore_both/0.6`). `fit()` caches per-piece `pairs`/`rest`/`split` for `guard()`/`dual_guard()` and `average()`.
* **Unit tests (`tests/test_safeguards.py`)**: Fixed all five tests flagged by Codex (`test_dual_baseline_guard_blocks_cumulative_edge_budget_drift`, `test_exterior_hits_deduplicates_shared_edge_ties` API + depth sign, `test_rear_crossings_masks_body_occluded_samples`, `test_underbust_measure_ignores_intentional_rest_opening`, `test_underbust_records_diagnostics_and_transparent_tag_on_fallback` with interior vertex mesh) and added coverage for already-over-budget fits, element-wise seams, transfer-based local tapering, non-mutation rollback, fixed occluders, moving intentional openings, waistband `body` propagation, reordered calibration, intermediate growth combos, and `alpha_unscored` tagging.
* **Pending Windows verification**: This Linux container lacks `numpy`, `scipy`, `pip`, `NiflyDLL.dll`, `D:/Modlists/JOJ/mods`, `reports/review_c8a864f/`, and the archived pack reports. Only `py_compile` and `pilot/inputs.json` validation ran here. Codex must rerun the Windows suite and the 11-outfit offline regression (especially Dawnstar Armor 1, Elite Whitrun Armor, and Huntsmen Elven Leather Cuirass, plus Beggar Clothes underbust):

```powershell
python -B -m unittest discover -s tests
python -B pack_run.py reports\yuriana_1798515168408\current-plan.json --prefix "DV Y-SG - " --jobs 2
python -B drop_mods.py --offline "D:\Modlists\JOJ\mods\<Huntsmen folder>"
python -B drop_mods.py --offline "D:\Modlists\JOJ\mods\<Guards folder>"
```

## Yuriana underbust · offline only

[Results and comparisons](reports/drop_20261229_024639_718512/audit/lining/xl/yuriana/underbust/balanced/results.md) cover the balanced correction. Ignore the earlier single-slider experiment in the parent directory. It increased growth clipping. Of 662 projects, 618 lacked one eligible panel, nine were too short, 19 retained the old fit and 16 accepted (14 distinct Breasts record hashes). Replayed against saved projects. All 16 improved mean preset near-contact and matched the previous growth averages at report precision across the 29-pose review. None increased exposed samples in 384 additional checks (eight poses at three angles per project).

Fresh exports for 34, 35, 87 and 89 differed from the rear review only in Breasts and BreastGravity2 on the outer garment. [Warlock at Plus 28](reports/drop_20261229_024639_718512/audit/lining/xl/yuriana/underbust/balanced/project89.html) fell from 633 to 291 exposed samples and [Blind Moth Priest at Winter 59](reports/drop_20261229_024639_718512/audit/lining/xl/yuriana/underbust/balanced/project87.html) from 1269 to 807. These are three-angle projections, not texture-aware visual approval. Check Miner and Nocturnal on XL for stretching, and Farm Clothes 2 for folds. Beggar retained its old fit. BVoreR on Fine Clothes remains a separate issue. MO2 still has the rear review only.

## Yuriana follow-up · MO2 review

Grey's BodySlide review cleared Fine Clothes 2 and Chef. Beggar's rear passed. Farm Clothes 3 has incomplete rear coverage that Grey accepts at normal gameplay angles. Leave that fit alone. No explicit verdict on Miner, Farm Clothes 2 or the standalone piece in the cropped screenshot.

Track front clipping separately. Fine Clothes shows exposed patches on Plus at weight 100 with Breast Vore Right 100 (olw3PQhrsk). Grey reported underbust clipping on Beggar and Warlock. Reproduced the central exposure looking up at Warlock on Plus weight 28 (IAIpD63fK3) and Blind Moth Priest on Winter weight 59 (pa1B3OUdLU). Include intermediate weights in the next tests. Both robes had more exposure there than at weight 100. Check Beggar against its original openings before trying to close it. The rear patch moved no positive-Y vertices in the four tested front cases (Beggar tested at Plus 100). No front correction applied.

Copied and verified `[NoDelete] DV Yuriana - Rear Review` under JOJ mods. MO2 was running, so Grey can refresh and enable it above Overwrite. Keep DV Yuriana OBody enabled. Filter BodySlide by `DV Y - Rear Review`. Includes 33–35, 37, 84, 86–89 and 588. The patch overrides only the ten OSD files, adds a group and extends the existing preset XML. Only the two outer size records per outfit differ from installed data. Tribal Skirt retains the nine original VirtualGround records. No game meshes built.

The [second scan](reports/drop_20261229_024639_718512/audit/lining/xl/yuriana/followup/scan.json) changed four of 662 project results versus the earlier waistband audit. Fine Clothes 2 (34) and Fine Clothes (35) qualified through the close lining check. Beggar (84) and Chef (86) accepted a second hip adjustment. Farm Clothes 3 stayed unchanged. Four fresh exports, zero errors, 110 tests passed. No installed edits.

Open [Fine Clothes](reports/drop_20261229_024639_718512/audit/lining/xl/yuriana/followup/project35.html) and [Fine Clothes 2](reports/drop_20261229_024639_718512/audit/lining/xl/yuriana/followup/project34.html) first. Nine-angle Plus rear crossings at .35 spacing fell from 27,976 to 719 and 21,502 to 151 respectively. Check the side on Fine Clothes at BVoreR 100% (existing near-contact warning, 7.88% to 7.82% on the outer piece). The 29-pose comparison flagged up to four additional folds and seven stretches in ordinary poses across the pair. Alpha remains unscored.

For [Beggar](reports/drop_20261229_024639_718512/audit/lining/xl/yuriana/followup/project84.html) and [Chef](reports/drop_20261229_024639_718512/audit/lining/xl/yuriana/followup/project86.html), the separate .12 waistband check fell from 268 to 34 samples on XL and 416 to 37 on Winter combined. Plus stayed clear. No new folds detected for these two. See validation*.json beside the second scan for per-angle counts and changed records. Earlier figures below describe the previous pass.

## Guards Armor Replacer 3BA · ready for BodySlide review

[Review five projects](reports/drop_20270101_204652_374658/review/index.html) or open the [complete BAT report](reports/drop_20270101_204652_374658/ready_205234_986847/index.html). The offline BAT run converted 102 standalone projects with virtual bodies, no errors, two hand-only Riften projects kept original, and 19 groups of variants sharing destinations. Choose one per destination. The Prey pass edited 12 projects including variants. None used the rear pass. The report flags 84 for review and four more at stress only. Texture transparency is unscored on 73. A warning alone does not establish visible clipping.

Installed and checked the managed pack and a separate [NoDelete] DV Guards - Review folder at the bottom of JOJ Open Papyrus. Profile backup in review/modlist.before.txt. Grey refreshes MO2. No game meshes built. Filter by DV Guards - Review and use #DV Guards - Prey 100 for Dawnstar Armor 1 and Riften Armor Heavy. Use Plus and Winter for Elite Whitrun Armor and Falkreath Armor Heavy. The last view shows Elite Solitude Gauntlets on a reference wrist. All five compare transfer with fit.

## Local lining correction

[Yuriana waistband audit](reports/drop_20261229_024639_718512/audit/lining/xl/yuriana/scan.json) covered all 662 projects, including standalone pieces. Seven reached the XL waistband step. Five accepted it including Farm Clothes 3. The other four were Miner Clothes (37), Beggar Clothes (84), Chef Dress (86) and Farm Clothes 2 (88). Blind Moth Priest and Warlock each had just one sampled crossing, below the 20-sample trigger. Tribal Clothes Skirt received the broader rear adjustment only. [Fresh exports](reports/drop_20261229_024639_718512/audit/lining/xl/yuriana/sample/progress.json) confirmed all six decisions outside Farm Clothes 3. No changes to installed mods.

The four additional accepted cases matched the exported outer AppleCheeks records. Their independent nine-angle check at .12 spacing (validation*.json beside scan.json) counted 2737 → 293 on Bustier XL, 2629 → 865 on Winter and 372 → 0 on Plus. Beggar Clothes retained 230 XL samples and is the best next visual review. Projected counts omit alpha cutouts. Geometry advisories in the 29-pose comparison include up to two new folds and three new stretches in a normal pose.

Latest [Farm Clothes 3 Bustier XL hip comparison](reports/drop_20261229_024639_718512/audit/lining/xl/project33.html) opens at full gain. The middle panel shows the new automatic fit. Only outfit_1AppleCheeks changed from side_fit. The outer garment moved at most 0.48 mesh units on XL. A separate nine-angle rear waistband scan at .12 spacing dropped from 391 to zero exposed samples. The 29-pose comparison flagged one new stretched triangle at a time and no new folds. This is an offline geometric check. Alpha remains unscored. The installed mod is unchanged. 108 tests passed.

Latest preview after Grey reported side bands and a low center sliver — [Farm Clothes 3](reports/drop_20261229_024639_718512/audit/lining/side_fit/project33.html) and [Blind Moth Priest](reports/drop_20261229_024639_718512/audit/lining/side_fit/project87.html). Compare the previous lining fit on the left with the new fit in the middle. Choose Seam or Hip for close-ups. In a separate rear-only check including body occlusion, straight back and ±62 degrees at .23 spacing, exposed samples fell from 222 to 5 and 286 to 26 on Farm (Winter then Plus), and 121 to 1 and 169 to 4 on Priest. Remaining risks include fabric folds and unscored alpha. Only the outer AppleCheeks and SSBBW3 body records changed relative to the previous exports. Underwear records matched. New fits run the second step automatically when residuals warrant it. 107 tests passed. No live mod changes.

The tiny visible thong in the two earlier previews was crossing the outer layer. New [Farm Clothes 3](reports/drop_20261229_024639_718512/audit/lining/project33.html) and [Blind Moth Priest](reports/drop_20261229_024639_718512/audit/lining/project87.html) compare the previous rear pass with the local follow-up. Only the outer AppleCheeks record changed in each new export. The installed Yuriana mod is unchanged. Across the seven cases below, summed five-angle crossings fell from 1901 to 224 on Winter and 676 to 339 on Plus. Some remain. This follow-up only runs after a successful two-layer rear correction. It was added during the guard run and no guard project qualified for the prerequisite. 106 tests passed.

## Follow-up tests · full garments

The rear pass now pins the top of a full garment instead of excluding the entire mesh. [Audit folder](reports/drop_20261229_024639_718512/audit) contains the original rear.json, rear_final.json, prey.json and individual check files. H = Huntsmen review ID, Y = Yuriana final ID. A skip code marks the first failed check. The code "regression" includes insufficient improvement. No live installations or changes to the Prey rules.

Seven additional Yuriana rear fits passed on the archived builds (33, 37, 84, 86, 87, 88, 89). All seven improved in aggregate on six additional angles on each of four other poses. Across the 29-pose checks the largest increase in near-occlusion was 0.47 percentage points from below. Peak new fold count was 10. Texture transparency remains unscored. Fresh [Farm Clothes 3](reports/drop_20261229_024639_718512/audit/project33.html) and [Blind Moth Priest](reports/drop_20261229_024639_718512/audit/project87.html) passed export/readback, with only the outer piece's AppleCheeks and SSBBW3 body records changed. Check both on Plus and Winter if doing a textured review.

Eight Prey proposals missed the acceptance checks. Higher mild strengths and local edge limiting produced no additional accepted fits. Forcing severe mode cleared the numerical threshold only on Y75 Gatti Jewel, with peak displacement 7.79 at Prey 100. Keep that experiment offline. The replay counts below describe the earlier rear rules.

## Automatic Prey clearance · active for fresh fits

See [Prey belly clearance](README.md#prey-belly-clearance) and the [final replay](reports/drop_20261229_024639_718512/auto_prey/final_scan.json). Of 39 Huntsmen projects and 137 non-standalone Yuriana projects, the rear pass selected only Bretonic Trimmed. The separate Prey pass selected two Huntsmen projects and 12 Yuriana projects, including reused dress and shirt variants. These are offline decisions. No new deployment or textured confirmation.

Fresh [exports](reports/drop_20261229_024639_718512/auto_prey/progress.json) changed three Prey records each on [Bretonic](reports/drop_20261229_024639_718512/auto_prey/project1.html) and [Elven](reports/drop_20261229_024639_718512/auto_prey/project3.html) compared with the rear-only run. Khajiiti untrimmed records were identical. The final replay matched the exported Prey edits. At Prey 100, localized blocked samples fell from 2795 to 1094 and 16462 to 5 respectively. Elven front visibility reached 100% at 100 and 97.79% at 150. The stricter edge limit leaves more stress clipping than Trial 2. Keep the existing installed trials for now. All 105 tests passed.

## Automatic rear clearance · active for fresh fits

Grey reviewed Bretonic Trial 3 and requested generalization. The shared fit now runs the rear pass automatically. See [rear layers](README.md#rear-layers-at-large-sizes). The comparison below predates the automatic Prey pass.

Replayed all 39 packaged Huntsmen projects. Only Bretonic Trimmed qualified. [Fresh conversions](reports/drop_20261229_024639_718512/general/progress.json) passed export and readback for Bretonic Trimmed, Khajiiti untrimmed and Elven. The latter two matched the original review OSD records exactly. Six Bretonic records changed. Across five angles, exposed Skirt over hood samples dropped from 7062 to 25 on Plus and 1310 to 5 on Winter. Trial 3 gave 26 and 4. The final motion guard replay matched the fresh export. No textured review of the automatic version yet. Use Winter and Plus for rear checks. Prey 100 is Plus 1.00x with only Vore prey belly changed at both weights.

## Huntsmen · Bretonic Trial 3 installed

Grey accepted Trial 2 Elven as tolerable. Keep Trial 2 enabled. The separate `[NoDelete] DV Huntsmen - Bretonic Trial 3` wins above Overwrite in JOJ Open Papyrus. Disable only Trial 3 to compare. Grey handles refresh. [Trial 2 versus Trial 3](reports/drop_20261229_024639_718512/third/project1.html) opens from behind. Check pale fabric, lace and bag from both rear quarters on Plus, Winter and Prey 100 for crossing and floating edges. No Elven edits.

The [recipe](reports/drop_20261229_024639_718512/third/reproduce.py) calls opt-in helpers in layers.py. BAT defaults are unchanged. Only AppleCheeks and SSBBW3 body change on hood, laceborder.002 and bag. The layer order is a working assumption. Across five angles exposed Skirt over hood samples fell from 154 to 4 on Winter, 872 to 26 on Plus and 877 to 31 on Prey 100. Rest counts were unchanged. These projections omit texture transparency. Only 46 of 723 remaining Skirt over lace hits on Prey 100 were behind y=-9. Avoid pushing the whole rear further out. Peak normal advisory counts were 8 new folds and 17 new stretches per piece and pose. See [checks](reports/drop_20261229_024639_718512/third/checks.json). Verified ZIP, installed OSD, profile and 98 tests. Backup in third/modlist.before.txt.

## Huntsmen · Trial 2 BodySlide screenshots received

Trial 1 is disabled. Both Trial 2 OSDs match the package. The pre-Trial 2 backup is in second/modlist.before.txt.

Grey supplied six [January screenshots](C:/Users/Grey/Documents/ShareX/Screenshots/2027-01/). Project names are cropped. Assuming review order, Elven at 150/145 still shows side and underside breakthrough and a small upper gap (aJYFXm9781, HdxGPHkmCv). Bretonic rear (yrzh26He28, hSMwTSz9nw) remains the priority. FO6eVc5VQO shows Plus at zero Prey and tdNM5i7shc shows Prey 100. The unposed Bretonic mesh already has an open midriff. Preserve it when checking the front edges.

The earlier 98% reduction measured only Skirt versus laceborder.002. The separate hood also carries pale fabric. On the same rear grid, Skirt ahead of hood by under five units with neither lace nor bag in front counted 0 samples at rest, 74 on Winter, 340 on Plus and 468 on Prey 100. These are candidate crossings, not confirmed visible pixels. Check angled views and the hood before adopting any clearance rule. No user verdict yet.

Grey's four cropped screenshots after Trial 1 showed remaining front and underside breakthrough and mixed layers. The crops omit the project names. See [Elven front](reports/drop_20261229_024639_718512/second/project12.html), [Bretonic rear](reports/drop_20261229_024639_718512/second/project1.html) and [checks](reports/drop_20261229_024639_718512/second/checks.json). The left column shows Trial 1. The middle shows Trial 2. The local `second/reproduce.py` builds `second/Huntsmen-Trial-2.zip` as two cumulative OSD overrides.

* Elven changes only the gold panel's Prey record relative to Trial 1. Projected front visibility reached 100% at Prey 100 and 150. Check the lower sides, underside and any floating edges. Three newly folded faces at 100.
* Bretonic changes AppleCheeks and SSBBW3 body on hood, lace and bag. Check Winter, Plus and Prey 100 for layer gaps. Rear skirt-ahead-of-lace samples within five units dropped from 734 to 10 on Winter and 3690 to 56 on Plus. These are projected comparisons of overlapping layers, including hidden areas. Skirt versus hood still has 2214 such samples on Plus. Peak normal advisory counts were nine new folds and 34 new stretches. Both projects passed readback across 29 poses and ZIP verification. All 97 tests passed.

## Huntsmen · first trial installed for BodySlide review

Installed `[NoDelete] DV Huntsmen - Prey Trial` as a separate two-OSD override at the bottom of JOJ Open Papyrus. The saved profile and both files were verified before Grey's MO2 refresh. The pre-install list is in `reports/drop_20261229_024639_718512/followup/install/modlist.before.txt`. Disable the trial for baseline comparisons or before reviewing a fresh conversion.

Grey left the numbered BodySlide observations in the chat alongside [the original screenshot](C:/Users/Grey/Documents/ShareX/Screenshots/2026-12/BodySlide_uuXE7QPNb2.png). The screenshot crop omits the outfit selector. Use the numbered list below for identification.

Start with the [offline follow-up](reports/drop_20261229_024639_718512/followup/index.html). The installed mod, managed manifest, original review and launcher are unchanged. The local `followup/Huntsmen-Prey-trial.zip` contains two OSD overrides for this specific packaged review. Keep it separate from the managed mod. The local `followup/reproduce.py` rebuilds the experiment from the project root. It uses piece-specific tuning and has no effect on future drops.

* **3, Elven**. At Prey 100 the front garment visibility estimate increased from 61.50% to 97.36%, and at 150 from 46.57% to 94.52%. Inspect the gold panel for creases and the underside for remaining skin. The largest new fold count at 100 was three on the gold panel.
* **4, Bretonic trimmed**. At Prey 100 the underside near-occlusion estimate fell from 5.22% to 0.21%. No new folds flagged through 100, four on the lace at 150. Both projects have some new stretch warnings. See [geometry peaks and edit strengths](reports/drop_20261229_024639_718512/followup/checks.json). Projection scores omit texture transparency.
* **1 and 4, rear**. Layer order varies across the surface and presets. Rear cleanup remains open. The untrimmed Khajiiti viewer opens from behind. **2, boots** now has a cuff close-up with a virtual body. No edits to either Khajiiti project, boots or items 5–8.

Verified 29 poses per trial project, six changed garment records confined to Vore prey belly, unchanged reference bodies and non-Prey poses, original package hashes, ZIP contents and viewer script syntax. All 97 tests passed. Textured BodySlide review is still pending.

Use the [review index](reports/drop_20261229_024639_718512/review/index.html) under `reports/drop_20261229_024639_718512/review/`. This is the packaged review copy with 39 projects, 12 matching Huntsmen 3BA NIF fixes, the nine-member review group and the Prey 100 preset. The earlier `ready_*` directory predates those additions. See `review/manifest.json` for the packaged file hashes. No rebuild is needed to start the review.

In JOJ, the mod folder is `[NoDelete] DV Fashions Of The Huntsmen- CBBE 3BA bodyslide files`. Filter BodySlide by `DV Huntsmen - Review`. Use `#DV Huntsmen - Prey 100` and the existing WinterOnBustier and PlusOnBaphomet presets. Grey handles MO2 refresh.

The chat numbers follow the original review list. They differ from the report IDs and BodySlide sort order. Item 1 covers two projects.

| Chat item | BodySlide project | Local comparison by report ID |
| --- | --- | --- |
| 1 | Khajiiti Leather Armor | [18 trimmed](reports/drop_20261229_024639_718512/review/project18.html) and [19 untrimmed](reports/drop_20261229_024639_718512/review/project19.html) |
| 2 | Bretonic Leather Boots | [3](reports/drop_20261229_024639_718512/review/project3.html) |
| 3 | Elven Leather Cuirass | [12](reports/drop_20261229_024639_718512/review/project12.html) |
| 4 | Bretonic Leather Armor (Trimmed) | [1](reports/drop_20261229_024639_718512/review/project1.html) |
| 5 | Bretonic Leather Bracers | [4](reports/drop_20261229_024639_718512/review/project4.html) |
| 6 | Fletcher's Leather Gauntlets | [17](reports/drop_20261229_024639_718512/review/project17.html) |
| 7 | Khajiiti Leather Gauntlets (Beast) | [21](reports/drop_20261229_024639_718512/review/project21.html) |
| 8 | Cyrodillic Studded Boots | [39](reports/drop_20261229_024639_718512/review/project39.html) |

The local comparisons show transfer, fitted and garment-only views. Standalone accessories use a virtual body. Select the Prey profile to vary belly growth on full Plus. Drag to rotate, Shift-drag to pan and scroll to zoom. The viewers omit texture transparency. Preserve these local pages when reviewing the run.

## Drag-and-drop launcher · 2026-12-29

**Current eligibility pass.** 97 tests passed. Start with `issues.json` and `repairs.json`. Fresh BAT scans found zero unresolved exclusions. Of 501 projects, 495 are eligible and six stay original (three first-person and three bare extremity projects). The four scan directories under `reports/drop_20261229_` end in `023859_019683` (Huntsmen 39/39), `023902_166664` (Velothi 28/29), `023903_531698` (DX 408/413) and `023932_001355` (Mage Uniboob 20/20). Use a fresh drop after this change.

* [12 newly eligible exports](reports/eligibility_check/verified/index.html) passed readback, source checks and ZIP verification with unchanged NIFs. This is a targeted offline run. No live mod changes. Visual flags remain on both Dark Knight pants, Morenn Arm Straps Cloth, Celes Tarot Cape, Witch Hunter Scarf and Bone Priest gloves. Check the fit in BodySlide before relying on the scores.
* Six identical same-mod hand sources agreed on Bone Priest's 17 missing records. Redoran's virtual body kept 118 morphs. The Morenn working copy dropped an empty external Hands/ShoulderWidth placeholder. The Mage outfits use both rotated and uniformly scaled shapes. See [README](README.md#what-the-pass-does) for safeguards.

**Variant and extremity update.** 91 tests passed. The launcher now separates duplicate export filenames, preserves eligible alternatives and writes `variants.json` for BodySlide selection. Hand and foot targets matching the neutral position checks keep native motion. No general body-family inference or global first-person filter overhaul. Start a fresh run for the updated discovery rules.

* Final scan reports under `reports/drop_20261229_` have suffixes `022708_443880` (Huntsmen 39/39), `022711_623482` (Velothi 26/29), `022712_815690` (DX Emporium 403/413, 25 shared paths) and `022740_413899` (Mage Uniboob 15/20). These are preflight counts.
* [Offline validation](reports/variants_check/ready/index.html) covered nine exports with zero errors and five review flags. Two Boots.nif projects used distinct OSPs. Both Celes Nightingale hood options retained their common output. Five native extremity targets matched their original active faces and morphs. Live MO2 and in-game behavior were not tested in this pass.

See [Drag and drop](README.md#drag-and-drop). 89 unit tests passed. No new live mods installed in this check. The BAT processes multiple original JOJ mod folders. Keep MO2 closed for automatic activation. Existing unmanaged outputs are protected. The prior sibling launcher was a read-only reference for naming, active profile and bottom priority.

* `reports/drop_20261229_021056_841218/ready_021215_469099` is the resumed offline Knight Errant pack. Five projects passed, first-person arms skipped. Review the gauntlets, satchel and cape. Both physics floors retained zero sliders. Installation into a temporary copy of the real profile added one enabled entry and matched all 16 files.
* `reports/drop_probe/group001` tested the partial cuirass and Ashlander Seer along with five CBBE Dawnguard Physics outfits. The 196 and 512 vertex fragments stayed intact. Median garment anchor distances were 1.07 for the armor and 1.79 for the pants. Four CBBE projects passed readback. Blind Moth Priest lacked an enabled external Monk.osd provider. This earlier probe predates the simulation floor exclusion and should stay offline.
* These are geometry and serialization checks. Inspect fit, physics and gameplay separately. Source-specific virtual bodies can still require a curated manifest.

## Yuriana OBody install

`[NoDelete] DV Yuriana OBody` is enabled at the bottom of **JOJ Open Papyrus**, directly above Overwrite. Keep the original Yuriana mod enabled. The install contains 662 outfit projects, one matching full body and two review XML files. No game meshes were built. Build each destination only once, especially Wench dress 4 and Cassandra, which also appear in DV Bench Preview.

The local run is `reports/yuriana_1798515168408/`. All paths in this section are relative to it.

| Purpose | Where to look |
| --- | --- |
| Current searchable review and scores | [current/index.html](reports/yuriana_1798515168408/current/index.html), `current/triage.json` and `current/build.json` |
| Complete cleaned outfit package | `current/DV Y - Yuriana Outfits.zip` and `current/mod/`. The cleanup is already included. |
| Matching body | `body/DV Y - Yuriana Body.zip` |
| Current file hashes, profile and review members | `cleanup/installed.json`. The root `installed.json` describes the earlier install. |
| Patch and rollback for the 114 files that changed | `cleanup/Yuriana cleanup.zip`, `cleanup/originals.zip` and `cleanup/changes.json`. Check hashes before replacing files. |
| Source decisions and previous profile | `inventory.csv` and `modlist.before-yuriana.txt` |

The 683 source sets yielded 136 outfits with an embedded 3BA body, one experimental CBBE target on Bikisguard and 525 standalone items in the main package. Standalone fitting uses the original Yuriana body without adding it to the exported NIF. Keep the original first-person arms, hands, feet and Bikisbaton. Duplicate CBBE SE variants gave way to 3BA. The three SMP Pirate Shirts under `optional/` remain offline because they share destinations with the installed Physics variants.

### Final checks

* 83 unit tests passed. The offline merge checked 1,594 recorded inputs, active providers, 662 unique game destinations and the ZIP contents. All 1,993 installed files matched the cleanup manifest. No expected file was shadowed in Overwrite. The two review XML files are separate from the outfit and body ZIPs.
* The new merge uses saved exports, including 63 cleanup projects. Compared with `final/`, all original NIFs, game paths and saved zap selections stayed the same. Only 63 OSDs and 51 OSPs changed. A fresh conversion, resume and merge of Merta Alternatives, Imperial Collar and Nordplate Boots under `smoke_ready/` reproduced all nine project files byte for byte.
* 662 fitted, zero build errors, 447 flagged for visual review (previously 455), 34 additional stress-only warnings and 204 projects with unscored texture transparency. Transparency can overlap either group. The queue is a prioritization aid. Small pieces and intentional openings can score poorly. Native BodySlide parity, OBody runtime and in-game physics remain unverified.

### Review findings

The seven-item `DV Y - Review` group retains the existing Winter, Plus and Prey 100 presets. Find Merta in `DV Y - Yuriana Outfits`. Open the linked comparisons for the matching body and earlier fit. Select PlusOnBaphomet at weight and gain 100. Drag to rotate, Shift-drag to pan and scroll to zoom. For growth use BodySlide.

| Project | Result and remaining check |
| --- | --- |
| [#454 Merta Alternatives](reports/yuriana_1798515168408/current/project454.html) | Finger anchors reached the thigh where the reference ends at the wrist. Preserving native finger motion affected 53 shapes in 51 projects. The spike improved, though Merta's average preset near-occlusion rose from 1.032% to 1.191%. |
| [#592 Nordplate Boots](reports/yuriana_1798515168408/current/project592.html) and [#435 Wolf Legging](reports/yuriana_1798515168408/current/project435.html) | Average preset near-occlusion fell from 7.926% to 0.152% and 6.704% to 0.184% respectively. Check upper thighs on Plus. |
| [#572 Imperial Collar](reports/yuriana_1798515168408/current/project572.html) | One of nine collar updates. The score fell from 5.54% to 0.06%. Use Collar focus. The Stormcloak Scarf trial was discarded. |
| [#662 Bikisguard](reports/yuriana_1798515168408/current/project662.html) | Rear layer crossings on full Plus fell from 5,794 to 103 sampled points. Front crossings at Prey 100 fell from 534 to 26. The sides and underside still clip and the peak edge warning increased. |
| #241 Ebony Skirt and #42 Blade Abs 2 | Grey accepted the skirt. Blade Abs 2 at Vore Prey Belly 100% remains a useful growth check. |

See `cleanup/gl.png`, `Nordplate.png`, `Wolf.png`, `Collar.png` and `Bikisguard.png` in the cleanup folder for close-ups. The earlier `shortlist.png` predates cleanup.

### Reproduce the saved outfit merge

Run from the project root with the same inputs and a fresh destination. `current-plan.json` applies the calf groups followed by the cleanup groups and the final Nordplate refinement. `final-plan.json` and `final/` are the pre-cleanup baseline. The older `pack/` predates Wolf. A fresh conversion can use the outfits array in a copy of `current-plan.json` with prefix `DV Y - `. Fresh runs read the current saved zaps and use current fitting code.

```powershell
$r = 'reports\yuriana_1798515168408'
python -B pack_merge.py "$r\current-plan.json" "$r\recheck"
python -B batch_review.py "$r\recheck" "$r\final" --views 435 454 572 592 662
```

## BodySlide review installs

Grey prefers each future BodySlide preview packaged as a separate MO2 mod, enabled at the bottom of the active profile's left-pane mod list, directly above Overwrite. Keep the preview's projects, group and review presets together in that mod. Grey handles MO2 refresh.

Reuse the existing WinterOnBustier and PlusOnBaphomet presets for reviews unless a distinct preset is necessary. Include a group-linked Prey 100 preset for reviews that test belly growth. Use full Plus with Vore prey belly at 100 on both weight endpoints. The Huntsmen review mod and ZIP include `#DV Huntsmen - Prey 100`. Provide close-up views of standalone accessories on the matching body. BodySlide alone can hide intersections with the wearer.

The current four-outfit `DV Batch 7 - Review` is in JOJ's Overwrite folder. Check `reports/bodyslide_review_20261228_213331_498500/manifest.json` for the specific files before replacing this preview. Copies left in Overwrite take priority over the mod.

Skip outfits already covered by hand conversions when picking review cases. In particular, Grey uses another author's DV BD+ Imperial Heavy. The screenshot of the side gap does not justify tuning that unused variant.

## Earlier pilot and outfit checks · 2026-12-28

70 tests passed. All new files are offline under `reports/fit_review_1798512691114/`. Compare `verified/index.html` with the three before/after PNGs in the parent directory. The viewers use `baseline` for the earlier fit with the same current zaps. No changes to the installed preview, mod list or BuildSelection.xml. The three-project ZIP shares the existing Batch 7 namespace.

* Imperial Light. Grey accepted Winter and the belt under the skirt. Pulling the strap back introduced skin breakthroughs, so retain its motion and raise only the fitting crowns. Projected strap coverage fell from 54% to 20% on Plus and 17% to 16% on Winter. The strap and belt records match the baseline.
* Bone Priest Blue. The saved base and preview agree on TorsoBandages and TopWrap on, Bra off. The prior bandage warning no longer applies. The asymmetric folds exist at rest. The lower cloth's full Plus fold count fell from 488 to 420, with sharp folds and underside clipping still visible. The next normal warning is piece 342 from below with BVoreL at 100%.
* TERA Archer. No saved overrides. At 140%, shallow intersections fell on each side alone and together. With both sides active the stretch diagnostic rose from 759 to 768 faces. The existing Giant Belly 100% warning from below remains. In-game motion is unverified.
* `pilot` repeated all nine exports, zero errors and the same four review projects. Only the Imperial Light and Steel Pauldron OSDs changed from `batch_20261228_211734_061200`. The final tighter side correction was rerun in `verified` for the review set and `steel` for Steel Pauldron, the only affected pilot project. Use `steel` for its latest output.

## Pilot history

The original pilot covered nine 3BA outfits. The four builds below predate the endpoint default fix.

| Build | Folder under `reports/` | Status |
| --- | --- | --- |
| 5 | `batch_20261228_090755_839567` | Nine outfits in MO2, earlier visual baseline |
| 6 | `batch_20261228_092707_452769` | Nord Plate only in MO2, rear belt passed user review |
| **7** | **`batch_20261228_095513_223505`** | Full nine, offline verification, ZIP in workspace only |
| 7 subset | `batch_20261228_095836_506016` | Plate and Blades rerun matched the full run's NIF, OSD and OSP bytes |

Batch 7 passed 53 tests. Compared with Batch 6 for Plate and Batch 5 for the rest, only two pieces changed. Plate's upper strap bend fell from 56% to 13% of its span on full Plus. A five-vertex tip of Blades' lower armor disappeared beneath the left breast. Both were checked on exported meshes. Grey waived another BodySlide check for these fixes. Grey handles MO2 refresh. Avoid building two versions to the same game path.

**After Batch 7.** Batch fitting, scoring and new comparisons now apply omitted OSP slider defaults at each weight endpoint. The Imperial Light check (`reports/parity_light_20261228_115924_769692`) moved the low-weight Winter and Plus bodies by up to 0.72152 units. Shared fitting can also change garments at high weight. Native BodySlide parity remains unverified.

**Tucked belt follow-up.** Grey confirmed Imperial Light's belt belongs under the skirt. The geometry rule restored only the belt to transfer in `reports/inner_band_20261228_204545_459094`. The other pieces matched the parity rerun. Open `belt.html` there for the comparison. The highest stress warning moved to the belt at 150% Vore Prey Belly from behind (8.3% for the whole outfit). A separate in-memory skirt-off check retained normal fitting. No other saved Batch 7 pilot mesh met the neutral rule. The targeted ZIP is local and shares the Batch 7 namespace.

## Earlier offline checks

65 tests passed. External OSD providers now follow the portable MO2 profile. The geometry reports compare final meshes against transfer and are advisory. No runs below were installed. All use the Batch 7 preview namespace and must stay separate.

* `reports/batch_20261228_211734_061200` contains a full pilot and viewers against the earlier Batch 7 fit. Nine exports, zero errors, unchanged source hashes and zaps, the same four projects for review and three stress-only warnings. The Wench dress used CBBE 3BA's external OSD.
* `reports/batch_20261228_211653_152320` contains the earlier two-project check. Imperial Light and Wench NIF, OSD and OSP files matched the full pilot. See `strap-stages.png` and `strap-fittings.png`. The chest strap covers roughly 17% of the projected fitting area on full Winter and 54% on full Plus after fitting, versus 0% for both at transfer. See the later fitting adjustment above.
* `reports/batch_20261228_212015_448702` contains ten additional 3BA projects with viewers against `reports/batch_20261228_212242_168924` (transfer). Input manifest is `reports/additional_20261228_212015_444245.json`. Zero build errors, seven review items. Start with Bone Priest Blue's torso bandages at full Vore Prey Belly. Two further candidates with partial body meshes, Knight Errant and Ashlander Seer, were excluded during preflight. This run covered only 3BA.

## Next pack

1. Use geometry-based rules across outfits. Prioritize visible breakthroughs, detached straps and spikes over hidden body intersections. Preserve native controls, zaps and preset visibility. Recheck the saved selections when comparing runs.
2. Use [pilot/inputs.json](pilot/inputs.json) for exact inputs. Cases 0–1 add WGXXL 1.1 to Bustier XL and Baphomet Plus. Cases 2–3 are distinct merged 1.00x profiles. Case 4 is experimental WG PLUS. Never add Winterweight twice. Typical Devourment growth is 40–100%, with 150% for stress checks.
3. Run `python -B batch.py pack.json --brief` on Windows with Python, NumPy, SciPy, Node and bundled Nifly. Start with a small representative manifest. Check output collisions before scaling up. Use [targeted reruns](README.md#large-packs) for each shared fix, then recheck the pilot.
4. Read the brief output first. Inspect one example per recurring issue. IDs refer to successful projects in that run. Build errors are separate. Use `triage.json` for detail and open individual views only when needed.

**Existing warnings.** Four pilot projects were flagged before and after Batch 7. Vore Prey Belly at 100% flagged Cassandra front, Wench side and Plate side. Marika flagged a below-view comparison during weight loss. These are projected scores. Transparency can distort them. Blades, Imperial Light and Steel Pauldron had stress-only warnings. No new issue group appeared.

## Archive and dependencies

* Older reports and experiment notes are indexed in [archive/README.md](archive/README.md). Read the archive when you need to reproduce a specific historical case.
* Batch still imports `stage1.py`, `stage2_imperial.py`, `stage3.py`, `imperial.py` and `cassandra.py`. It uses `robe_visibility.cjs` and `stage1_view.html`. These files, the rest of the code, and all fixtures and tests remain at their original paths.
* The four builds listed above remain under `reports/` with their evidence. Git ignores batch folders. The preview ZIP contains only mod files.
