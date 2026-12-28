# Devourment 3BA garment inspection

## Batch 6 · Stacked waist straps

Use this path for new projects. The earlier stages below are reference experiments. The batch pass uses one algorithm across all nine pilot projects. No project or piece names, mesh hashes or numbered vertex references select the fitting behavior. The previously tuned builds are separate benchmarks.

```powershell
python -B -m unittest discover -s tests
python -B batch.py --transfer
python -B batch.py
python -B batch_review.py reports\<fit_run> reports\<transfer_run>
```

The first batch command is only needed for side-by-side viewers. The second creates the BodySlide mod, ZIP and scores on its own. Run the review command with only the fit folder for a compact searchable index without the large HTML mesh previews. Open `index.html` in the fit folder. The full viewer compares the transfer and the serialized fit using the same body, then shows the fitting without the body. You can substitute the previous fit folder for the transfer folder to compare two builds with matching sources. If the saved zaps changed, both columns use the new selections, including linked toggles. An earlier hidden piece may only have transfer motion. The index scores still compare against transfer. The saved projects have the **DV Batch 6 - Preview** group. Only build one version of a given outfit because earlier versions have the same game destinations.

For a different list use `python -B batch.py path\to\manifest.json` and optionally add `--transfer` after the file name. Use an `outfits` array of objects with `osp` relative to the configured mods folder and the exact `slider_set` from the OSP, as in `pilot/inputs.json`. Reference, presets, groups and MO2 root still come from the pilot configuration. Split large lists into manageable batches with unique slider set names, OSP filenames and ShapeData folders. Each run is independent and uses the same preview namespace. Keep its named groups and outputs separate from other runs. The runner logs individual failures in `errors.json`, keeps processing other projects, and withholds the ZIP when errors remain.

### What the pass does

* Isolate the requested set inside a multi-project OSP. Resolve unique external OSD dependencies and embed referenced records locally. Invert translation-only skin offsets for fitting, retain the original NIF and work in displacement vectors. Rotated or scaled skin transforms and ambiguous external references fail explicitly.
* Read saved zap selections, including linked hidden toggles. Original, Rewrite and earlier stages supply defaults in that order, followed by Batch 1 through Batch 6 in ascending order. Transfer shared body motion, handle coincident alternate bodies, and preserve hidden NIF utility shapes. Only pieces visible with those choices get the extra clearance pass. A different zap combination can expose transfer-only pieces.
* Sample vertices, face centers and extra points on wide triangles. Fit a shared set of slider edits from the preset poses, taper changes far from the body and diffuse abrupt neighboring corrections. Check seam gaps and edge extension at 29 sampled poses. Reduce ordinary edits and growth edits separately if an edge exceeds its budget. The growth pass covers Giant Belly, Vore Prey Belly and left and right Breast Vore.
* Look for narrow center sections with two attachment points on a visible mesh. The left and right Breast Vore reference fields locate the chest in the neutral mesh. Carry slider motion between the two ends, with extra curvature for long edges. Recheck seams and edge growth at all 29 poses. The pass skips uncertain shapes, including connectors without two supports in the same mesh.
* In `fit` under each piece, `bridge.front_percent` records the percentage of projected center pixels visible against skin before and after the proposed change, at full gain and actor weight for each preset. This front view includes deep occlusion. Require a gain of at least five percentage points on one preset, positive mean improvement and no drop over two points. A `skipped` reason means the previous fit was retained. Check attachment, thickness and texture stretch visually. Other garment layers are excluded from this measurement.
* Project active body vertices onto the outer triangles of each mesh at the chest, hips and back. A breakthrough in a triangle lifts the surrounding vertices together. The neutral search regions assume the 3BA reference frame. A separate rule carries long, narrow rear panels over the seat and limits folding caused by opposing leg motion. Both changes affect ordinary slider offsets only. The `exterior` entry reports peak contact counts by region, the drape vertex count where applicable and the result of another seam and edge check. These are internal measurements before final rendering.
* Check narrow side straps directly against skin triangles. A strip can slip between body vertices and escape the previous test. For a long hanging back panel, carry most of the seat expansion to the hem so the free fabric hangs nearly vertically in the static preview. This changes ordinary slider offsets. The original physics weights and collisions still determine movement in game.
* For overlapping garments, compare the neutral surfaces from above at the collar and from each side at the hips. Require a consistent outside layer across at least 98% of the shared samples. Fit from the inside out and check the resulting seams and edges. The `layers` entries in `build.json` record shallow overlap sample counts before and after each proposal by projection axis (3 above, 1 and -1 from the sides). Keep the previous fit for ambiguous pairs, very small contacts or insufficient improvements. The layer check uses solid triangles, so inspect cutouts and transparent pieces visually.
* Check the rear waist from an elevated angle after the collar and side passes. Sample the outermost visible fabric against the body to catch skin emerging under a sloping waistband. For substantial contact, adjust ordinary sliders along the viewing direction and resample once. Both steps share a single edge budget. The `rear_waist` field records contact counts per calibration pose and acceptance. These samples cannot detect an opening with no garment triangle across it.
* When one short upper waistband spans the back, has a deeply tucked inner edge and overlaps another visible piece, measure the outer face against both the body and the underlying garment. Allow small outward adjustments at tight weights and inward adjustments where the belt floats. Keep the change only when the largest median gap drops by over 0.1 mesh units and projected contact counts never rise on the sampled poses. The `rear_belt` field lists calibration counts followed by full-gain checks at actor weights 25, 50 and 75 for each of the first four presets. Poses with insufficient overlap are omitted. This single elevated view cannot guarantee contact at every angle.
* Compare exported garments against uncorrected transfer on the same body from five angles. Each `review` array in `build.json` contains transfer near-occlusion, transfer visible area, fit near-occlusion and fit visible area, in percent. The preset set includes calibration poses and intermediate checks. Growth overrides are 40, 100 and 150 percent on full Plus. The loss group uses the two primary profiles. Scores treat materials as opaque. They can miss deep penetration, gaps, detached straps, layer conflicts and physics. Use the index to prioritize visual checks.

