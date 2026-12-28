# Devourment 3BA garment inspection

**Start with [HANDOFF.md](HANDOFF.md)** for the verified baseline, deployment status, remaining checks and archive guidance. See the [archive index](archive/README.md) for earlier experiments and reports.

## Batch 7 · Local fit checks and compact batch review

Use this path for new projects. The batch pass uses one algorithm across all nine pilot projects. No project or piece names, mesh hashes or numbered vertex references select the fitting behavior. The previously tuned builds are separate benchmarks.

```powershell
python -B -m unittest discover -s tests
python -B batch.py --transfer
python -B batch.py
python -B batch_review.py reports\<fit_run> reports\<transfer_run>
```

The first batch command is only needed for side-by-side viewers. The second creates the BodySlide mod, ZIP and scores on its own. Run the review command with only the fit folder for a compact searchable index without the large HTML mesh previews. Open `index.html` in the fit folder. The full viewer compares the transfer and the serialized fit using the same body, then shows the fitting without the body. You can substitute the previous fit folder for the transfer folder to compare two builds with matching sources. If the saved zaps changed, both columns use the new selections, including linked toggles. An earlier hidden piece may only have transfer motion. The index scores still compare against transfer. The saved projects have the **DV Batch 7 - Preview** group. Only build one version of a given outfit because earlier versions have the same game destinations.

For a different list use `python -B batch.py path\to\manifest.json` and optionally add `--transfer` after the file name. Use an `outfits` array of objects with `osp` relative to the configured mods folder and the exact `slider_set` from the OSP, as in `pilot/inputs.json`. Reference, presets, groups and MO2 root still come from the pilot configuration. Split large lists into manageable batches with unique slider set names, OSP filenames and ShapeData folders. Each run is independent and uses the same preview namespace. Keep its named groups and outputs separate from other runs. The runner logs individual failures in `errors.json`, keeps processing other projects, and withholds the ZIP when errors remain.

### Large packs

```powershell
python -B batch.py pack.json --brief
python -B batch_review.py reports\<run> --brief --limit 3
python -B batch_review.py reports\<run> --select 2 3
python -B batch.py reports\<run>\selected.json --brief
```

Use the first command for the full pack. It runs the normal fit and export, limits console output to counts and up to five errors or review items, and saves individual error traces. The second command reuses existing scores without loading meshes. It also works on a partially completed fit with saved progress. Read the final summary again when the run finishes.

* `triage.json` keeps all fitted project IDs, local repairs, warnings, transparency reminders, 150% peaks over 5% and errors. The highest view through 100% includes the piece contributing the most near-occluded pixels. The percentage is for the whole outfit. Transparency and a 150% peak alone are reminders. Aggregate checks and regressions still cover all sampled poses.
* `review_queue.json` lists fitted projects flagged for review. Inspect one representative per group before changing shared rules. Failed builds stay in the error log. Review flags are estimates, especially for transparent items and intentional openings.
* Use the last two commands to select IDs from the same report and rerun only those projects after a change. This writes a fresh preview and leaves the full pack intact. The next build reads current zap selections again. Use the same group and project names only once in MO2.

### What the pass does

* Isolate the requested set inside a multi-project OSP. Resolve unique external OSD dependencies and embed referenced records locally. Invert translation-only skin offsets for fitting, retain the original NIF and work in displacement vectors. Rotated or scaled skin transforms and ambiguous external references fail explicitly.
* Read saved zap selections, including linked hidden toggles. Original, Rewrite and earlier stages supply defaults in that order, followed by Batch 1 through Batch 7 in ascending order. Transfer shared body motion, handle coincident alternate bodies, and preserve hidden NIF utility shapes. Only pieces visible with those choices get the extra clearance pass. A different zap combination can expose transfer-only pieces.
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
* Compare exported garments against uncorrected transfer on the same body from five angles. Each `review` array in `build.json` contains transfer near-occlusion, transfer visible area, fit near-occlusion and fit visible area, in percent. The preset set includes calibration poses and intermediate checks. Growth overrides are 40, 100 and 150 percent on full Plus. The loss group uses the two primary profiles. Scores treat materials as opaque. They can miss deep penetration, gaps, detached straps, layer conflicts and physics. Use the index to prioritize visual checks.

The nine-project pilot is a preview. The source body must use the current supported naming and structure, with a single local OSD and compatible reference. Large production runs and in-game physics remain unverified.
