# Devourment 3BA garment inspection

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