The nine-project pilot is a preview. The source body must use the current supported naming and structure, with a single local OSD and compatible reference. Large production runs and in-game physics remain unverified.

## Stage 4b · Optional Imperial collar

```powershell
python -B stage4.py reports\stage4_20261228_063354_884348 --collar
python -B stage3_review.py reports\<collar_run>
```

The two Imperial cloaks have pointed trim in the rest mesh. This pass pulls the tips back slightly and lifts the fabric near the fold using only the Breasts and BreastsNewSH records of Cloak-main. It requires the matching Light or Medium topology. Stage 4 and Cassandra remain available. Both Imperial versions build to the same game paths, so select one version per armor.

The review uses five close views of the collar. The score counts just the outermost cloak pixels in the crop and excludes parts covered by the gorget. Compare Stage 4 and 4b within the same run. These scores cover a different area than the full Stage 4 review.

## Stage 4 · Detail fit

```powershell
python -B stage4.py reports\stage3_20261228_061510_509308
python -B stage3_review.py reports\<stage4_run>
```

The independent **DV Stage 4 - Detail fit** group keeps the Stage 3 bodies, texture cutouts, preset compatibility and game output paths. Saved Stage 4 zaps take precedence, followed by Stage 3 and the earlier projects. Preview the versions side by side and build only one per outfit.

The Imperial skirt has a finely divided waistband above two broad rear panels. The new pass blends the band's motion toward the adjacent panel edges, leaves a small overlap on the three large volume sliders and limits inward motion at the pleat. The left and right Breast Vore controls move two strap sections and their corresponding fittings on both Imperial projects. The center bridge stays unchanged. Medium normally hides the strap. Cassandra gets local clearance under the belly on Belly, BigBelly and SSBBW3 body. Its Breast Vore controls stay at Stage 3. The code checks the mesh signatures before applying any of these pilot-specific adjustments.

The shared static review compares Stage 3 and Stage 4 on the same 191 cases as before and 24 extra Plus poses. The latter sample actor weight, gain, Giant Belly and Vore Prey Belly separately from 38 to 100 percent. Inspect the rear opening and tilted underside views directly. The area scores miss small gaps between pieces, including the belt showing through the skirt.

## Stage 3 · Optional Devourment fit

