# Devourment 3BA garment inspection

**Start with [HANDOFF.md](HANDOFF.md)** for the installed Yuriana OBody version, before-and-after views and open issues. For multi-set OSPs start with [Large packs](#large-packs). See the [archive index](archive/README.md) for earlier experiments and reports.

## Drag and drop

Close MO2 for automatic installation. Drag one or more **original mod folders directly under the configured JOJ mods directory** onto [Convert Outfits.bat](Convert%20Outfits.bat). Each folder needs `CalienteTools/BodySlide/SliderSets`. The launcher uses Python on PATH, NumPy, SciPy, Node and bundled Nifly. It leaves originals alone. Keep them enabled for textures, plugins and other assets.

Each successful folder becomes `[NoDelete] DV <mod name>` at the bottom of the active profile's left pane, above Overwrite. The last successful folder has highest priority. In BodySlide filter by `DV <mod name>`. Project names have a short stable prefix unique to the source folder. Check **Build Morphs** and build one version per destination. The BAT installs BodySlide projects only. It does not build game meshes or create presets.

* If MO2 is open during installation, close it and drop the printed `reports\drop_<timestamp>` folder onto the same BAT. Resume one report at a time. Start over from the original folder after changing code or presets.
* Start with `issues.json` for exclusions that need attention. `skipped.json` also lists first-person outputs and bare hands or feet kept original. `repairs.json` lists automatically recovered OSD providers and empty slider references removed from the working copy. Eligible sets can still install. Check for shared game paths across different mods separately. A worker failure withholds the whole folder. See `failure.txt`, group logs and `pack/group*/errors.json`.
* Each `ready_*` folder holds the review index, project files and ZIP. Before installation the launcher saves `modlist.before.txt`. A managed replacement retains the previous output under `previous-mod/`. Existing hand conversions, edited outputs and updates that would drop project files are blocked. Keep `dv-rewrite.json` in managed mods.
* The launcher recognizes common CBBE and 3BA body targets. It checks neutral geometry before applying zaps. For partial bodies it fits clothing to CBBE 3BA's SE 3BBB Amazing reference, then exports and audits the original body fragment separately. Eligible standalone accessories use the same virtual reference. Use a curated manifest for custom references or a specific subset of variants, including the existing Yuriana pack. CBBE conversion preserves the original mesh and physics weights.

* For a shared game path the launcher keeps each eligible variant as a separate project. Open `variants.json` in the drop report for the output paths and exact project names. Choose **one per path** during Batch Build. The launcher does not choose a default.
* For supported standalone gauntlets and footwear, the launcher checks hand and foot labels against their neutral position. It preserves matching shapes with their native slider records and zaps while fitting the surrounding clothing. Check the assembled result in BodySlide. Offline scores use the virtual reference, which ends at the wrists and ankles. Pure hand or foot replacers are excluded.

Optional checks from PowerShell, replacing the example folder as needed.

```powershell
$mod = 'D:\Modlists\JOJ\mods\Knight - Errant Armor Set (HDT-SMP) - 3BA'
python -B drop_mods.py --scan "$mod"
python -B drop_mods.py --offline "$mod"
```

### Rear layers at large sizes

Fresh fits automatically check overlapping rear panels in groups of two to six. The converter estimates their order on the neutral mesh and checks whether the innermost panel overtakes its cover on Plus. It adjusts the outer pieces together through existing AppleCheeks and SSBBW3 body records. For full garments extending above 95 mesh units, the correction fades between neutral heights 78 and 88, keeping the upper section fixed. Ambiguous order, missing drivers, partial zaps on candidates, excessive motion or insufficient improvement leave the original fit in place. Start a fresh run to use this pass.

For accepted edits, see `fit.<piece>.rear_stack` in the project report. The first cover lists the stack from inner to outer. Scores count exposed reversals summed over five rear angles for each pair in combination order (AB, AC, AD, BC, BD, CD for four layers). Transparent faces count as solid. Review the rear and both sides on Winter and Plus for exposed lining or floating trim. Add Prey for garments that wrap around the belly. The pass leaves growth sliders unchanged.

When a narrow inner garment still breaks through a full dress after a two-piece rear fit, the converter also checks for shallow contact from behind. It adjusts the outer AppleCheeks record locally and keeps the change only if the combined crossing count drops at least 40% without worsening either preset's total. Inspect `rear_stack.lining.scores` for the before and after counts. The underlayer is unchanged.

If narrow strips remain visible, a second check samples vertices, edge midpoints and triangle centers from behind and both hips. It adjusts the outer AppleCheeks and SSBBW3 body records, keeping the center seam together. The same acceptance checks apply against the previous fit. See `rear_stack.lining.edge_scores` for this step. Inspect close to the waist and below the center seam on Winter and Plus.

For two rear panels, a narrow lining beneath a full garment can qualify even with a median rest gap above 0.30 and at most 0.40 mesh units. Every sampled rear lining point must be covered with more than 0.05 clearance on the neutral grid, with at least 80 samples and no exposed reversals across five neutral views. All usual movement and gain checks still apply.

The underbust pass runs after the rear and Prey fits. It requires one intact panel spanning the upper abdomen and bust. It measures exposed skin at Winter and Plus weights 25, 50, 75 and 100. Only nearby garment faces receive support. Open edges stay fixed and UV splits share movement. Paired Breasts and BreastGravity2 edits cancel at full Plus to preserve the growth calibration. Other presets and mixed growth poses can respond differently. The `underbust` log records exposed samples at 27 degrees in that weight order, checks at 0 and 43 degrees, and the edge guard. Alpha textures are unscored. Inspect intermediate weights from below, especially around low necklines.

For residual waistband strips at full Bustier XL gain, the fit checks the hips at higher resolution after the side correction. It keeps a local outer AppleCheeks adjustment only when the XL crossing count drops by at least 60% and neither Winter nor Plus worsens overall. If ten or more XL samples remain, it tries one more correction using all three poses under the same cumulative movement limit and improvement checks. See `rear_stack.lining.waistband` for counts before the first step and after the last accepted step.

### Prey belly clearance

Fresh fitted conversions check the visible belly on full Plus. The converter considers one to eight moving garment pieces with existing Vore prey belly records. It skips a hidden belly, partially zapped moving panels, groups where every moving piece uses alpha, and projects already handled by the dedicated panel or tunic belly correction.

The check compares the frontmost garment with the body across six angles. It counts skin up to eight mesh units ahead of a garment in the expanded belly region. This depth cutoff limits false hits through open designs. The leading piece needs at least 2,000 samples and at least 150 blocked samples covering 3.5% or more of that piece's sampled region. Deep, widespread clipping gets extra front clearance and local edge limiting.

The pass accepts the pieces together only when blocked samples fall by more than 45% at Prey 100 and the checks at 40, 100 and 150 stay within the visibility, seam and stretch limits. Only garment Prey records change. In the project report, `fit.<piece>.prey_clearance.blocked` lists before and after counts for the entire outfit on the leading piece. These projections treat transparent triangles as solid. Check the textured front, sides and underside in BodySlide, particularly on open outfits. Use a new drop to apply this to older conversions.

## Batch 7 · Local fit checks and compact batch review

Use this path for the pilot or small manifests with unique output filenames. The batch pass uses one algorithm across all nine pilot projects. No project or piece names, mesh hashes or numbered vertex references select the fitting behavior. The previously tuned builds are separate benchmarks.

```powershell
python -B -m unittest discover -s tests
python -B batch.py --transfer
python -B batch.py
python -B batch_review.py reports\<fit_run> reports\<transfer_run>
```

The first batch command is only needed for side-by-side viewers. The second creates the BodySlide mod, ZIP and scores on its own. Run the review command with only the fit folder for a compact searchable index without the large HTML mesh previews. Open `index.html` in the fit folder. The full viewer compares the transfer and the serialized fit using the same body, then shows the fitting without the body. You can substitute the previous fit folder for the transfer folder to compare two builds with matching sources. If the saved zaps changed, both columns use the new selections, including linked toggles. An earlier hidden piece may only have transfer motion. The index scores still compare against transfer. The saved projects have the **DV Batch 7 - Preview** group. Only build one version of a given outfit because earlier versions have the same game destinations.

For a different list use `python -B batch.py path\to\manifest.json` and optionally add `--transfer` after the file name. Use an `outfits` array of objects with `osp` relative to the configured mods folder and the exact `slider_set` from the OSP, as in `pilot/inputs.json`. Reference, presets, groups and MO2 root still come from the pilot configuration. Use the grouped runner below when several sets share an OSP. Ordinary batch runs share the Batch 7 preview namespace. Keep its named groups and outputs separate from other runs. The runner logs individual failures in `errors.json`, keeps processing other projects, and withholds the ZIP when errors remain.

### Large packs

Run from the project root on Windows with Python, NumPy, SciPy, Node and the bundled Nifly dependency. Put the manifest in a new JSON file. The example uses `reports\pack.json`. The runner uses a sibling folder with the same stem and processes up to eight projects per group.

```powershell
python -B pack_run.py reports\pack.json --prefix "DV Example - " --jobs 2
python -B pack_merge.py reports\pack\plan.json reports\pack_ready
python -B batch_review.py reports\pack_ready --brief --limit 3
```

* Use a unique Windows filename prefix. By default each OSP takes its filename from the source NIF. For conflicting basenames the launcher sets `unique_osp` to true. For collisions inside ShapeData it sets `unique_folder` to true. Both derive stable names from the slider set. In a manual manifest, mark every member of a shared destination with the same `variant_output` (case-folded OutputPath/OutputFile with forward slashes). Merge still rejects unmarked conflicts and duplicate assets.
* Add `--resume` to the first command after interruption. A matching group must have project assets, review files and matching source hashes and providers. New workers also save SHA-256 hashes for each OSP, NIF and OSD. Older groups lack these output hashes. Incomplete groups get a new attempt folder. Changes to fitting code or preset fixtures require a fresh run.
* Merge into a new folder. Merge checks recorded inputs, the active BuildSelection and external OSD providers, project identities and output conflicts. Only referenced project assets and the generated group enter the archive. Check existing game destinations in MO2 before enabling a preview. The commands leave MO2 and game meshes untouched.

#### Manifest options

Each entry in `outfits` needs `osp` and `slider_set` as in [pilot/inputs.json](pilot/inputs.json). Omit unused options.

| Field | Use |
| --- | --- |
| `body_source` | For a standalone accessory, supply a nested object with the original matching body's `osp` and `slider_set`. The body supplies the fitting and review surface. Only the original accessory shapes are exported. Fingers anchored to a thigh below the wrist retain native motion. |
| `partial_source` | Supply a full matching source body entry for an outfit with an embedded body fragment. Keep the fragment in the exported project. |
| `body_target` | Select a nonstandard embedded body by its OSP shape target. Verify its correspondence separately. |
| `calf_fit` | Set to `true` to check leg clearance, fading near the ankle and thigh. |
| `accessory_fit` | Set to `true` for a second pass on thigh panels or small collars with an edge limit against transfer. |
| `tunic_fit` | Set to `true` for a long outer tunic over a separate lower layer. Check rear layer order and the expanded belly. Inspect the sides and underside manually. |

#### Review and targeted reruns

```powershell
python -B batch_review.py reports\pack_ready --select 2 3
python -B pack_run.py reports\pack_ready\selected.json --prefix "DV Example - " --jobs 2
```

The selection uses one-based IDs from that run. Edit the selected entries before running them if you need different fit options. To incorporate the rerun, copy the original plan next to it, append the new group paths to a `reruns` array relative to the plan, and update the corresponding `outfits` entries to the final options. For this example the first rerun path is `../pack_ready/selected/group001`. Merge the updated plan into a fresh folder. Reruns apply in list order. Only the three fit switches above may differ in a source entry. The source files, saved zaps, providers and output paths must agree.

For a small list without shared OSP filenames, `python -B batch.py pack.json --brief` runs a single batch with compact output. A standalone batch can also rerun a selected manifest under the Batch 7 prefix. Read `errors.json` and individual error traces if projects fail.

* `python -B batch_review.py reports\pack_ready --brief` reuses saved scores without loading meshes. It can also inspect a worker folder with saved progress. Recheck when the worker finishes.
* `triage.json` records IDs, repair information, warnings, transparency reminders, 150% peaks over 5% and errors. The highest view through 100% names the largest contributor to near-occlusion. The percentage covers the whole outfit. Transparency and a 150% peak alone are reminders. Regression checks include stress poses.
* `review_queue.json` contains flagged projects. Inspect a representative example before changing shared rules. Projection scores can mislead on tiny accessories, transparent areas and intentional openings.
* `python -B batch_review.py reports\updated reports\pack_ready --views 2 3` writes a full searchable index with interactive comparisons only for those IDs. Use two completed runs with matching source files. Omit `--views` to generate every viewer. Running the index command without the comparison folder replaces the index with an unlinked summary. For standalone items the viewer reloads the matching body and checks its source hashes.

### Advisory geometry checks

The batch compares each visible piece after export and readback with that piece's uncorrected transfer at the same 29 poses and saved zaps. These measurements do not change meshes, block packaging or add entries to the visual review queue. Open **Geometry peaks** in the review index or read `geometry` in `triage.json`. Each peak names a piece and pose. The `normal` group includes preset blends, loss and growth through 100%. The `stress` group covers 150% growth.

The linked `geometry<number>.json` records only poses with findings, using the original zero-based mesh indices. For each pose, `views` reports projected area, visible pixels and near-occlusion for the whole piece across five angles. A hidden triangle can trigger a finding even on a visible piece.

* `edge` measures the excess beyond the ordinary fitting allowance in mesh units. For each edge, take the positive part of length minus twice the rest length. Compare the final excess with both the transfer excess plus 3 and the piece's largest transfer excess times 1.12 plus 0.5. Special repairs can deliberately redistribute length.
* `seam` reports increases over 0.0001 units between the first vertex of a coincident group and each other active member. Both edge and seam entries give the count and the worst vertex pair.
* `fold` marks triangles sharing a two-face edge whose normals start less than about 70 degrees apart at rest and end more than 100 degrees apart. `stretch` marks collapsed triangles and those stretched over four times as much in one principal direction as the other. Both skip triangles with rest area at or below 0.02 square units. Counts are newly affected triangles in this pose, with one example face and totals before and after. These definitions are independent of the older converter's judge.

### What the pass does

* Isolate the requested set inside a multi-project OSP. For external OSD files the portable MO2 instance checks overwrite first, then enabled mods in the selected profile's `modlist.txt` from top to bottom. Each project keeps its provider through export and audit, records the winning paths in `external_osds` and embeds referenced records locally. When an external hand or foot OSD is absent for a standalone item, check the original mod for at least two distinct local OSDs with identical geometry, transforms, slider assignments and requested record bytes. Refuse conflicting records. Record the provider in `recovered_osds` and fingerprint the evidence. Other missing providers still block the project. Standalone fixtures without a ModOrganizer.ini still require one unique match. Explicit source projects continue to use the manifest paths.
* Handle translation, proper rotation and positive uniform scale. Convert rest points and displacements into a shared coordinate system, then return changed displacements to the original skin coordinates. Preserve the original NIF and unchanged records. Allow float32 round-trip error for transformed displacements. Reject shear, reflection and invalid scale.
* Inspect shapes containing “Body” outside recognized body targets. Preserve untextured virtual body helpers, check garment textures and proximity to the reference, and flag ambiguous skin for review. Treat first-person names and output paths as original-only, including a standalone 1st suffix.
* Ignore an empty external Hands or Feet data element only for ordinary sliders with a matching record name and populated data for another target. Keep the slider and its populated records. Empty zaps and other ambiguous references still fail.
* For offline fitting, scoring and comparisons, fill missing preset sliders from the project's exported OSP defaults at each actor weight endpoint. Explicit values, including zero, take precedence. Resolve base and merged presets independently before interpolation. Additive profiles apply Winterweight once to the resolved base. Each project's `pose_defaults` in `build.json` records nonzero percentages for supported position sliders, including hidden controls. Both viewer columns use the current project's defaults. Regenerating a viewer leaves previously saved scores unchanged.
* Read saved zap selections, including linked hidden toggles. Original, Rewrite and earlier stages supply defaults in that order, followed by Batch 1 through Batch 7 in ascending order and then the requested pack prefix. Transfer shared body motion, handle coincident alternate bodies, and preserve hidden NIF utility shapes. Only pieces visible with those choices get the extra clearance pass. A different zap combination can expose transfer-only pieces.
* Sample vertices, face centers and extra points on wide triangles. Fit a shared set of slider edits from the preset poses, taper changes far from the body and diffuse abrupt neighboring corrections. Check seam gaps and edge extension at 29 sampled poses. Reduce ordinary edits and growth edits separately if an edge exceeds its budget. The growth pass covers Giant Belly, Vore Prey Belly and left and right Breast Vore.
* Look for narrow center sections with two attachment points on a visible mesh. The left and right Breast Vore reference fields locate the chest in the neutral mesh. Carry slider motion between the two ends, with extra curvature for long edges. Recheck seams and edge growth at all 29 poses. The pass skips uncertain shapes, including connectors without two supports in the same mesh.
* In `fit` under each piece, `bridge.front_percent` records the percentage of projected center pixels visible against skin before and after the proposed change, at full gain and actor weight for each preset. This front view includes deep occlusion. Require a gain of at least five percentage points on one preset, positive mean improvement and no drop over two points. A `skipped` reason means the previous fit was retained. Check attachment, thickness and texture stretch visually. Other garment layers are excluded from this measurement.
* Project active body vertices onto the outer triangles of each mesh at the chest, hips and back. A breakthrough in a triangle lifts the surrounding vertices together. The neutral search regions assume the 3BA reference frame. A separate rule carries long, narrow rear panels over the seat and limits folding caused by opposing leg motion. Both changes affect ordinary slider offsets only. The `exterior` entry reports peak contact counts by region, the drape vertex count where applicable and the result of another seam and edge check. These are internal measurements before final rendering.
* Check narrow side straps directly against skin triangles. A strip can slip between body vertices and escape the previous test. For a long hanging back panel, carry most of the seat expansion to the hem so the free fabric hangs nearly vertically in the static preview. This changes ordinary slider offsets. The original physics weights and collisions still determine movement in game.
* For thin horizontal upper straps, measure how far the midpoint falls behind the line joining the ends. When that exceeds 30% of the span, move transverse sections together, preserve the attachment points and check seam gaps, edge lengths and front visibility. The `upper_bands` log reports bend as a fraction of span.
* For small waist-panel tips emerging through an overhang, test a view from below. Require a buried ring of neighboring vertices and exposed skin around the spot, accounting for other active layers. Apply a short inward correction and check the result. The `overhang` log reports the calibration index and signed depth. These local checks use ordinary sliders and assume opaque triangles.
* For overlapping garments, compare the neutral surfaces from above at the collar and from each side at the hips. Require a consistent outside layer across at least 98% of the shared samples. Fit from the inside out and check the resulting seams and edges. The `layers` entries in `build.json` record shallow overlap sample counts before and after each proposal by projection axis (3 above, 1 and -1 from the sides). Keep the previous fit for ambiguous pairs, very small contacts or insufficient improvements. The layer check uses solid triangles, so inspect cutouts and transparent pieces visually.
* Check the rear waist from an elevated angle after the collar and side passes. Sample the outermost visible fabric against the body to catch skin emerging under a sloping waistband. For substantial contact, adjust ordinary sliders along the viewing direction and resample once. Both steps share a single edge budget. The `rear_waist` field records contact counts per calibration pose and acceptance. These samples cannot detect an opening with no garment triangle across it.
* When one short upper waistband spans the back, has a deeply tucked inner edge and overlaps another visible piece, measure the outer face against both the body and the underlying garment. Allow small outward adjustments at tight weights and inward adjustments where the belt floats. Keep the change only when the largest median gap drops by over 0.1 mesh units and projected contact counts never rise on the sampled poses. The `rear_belt` field lists calibration counts followed by full-gain checks at actor weights 25, 50 and 75 for each of the first four presets. Poses with insufficient overlap are omitted. This single elevated view cannot guarantee contact at every angle.
* Preserve tucked waistbands under longer opaque garments. Four outward views test how much of a short band lies underneath the same outer piece, weighting triangle centers by neutral area. Require at least 95% coverage at rest and 90% in each direction. Restore the band's transfer motion only if it keeps at least 75% coverage at every pose, never reduces coverage and gains at least ten percentage points on average. The `inner_band` log lists coverage fractions before and after restoration for calibration poses followed by the 29 checks. The other pieces keep their final fit. Rerun the conversion if you disable the covering garment in BodySlide. Changing a zap after export cannot switch the band's motion.
* On a successfully bridged strap, look for paired open fittings that sit over it at rest. When the strap breaks through both, raise the fitting crowns with ordinary sliders while pinning the open rims. The `fitting` log gives the median projected strap depth relative to each fitting before and after adjustment. Positive values indicate a breakthrough.
* On a long hip wrap or full upper panel, probe moving skin at garment vertices and triangle centers for Vore Prey Belly or paired side growth. Smooth ordinary rear motion on the wrap. Skip partially zapped panels and competing layers with substantial motion. Limit the extra edge growth against transfer. The `panel.near` log counts shallow intersections on that piece alone across six views, including both sides. Require at least a 20% reduction overall and veto individual views with losses above the pixel tolerance. The upper-panel check includes both sides together through 150%.
* Compare exported garments against uncorrected transfer on the same body from five angles. Each `review` array in `build.json` contains transfer near-occlusion, transfer visible area, fit near-occlusion and fit visible area, in percent. The preset set includes calibration poses and intermediate checks. Growth overrides are 40, 100 and 150 percent on full Plus. The loss group uses the two primary profiles. Scores treat materials as opaque. They can miss deep penetration, gaps, detached straps, layer conflicts and physics. Use the index to prioritize visual checks.

The Yuriana OBody run verified 662 outfit projects and a separate matching body. Each input needs one local OSD and a compatible reference. Bikisguard is the only experimental CBBE case in that pack. Broad CBBE compatibility, OBody behavior and in-game physics remain unverified.
