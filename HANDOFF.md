# Rewrite handoff · Batch 7 · 2026-12-28

Start here. For the normal workflow read only the [Batch 7 section](README.md#batch-7--local-fit-checks-and-compact-batch-review). The [original plan](PLAN.md) records earlier experiments and preset evidence.

## BodySlide review installs

Grey prefers each future BodySlide preview packaged as a separate MO2 mod, enabled at the bottom of the active profile's left-pane mod list, directly above Overwrite. Keep the preview's projects, group and review presets together in that mod. Grey handles MO2 refresh.

Reuse the existing WinterOnBustier and PlusOnBaphomet presets for reviews unless a distinct preset is necessary. Provide close-up views of standalone accessories on the matching body. BodySlide alone can hide intersections with the wearer.

The current four-outfit `DV Batch 7 - Review` is in JOJ's Overwrite folder. Check `reports/bodyslide_review_20261228_213331_498500/manifest.json` for the specific files before replacing this preview. Copies left in Overwrite take priority over the mod.

Skip outfits already covered by hand conversions when picking review cases. In particular, Grey uses another author's DV BD+ Imperial Heavy. The screenshot of the side gap does not justify tuning that unused variant. The eventual Windows workflow is to drop one or more mod folders onto a batch file, convert and add the results to MO2 automatically. Check the sibling pipeline's launcher when implementing that later.

## Yuriana OBody · 2026-12-28

**Installed cleanup** in `reports/yuriana_1798515168408/cleanup/`. Use its `installed.json` for current hashes. The earlier main ZIP predates the cleanup. Apply `Yuriana cleanup.zip` over the main mod to reproduce the update. The patch covers 51 hand and sleeve projects, two leg projects, nine collars and Bikisguard. See `changes.json`, `originals.zip` and `rerun.json`. This was a BodySlide project update only. The existing review presets and group remain intact.

The Merta spikes came from finger vertices mapped to the thigh on a body ending at the wrists. Compare `gl.png`. See `Nordplate.png`, `Wolf.png`, `Collar.png` and `Bikisguard.png` for saved comparisons. The rear layer is much clearer on Bikisguard but some side and underside clipping remains and its peak edge warning increased. The Stormcloak Scarf trial was discarded. Grey found the Ebony Skirt acceptable.

Installed `[NoDelete] DV Yuriana OBody` at the bottom of JOJ Open Papyrus, above Overwrite. The seven-item `DV Y - Review` group has Winter, Plus and Prey 100 presets. Grey handles refresh. Under `reports/yuriana_1798515168408/`, see `installed.json` and `modlist.before-yuriana.txt`. Installed `final` (662 projects) and `body` (matching full body). The three mutually exclusive SMP shirts in `optional` remain offline. Ignore `pack`, which predates the two Wolf legging reruns. Keep the original mod active. Build each output only once, including the Wench dress 4 and Cassandra paths also used by DV Bench Preview.

* The source has 683 sets. See `inventory.csv` for every decision, destination and exact garment geometry match. The main set has 136 embedded 3BA outfits, Bikisguard with a separate CBBE body target, and 525 standalone items fitted against Yuriana's original 3BA body without adding it to the accessory. Treat Bikisguard as experimental. Use the original first-person arm, hands, feet and Bikisbaton. Duplicate CBBE SE variants were left out in favor of 3BA.
* Use `final-plan.json` with `pack_merge.py` for the saved groups. Its outfits array can also be used as a fresh manifest with `pack_run.py` and prefix `DV Y - `. The main variant uses Physics for Pirate Shirts. The three SMP projects have a separate prefix and write to the same game paths as the corresponding Physics shirts.
* Start visual checks at `shortlist.png` and `calf-comparison.png`. Red and cyan mark shallow skin breakthroughs on the highlighted and secondary shapes. The leg pass improved 14 of 19 reruns. Full Plus still exposes the upper thighs in Nordplate Boots and Wolf Legging. Check the Ebony Skirt rear and the two neck accessories. For growth prioritization, inspect Blade Abs 2 at Vore Prey Belly 100%. Small pieces, seams, alpha cutouts and intentional openings can inflate percentages. OBody runtime and physics are unverified.

## Visual follow-up · 2026-12-28

70 tests passed. All new files are offline under `reports/fit_review_1798512691114/`. Compare `verified/index.html` with the three before/after PNGs in the parent directory. The viewers use `baseline` for the earlier fit with the same current zaps. No changes to the installed preview, mod list or BuildSelection.xml. The three-project ZIP shares the existing Batch 7 namespace.

* Imperial Light. Grey accepted Winter and the belt under the skirt. Pulling the strap back introduced skin breakthroughs, so retain its motion and raise only the fitting crowns. Projected strap coverage fell from 54% to 20% on Plus and 17% to 16% on Winter. The strap and belt records match the baseline.
* Bone Priest Blue. The saved base and preview agree on TorsoBandages and TopWrap on, Bra off. The prior bandage warning no longer applies. The asymmetric folds exist at rest. The lower cloth's full Plus fold count fell from 488 to 420, with sharp folds and underside clipping still visible. The next normal warning is piece 342 from below with BVoreL at 100%.
* TERA Archer. No saved overrides. At 140%, shallow intersections fell on each side alone and together. With both sides active the stretch diagnostic rose from 759 to 768 faces. The existing Giant Belly 100% warning from below remains. In-game motion is unverified.
* `pilot` repeated all nine exports, zero errors and the same four review projects. Only the Imperial Light and Steel Pauldron OSDs changed from `batch_20261228_211734_061200`. The final tighter side correction was rerun in `verified` for the review set and `steel` for Steel Pauldron, the only affected pilot project. Use `steel` for its latest output.

## Current baseline

Use this independent converter for original CBBE/3BA outfits → Devourment 3BA. The nine-project pilot covers 3BA. Original CBBE-only inputs, a 200+ pack and in-game physics still need validation. Keep the sibling pipeline and DV Bench separate. Comparisons are useful, but their outputs are unsuitable as conversion inputs.

| Build | Folder under `reports/` | Status |
| --- | --- | --- |
| 5 | `batch_20261228_090755_839567` | Nine outfits in MO2, earlier visual baseline |
| 6 | `batch_20261228_092707_452769` | Nord Plate only in MO2, rear belt passed user review |
| **7** | **`batch_20261228_095513_223505`** | Full nine, offline verification, ZIP in workspace only |
| 7 subset | `batch_20261228_095836_506016` | Plate and Blades rerun matched the full run's NIF, OSD and OSP bytes |

Batch 7 passed 53 tests. Compared with Batch 6 for Plate and Batch 5 for the rest, only two pieces changed. Plate's upper strap bend fell from 56% to 13% of its span on full Plus. A five-vertex tip of Blades' lower armor disappeared beneath the left breast. Both were checked on exported meshes. Grey waived another BodySlide check for these fixes. Grey handles MO2 refresh. Avoid building two versions to the same game path.

**After Batch 7.** Batch fitting, scoring and new comparisons now apply omitted OSP slider defaults at each weight endpoint. The four builds above predate this fix. The Imperial Light check (`reports/parity_light_20261228_115924_769692`) moved the low-weight Winter and Plus bodies by up to 0.72152 units. Shared fitting can also change garments at high weight. Native BodySlide parity remains unverified.

**Tucked belt follow-up.** Grey confirmed Imperial Light's belt belongs under the skirt. The geometry rule restored only the belt to transfer in `reports/inner_band_20261228_204545_459094`. The other pieces matched the parity rerun. Open `belt.html` there for the comparison. The highest stress warning moved to the belt at 150% Vore Prey Belly from behind (8.3% for the whole outfit). A separate in-memory skirt-off check retained normal fitting. No other saved Batch 7 pilot mesh met the neutral rule. The targeted ZIP is local and shares the Batch 7 namespace.

## Earlier offline checks

65 tests passed. External OSD providers now follow the portable MO2 profile. The geometry reports compare final meshes against transfer and are advisory. No runs below were installed. All use the Batch 7 preview namespace and must stay separate.

* `reports/batch_20261228_211734_061200` contains the latest full pilot and viewers against the earlier Batch 7 fit. Nine exports, zero errors, unchanged source hashes and zaps, the same four projects for review and three stress-only warnings. The Wench dress used CBBE 3BA's external OSD.
* `reports/batch_20261228_211653_152320` contains the earlier two-project check. Imperial Light and Wench NIF, OSD and OSP files matched the full pilot. See `strap-stages.png` and `strap-fittings.png`. The chest strap covers roughly 17% of the projected fitting area on full Winter and 54% on full Plus after fitting, versus 0% for both at transfer. This separate issue remains open. Preserve center visibility and the tucked belt when testing a correction.
* `reports/batch_20261228_212015_448702` contains ten additional 3BA projects with viewers against `reports/batch_20261228_212242_168924` (transfer). Input manifest is `reports/additional_20261228_212015_444245.json`. Zero build errors, seven review items. Start with Bone Priest Blue's torso bandages at full Vore Prey Belly. Two further candidates with partial body meshes, Knight Errant and Ashlander Seer, were excluded during preflight. CBBE-only outfits remain untested.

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