```powershell
python -B stage3.py reports\stage2_20261228_025553_013300 reports\stage2_imperial_20261228_043251_453559
python -B stage3_review.py reports\<stage3_run>
```

The first command reads the saved Stage 2 outputs and creates one separate **DV Stage 3 - Devourment** mod. Saved Stage 3 zap choices win over the Stage 2 selection chain. Use the Stage 3 group to preview. Build just one version of each outfit because the projects share game output paths.

The robe and skirts get extra room on Giant Belly and Vore Prey Belly. The robe and Imperial strap follow left and right Breast Vore separately. The robe also receives a small local allowance on the ordinary Belly slider for Plus. The band fit uses the existing topology check. Both Imperial variants receive it even if a zap hides the strap. Lift, struggle and all embedded body records stay unchanged. The build compares serialized records against Stage 2 and reports the largest difference in movement between adjacent vertices per edited slider. This measures stretch risk and cannot prove that a spike is visible.

The optional Node.js review writes per-outfit scores and a comparison.json summary. It samples 51 ordinary presets and 140 additional cases, including repeats, from five angles. Overrides set the selected control to 0, 40, 70, 100 or 150 percent while retaining the other preset values. The main comparison averages 40, 70 and 100. Mixed tests pair 70 percent growth with 40 percent lift or one struggle control. The 150 percent tests are separate. The wider camera changes the sampling resolution compared with Stage 2. Compare both versions within this review. Each pair lists mean near-occlusion and mean visible area as percentages of projected garment area. Neither measure simulates character height scaling, in-game slider stacking or physics.

## Stage 2 · TEWOBA Imperial Light and Medium

```powershell
python -B stage2_imperial.py reports\stage1_20261228_022709_292508
python -B stage2_imperial_review.py reports\<stage2_imperial_run>
```

The converter starts with both saved Stage 1 outfits. It reuses the Imperial pilot's band path, sampled panels and joint fit, limits edits to upper or lower garment controls, and gives the front gorget room above the cloak. The cloak and skirt also sample the experimental PLUS endpoints. The skirt fit penalizes large slider changes more heavily. The band mapping still requires this specific TEWOBA topology. The hidden Abs panel retains its Stage 1 motion when zapped. Optional straps and bottom pieces receive the fit even if hidden.

Saved zap precedence is Stage 2, Stage 1, Rewrite, then the original. The export records these choices as defaults in the new projects. Existing BodySlide settings stay intact. Both projects use the original armor output paths. Direct any test builds to a separate output mod.

The optional review requires Node.js and the installed DV Rewrite Imperial pilot. Open Light.html or Medium.html to compare Stage 1, Stage 2 and DV Rewrite. The default uses each project's own body. Select **Stage 1 body for all** to compare garments alone. Turn on **All geometry** to inspect the hidden pieces.

Each comparison samples 51 preset, actor and gain combinations at six angles, including repeated base poses. At each pixel the renderer compares the outermost armor layer with the visible skin. The near-occlusion percentage counts armor pixels behind the skin by at most two NIF units along the viewing direction, divided by projected armor area. It is sensitive to camera angle and misses deeper clipping, armor-on-armor overlap and floating pieces. Review the images alongside the measurements. No native BodySlide, skeleton motion or physics is simulated.

## Stage 2 · Cassandra

Use a local Stage 1 report as input. Conversion needs the original Cassandra project and its DXT5 diffuse texture. The optional comparison also needs DV Bench Preview and Node.js.

```powershell
python -B stage2.py reports\stage1_20261228_022709_292508
python -B stage2_review.py reports\<stage2_run>
```

The first command exports **DV Stage 2 - Cassandra** and checks the saved records against Stage 1. Only ten positional robe records can change. The second command reads the previous robe for comparison and generates `Cassandra.html` plus `visibility.json`. The Stage 1 body is common to all panels. The ZIP uses the original game output path, so use a separate output mod for a native build.

**Why these controls?** A diagnostic swap of just Breasts, BreastsNewSH and DoubleMelon from DV Bench recovered most front coverage on both primary full-gain profiles. Adding BigButt, ChubbyButt and Butt recovered most lost rear coverage. The exported candidate derives all movement from Stage 1. It also uses Belly, ChubbyLegs, AppleCheeks and BigTorso to cover nearby panels. No previous robe records feed the export.

