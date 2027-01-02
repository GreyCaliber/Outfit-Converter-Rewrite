# Rewrite handoff · Fashions of the Huntsmen · 2026-12-29

Use [Large packs](README.md#large-packs) for commands and [pilot/inputs.json](pilot/inputs.json) for the reference and presets. Convert original BodySlide sources to Devourment 3BA. Keep the sibling pipeline and DV Bench separate. Their outputs are comparison material only.

## Huntsmen review setup · paused

Grey left the numbered BodySlide observations in the chat alongside [the original screenshot](C:/Users/Grey/Documents/ShareX/Screenshots/2026-12/BodySlide_uuXE7QPNb2.png). Read the message and screenshot together when resuming. The observations have not been interpreted or acted on. The screenshot crop omits the outfit selector.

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