**How it works.** Sample opaque vertices, edge midpoints and triangle centers against the nearest body triangles across four calibration poses. Spread the contact mask over nearby connected vertices and shared seams. Add a small outward allowance where a selected slider already moves the fabric. Each unit of slider weight contributes at most 0.15 NIF units of additional motion. Stronger settings accumulate proportionally. The robe's rest shape, body, rig, texture coordinates and independent Devourment controls stay unchanged. This selection of drivers is specific to Cassandra.

**How to read the comparison.** Each key is case index / actor fraction / gain fraction. The five camera views use the robe's cutout texture. `percent` is the share of the projected robe visible with the body present. `near` counts projected robe pixels hidden behind skin by up to two NIF units along the viewing ray. Divide by `area` for the near-occlusion fraction. A distant layer can obscure fabric by design, and expanded fabric can increase coverage while floating away from the body. Inspect the signed loss cases, lower rim and side views as well as the totals. The 51 pose selections include repeated endpoints across profiles.

## Stage 1 · Transfer only

Run `python -B stage1.py` and then `python -B stage1_view.py reports\<run>`. Each export creates a new local directory. The **DV Stage 1 - Transfer only** ZIP contains separate projects for Cassandra, Imperial Light and Imperial Medium. Their game output paths match the originals. Use a separate MO2 output mod for builds. The exporter leaves the live modlist and BodySlide settings alone.

The source NIF bytes, partitions and rig are preserved. Each embedded main body samples Devourment motion on its own vertices. Matches within 0.001 NIF units snap to a reference vertex. Other vertices use barycentric coordinates on the nearest rest triangle. A garment point follows its authored motion plus the difference in body displacement sampled at its fixed anchor. New controls start with zero source displacement. Coincident seam vertices share anchors. There is no smoothing, clipping correction, strap reconstruction or pose fitting.

The exported Imperial projects use the reference CBPC defaults. The new project defaults reflect the saved zaps, with Stage 1 choices taking precedence over the rewrite and then original outfit choices. Future changes to those defaults require a new export. Existing UV and auxiliary records are retained except for invalid indices. These are standalone transfers of the main body, not replacements of auxiliary parts. TEWOBA Medium's remaining upper cloak data may still have inaccurate source correspondence.

The three offline HTML viewers compare the original, saved conversion and the same converted garment over the full reference body. The right panel is a diagnostic comparison only. Amber represents the body. Check the rear skirts with Baphomet Plus, and the Light strap from the side with Bustier XL. Cassandra has a texture cutout toggle. Missing preset keys use zero, independently of native build defaults. Physics, runtime refits and the game's materials are outside these previews.

`build.json` records source fingerprints, active zaps, transfer distances and saved motion checks. `reference_check.json` samples displacement back at all 22,906 reference vertices for each full-gain case in manifest order. These errors measure reproduction of reference motion. They cannot establish garment clearance. Local Stage 1 reports are excluded from Git.

## Imperial rewrite pilot

The [Imperial Light](reports/imperial_20261227_221352_784775/Light.html) and [Imperial Medium](reports/imperial_20261227_221352_784775/Medium.html) viewers compare the source, DV Bench and the saved rewrite on a shared camera. Start on Bustier XL at 100% gain. Switch to **Collar**, then toggle both cloak pieces off to isolate the gorget. Select **Waist** and **Back** to check the skirt. Drag, zoom and toggle pieces on all three versions together.

The [BodySlide project ZIP](reports/imperial_20261227_221352_784775/DV%20Rewrite%20-%20Imperial.zip) contains a separate **DV Rewrite - Imperial** group. It needs the original mod for textures and game records. The projects have unique names and ShapeData directories. Their **output paths are the standard Imperial armor paths**, so direct test builds into a separate MO2 output mod. No projects have been installed or built in MO2 by this script.

### Reproduce

```powershell
python -B -m unittest discover -s tests -v
python -B imperial.py
$run = Get-ChildItem -LiteralPath .\reports -Directory -Filter 'imperial_*' | Sort-Object Name -Descending | Select-Object -First 1
python -B verify_imperial.py $run.FullName
python -B imperial_view.py $run.FullName
```

The converter reads the two original TEWOBA sets and the main Devourment reference. The viewer alone reads the prior pipeline's output. Each run writes to a new folder. The [build manifest](reports/imperial_20261227_221352_784775/build.json) identifies added controls, source hashes and discarded out-of-range indices.

- The converter retains the outfit's embedded 3BBB topology, original rig and existing body controls. It transfers 24 additional controls from the Devourment reference using nearby vertices. This approximates the target on the embedded body. The NIF is byte-identical to the source.
- It fits connected garment regions across the two gameplay profiles and both merged stress tests. A regularized least-squares solve translates pose adjustments into shared slider deltas. Shoulder pieces preserve the neck rim. The skirt is sampled inside its triangles. Coincident garment vertices receive common corrections.
- This is an Imperial-specific pilot. The strap uses the four corners of each cross-section and their order along the original band to wrap around the chest and meet the fittings. Its vertex mapping is protected by a mesh hash. This part requires generalization before applying it to another outfit.
- Both staged copies exclude 224 out-of-range indices in an auxiliary Innieoutie record. Medium also excludes six invalid upper-cloak NippleDown rows and stale whole-shape zap indices. The remaining partial morph data may still have incorrect correspondence. All in-range zap data is preserved.

### Current evidence

The [verification log](reports/imperial_20261227_221352_784775/verification.json) covers 177 samples per outfit for finite geometry, joined seams and stretch. All 1,891 referenced records passed index and payload checks. Original NIFs, the in-range zap data and original body motion survived readback. Two repeated builds produced matching OSD hashes. The scan includes five cases in manifest order, actor fractions 0, 0.5 and 1, gain steps of 0.1, and two loss samples on both primary profiles.

The [front comparison](reports/imperial_20261227_221352_784775/finalfull.png), [gorget](reports/imperial_20261227_221352_784775/fnc.png), [strap](reports/imperial_20261227_221352_784775/fns.png) and [rear skirt](reports/imperial_20261227_221352_784775/finalPlus.png) show selected static views of Imperial Light. The band stays narrower and the Light gorget has a smoother front edge. The band still floats slightly at some angles. The low-resolution Medium collar, cloak overlap and broad skirt panels deserve review. Skirt edge expansion increased in some poses despite improved rear coverage. These are static geometry checks. No in-game, physics, native BodySlide or separate BVore validation has been done.

## Original garment diagnostics

[Inspect Cassandra's exterior](reports/cassandra/index.html) or [open the wireframe report](reports/20261227_215124_261682/index.html) in a browser. Both work offline. See [the conversion plan](PLAN.md) for the proposed repair stages.

## Exterior review takes priority

Judge the visible clothing from outside. Ignore body self-contact and intersections hidden behind the outer layer. A raw triangle crossing or long edge is a reason to inspect a region. Repair needs evidence of an unwanted visible patch, gap, fold, or silhouette defect.

The Cassandra comparison uses two local BodySlide builds from `zBodyslide Output` and `zzzBSoutputs`, plus the prior pipeline’s December 24 project from `[NoDelete] DV Bench Preview`. All three are reference inputs. The rewrite has not converted Cassandra. The prior project's test pack names that preview folder, its marker records the December 24 refresh, and its slider group includes Cassandra. No separate December 24 Cassandra TRI was located in the scanned mods or overwrite folder.

The comparison uses the embedded main body at actor weight 100, the robe UV coordinates and a binary cutout mask from the installed DXT5 diffuse texture. For the two builds, it applies the actual TRI offsets to the high-weight NIF. Run `python -B cassandra.py` to recreate it from those local assets. No other converter code is used.

**Visual finding.** In the full-gain Bustier XL + WGXXL 1.1 view, the December 7 conversion clears most of the large exterior patches seen on the original. Use **Inspect lower cup** and switch **Texture cutouts** off. One small isolated patch remains on the converted build in this low-angle view. The later preview clears that patch but leaves a more pronounced floating rim at some angles. Keep this as a localized check. These are static diagnostic renders with simplified shading. Physics, clipping plugins, game lighting and texture filtering can change what the player sees.

The diagnostic compares the same original garment with its original main body and the Devourment 3BA main body. No source files are edited. Select a piece, OBody profile, actor weight and Winterweight sample. Drag to rotate both wireframes together. Scroll to zoom or use **Inspect edge** to center on the largest flagged extension. Select **Rest** to view the unmodified NIF geometry.

## Run locally

On Windows with the bundled Nifly DLL, Python 3.10, NumPy and SciPy, run these commands from the rewrite folder. The pilot used NumPy 2.2.6 and SciPy 1.15.3.

```powershell
python -B -m unittest discover -s tests -v
python -B diagnose.py --workers 4
```

Use `--quick` for rest and the four primary gain endpoints at actor weight 100. Each run creates a separate folder under `reports` with an offline HTML viewer, `inventory.json` for per-piece coverage, zaps and input hashes, and `frames.jsonl` for unrounded measurements. Each entry in `target_witness` identifies one target body face for the corresponding garment face in `target`. Indices are zero-based. Rebuild the page from an existing scan with `python -B report.py reports\20261227_215124_261682` if the inputs still match.

The three selected projects come from [the pilot manifest](pilot/inputs.json). The scanner expects identity skin transforms, OSP default zaps, and one unambiguous copy of any referenced external OSD. It reads morphs on original vertices with indices preserved. Coverage lists include sliders that may have no effect in a garment's region.

## How to read the results

- Each primary profile uses actor weights 0, 50 and 100. The scanner linearly blends the preset's small and big values, treats absent keys as zero, then adds the WGXXL 1.1 gain or signed loss vector. The displayed -100% and +100% correspond to Winterweight -4 and +20. The merged and experimental profiles remain separate from this scan.
- A red triangle crosses the main body surface. The detector tests intersection of triangle interiors, excluding coplanar faces and touches. Red is a review signal. Geometry hidden by other layers, intentional intersections and differences in body tessellation all affect the result. A completely buried piece can have no surface crossings.
- Yellow identifies an edge whose posed length exceeds twice its original length by more than one mesh unit. This provisional screen can flag smooth expansion and miss a short spike. The contribution list projects each slider's signed change onto the final edge direction.
- The viewer draws all edges through the garment and hides the body. It reconstructs the linear garment pose between rounded endpoint coordinates. The reported measurements use the full-precision pose at each sample.
- These are static estimates. Saved zaps, build defaults, OBody refits, TRI serialization, animated skeleton and physics need separate comparison against BodySlide and the game.

## Pilot findings

Both runs produced identical scan records across 79 poses and 18 default-visible pieces. The full scan took about 34 seconds with four workers on this machine. The five focused tests include 11,700 random triangle pairs checked with a second intersection algorithm.

**Cassandra robe at actor weight 100** had no crossings in the unposed mesh. The following counts refer to its 4,970 triangles. The last column is a separate diagnostic with the same clothing and the Devourment body restricted to slider names available on Cassandra's original main body.

| Profile | Gain | Source | Devourment | Devourment only | Restricted body |
| --- | ---: | ---: | ---: | ---: | ---: |
| Bustier XL | 0% | 377 | 279 | 103 | 279 |
| Bustier XL | 100% | 1,492 | 1,387 | 492 | 1,272 |
| Baphomet Plus | 0% | 142 | 290 | 270 | 117 |
| Baphomet Plus | 100% | 1,442 | 975 | 463 | 1,200 |

**First conversion experiment.** Baphomet at zero gain isolates eight missing body sliders without the additional Winterweight deformation. Suppressing them on the test body removed all 270 Devourment-only crossings and introduced 113 other crossings relative to the full target. Use the full target as the reference and give the robe corresponding motion. Compare face identities, gaps and edge distortion across the full sweep. A smaller total by itself does not establish a fix.

**False positive for visible stretch.** At full Bustier gain the original robe edge 1966–3490 grew from 1.82 to 15.91 units. Both adjacent triangles lie entirely within transparent texels in both installed diffuse textures. Exclude this edge from visible spike failures and retain it as a test of the visibility filter.

**Round-trip check.** On a temporary copy of Cassandra, an unchanged NIF save and reload preserved the four shapes' vertex positions, triangles, normals, UVs and bone weights. The bundled OSD reader and writer retained all 372 record names and all nonzero offsets but removed 2,510 explicit zero vectors. Preserve raw records for future exports. This check did not build the outfit in BodySlide.
