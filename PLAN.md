# Devourment 3BA outfit conversion plan

> **Historical design notes.** See [HANDOFF.md](HANDOFF.md) for the current baseline and [README.md](README.md#large-packs) for the batch workflow. The initial milestones below describe the original investigation. The nine-outfit preview and targeted reruns are already implemented. Runtime and large-pack validation remain open.

Build one editable BodySlide project per source outfit that can follow changing OBody presets, Winterweight and Devourment morphs. Keep authored garment details, minimize visible skin breakthroughs, and reject sharp distortions even when they clear the skin. Start with offline conversion and existing runtime morph names. No new game plugin is assumed.

This rewrite stands alone. Its inputs are original CBBE or 3BA outfits, the target body project, runtime configuration and presets. Use the bundled `io_scene_nifly` where it passes round-trip tests. Build fresh fixtures and measurements from original assets. Keep originals read-only and stage each result separately.

## Pilot decisions

Use [pilot/inputs.json](pilot/inputs.json) for the exact nine outfit projects, target body and five test cases. The outfit selections are a snapshot of the requested test pack, including its two explicit SliderSet restrictions. All paths point to original assets. No other converter, scoring rules or preview output are needed. The four profile files freeze the numerical inputs so changes in MO2's overwrite folder cannot silently change a test.

**First priority** is WGXXL 1.1 on both requested OBody bases. The saved Winterweight settings match all 120 high entries and all nine nonzero low entries within 0.001 percentage point. The two pre-merged 1.00x presets exercise different combinations. Each matches its own base plus the indicated XML exactly at both sizes when omitted entries count as zero in the XML comparison.

| Use | OBody base | Winterweight source | Breasts | BreastsSmall | BellyUnder_v2 | BubbleButt |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| Gameplay | (Hxr) Wenchbody Bustier XL | WGXXL 1.1 | 393% | -440% | 227% | 79% |
| Gameplay | Baphomet Body Plus | WGXXL 1.1 | 390% | -370% | 262% | 79% |
| Merged test | Bustier XL | #DV WinterOnBustier (1.00x), WGXXL 1.2 | 414% | -440% | 0% | 46% |
| Merged test | Baphomet Body Plus | #DV PlusOnBaphomet (1.00x), WG PLUS XL | 265% | -200% | 185% | 15% |

These are full-gain values on the XML `big` side. The Bustier merged test differs from gameplay on 56 high coefficients. Its larger chest does not cover the gameplay belly. Include the separate **WG PLUS** preset on Baphomet as a fifth, experimental case. Its file is named `WGXXL PLUS.xml` with the HXR prefix. The merged Baphomet test uses the distinct `WGXXL PLUS XL.xml` file. Never stack these alternatives on one another.

## What the local files tell us

These are observations from the JOJ installation. The running save, generated meshes and winning files still need to be checked.

| Evidence | Implication |
| --- | --- |
| The DevourmentSE - 3BAv2 set in `DevourmentSE - Female.osp` declares 180 sliders. Its NIF and OSD are present. | Identify actual positional morphs per target shape. A declared name alone does not establish usable displacement data. |
| The saved Winterweight female list has 120 distinct entries. All 120 have nonzero high values, 21 of those are negative, and 9 low values are nonzero. | Preserve signs and magnitudes. At maximum gain the file adds about +2.40 to `Breasts` and -3.26 to `BreastsSmall2` before considering the OBody values. |
| 117 names match the target slider list exactly. `AreolaSize`, `Belly Guard` and `Boob Squeeze` do not. | Look for each name in the outfit and built TRI files. Classify outfit-only controls, missing data and confirmed aliases separately. Never guess aliases or delete an outfit control because the body lacks it. |
| All nine selected sets have their source NIF and local OSD files. They declare 257 shapes in total, including body, helper and optional shapes. | Score visible outfit assemblies. Confirm the active zaps and distinguish helpers from cloth before counting failures. |
| The local RaceMenu INIs specify additive merging. The installed Winterweight source has separate gain and loss branches. Its saved settings enable arm and thigh node changes. | Validate the effective morph stack first. Test skeleton transforms and skinning separately. |

Local sources under `D:\Modlists\JOJ\mods`

- `[NoDelete] Devourment Refactor\CalienteTools\BodySlide\SliderSets\DevourmentSE - Female.osp`
- `[NoDelete] zRacemenuPresetsSettings\SKSE\Plugins\winterweight\settings.json` and the same mod's `CalienteTools\BodySlide\SliderPresets`
- `[NoDelete] AWinterweight\Scripts\Source\WinterweightCore.psc` (morph writes at lines 560 and 565, node updates at 658 and 699)
- `JOJ - MCM and INI Settings\SKSE\Plugins\skee64.ini` and `RaceMenu\SKSE\Plugins\skee64.ini`

## 1. Reproduce the failure before repairing anything

Start with **Cassandra Frost Witch** for one robe over a reference body, **Nordic Carved** for strap and panel relationships, and **Wench dress 4** for layered clothing. Observe the other six before tuning and reserve them for validation. They are Nord Plate, Blades, Queen Marika's Dress (UniBoob), Imperial Light, Steel Pauldron and Imperial Medium. Choose a visibly clean control based on measurements. Treat multi-piece outfits as assemblies so a strap cannot move through a fitting unnoticed.

This pack is 3BA-oriented. Check the CBBE mapping with a confirmed original CBBE-only source before claiming that path works. No additional input is needed to begin the nine-project pilot.

1. Resolve each OSP to its NIF shapes and OSD records. Verify coordinate transforms, vertex ordering, skin weights, partitions, seams, zaps, hidden body regions, extra sliders and project dependencies. Report missing records, mismatched indices and unsupported controls before attempting edits.
2. Check an unchanged round trip through the reader and writer. Compare base positions, triangle indices, slider names and deltas, skinning and visibility. Check the generated low/high NIFs and TRI against a real BodySlide build with morphs enabled. Allow for measured serialization precision. Investigate any larger mismatch first.
3. Reconstruct three views of the same case. Show the source outfit on its intended body, the unchanged outfit against the target, and the proposed conversion against the target. Mark pre-existing defects separately from missing morph coverage and conversion damage.
4. Save a reproducible case with file hashes, project and shape names, body weight, effective morph values, outfit visibility, camera, and the first failing interval. Produce matching close-ups with skin, wireframe and a clearance overlay.

**First milestone** — a read-only report reproduces one visible clip and one visible spike, locates each by triangle or edge, and shows whether the problem already exists in the source. Stop tuning if the predicted failure disagrees with the built outfit.

## 2. Model the shapes the player actually sees

Keep actor body weight, Winterweight, and Devourment state as independent inputs. Resolve the effective body and clothing weights separately if OBody applies a clothed refit. Use the actual build preset as the neutral reference and check that a baked displacement is never counted twice.

For the installed source and saved range, the candidate Winterweight contribution for each named slider is

```text
gain,  0 <= w <= 20     W(w) =  (w / 20) * high
loss, -4 <= w <   0     W(w) = -(w / -4) * low
effective morphs             = OBody + W(w) + active Devourment contributions
```

In `pilot/inputs.json`, each case uses one of two modes. Values in the snapshots are percentages. Divide once by 100 for unit morph coefficients. Keep negative and greater-than-one values intact.

- `add_winterweight` uses the profile's `base` and the named file's high/low vectors in the formula above. Winterweight gain and loss are independent of the actor's body weight. For example, at minimum weight the installed script negates the low vector, so a stored -30% adds +30%. Check the installed behavior against a running save.
- `interpolate_base_to_full` evaluates `base + t * (full - base)` for each XML size, with `t` from 0 to 1. Copy the supplied merged endpoint exactly at 1. Never add another gain vector. These are BodySlide reproduction tests. In particular, the Baphomet merged XML leaves the small side unchanged. Do not infer how a low-weight actor experiences gain from that file.

Retain sparse slider keys. Check omitted values against the build preset, project defaults and runtime output before assuming a missing key means a zero displacement. Match named controls per target. Keep outfit-only sliders intact and list unsupported names in each report.

**Sampling strategy**

- For the two primary cases, start at actor weights 0, 50 and 100. Sweep Winterweight from 0 to 20 in steps of 2. Test loss at -2 and -4 separately. Fit on neutral, half and full gain first and reserve intermediate points for validation. For the merged cases, use the same 10% increments between the supplied XML endpoints. Keep the experimental case separate.
- Start with Devourment values actually present in the profiles. Test `BVoreL` and `BVoreR` separately and together at 0.5 and 1.0 on neutral and full-gain bases as exploratory checks. Neither is active in the supplied presets. These are probe values, not claims about gameplay limits. Keep these changes isolated from ordinary fit.
- Refine around first contact, sudden stretch and near misses. Include unseen intermediate weights even when endpoints look good. Save the worst case per region and the earliest observed failure. Sampling cannot certify the entire continuous range.

## 3. Establish a simple conversion baseline

**First conversion target** is the nine slider names missing from all nine outfit SliderSets. Each has a nonempty positional record on the target body's main `3BA` shape. Check which garment regions actually move before writing deltas.

| Missing slider | Bustier + 1.1 | Baphomet + 1.1 | Baphomet + PLUS XL |
| --- | ---: | ---: | ---: |
| BubbleButt | 79% | 79% | 15% |
| SSBBW2 body | 0% | 10% | 31% |
| SSBBW3 body | 0% | 18% | 46% |
| SSBBW UltKir body | 0% | 10% | 45% |
| SSBBW_Muscled | 0% | 5% | 5% |
| SSBBW WGBelly | 0% | 8% | 8% |
| SSBBW3 Belly Sic1 | 0% | 12% | 12% |
| Giant belly (coldsteelj) | 0% | 8% | 8% |
| Giant belly up | 0% | -10% | -10% |

The numbers above are full gain at the big endpoint. Run a coverage-only comparison first. Add the missing morphs, rebuild and measure remaining failures before adjusting shared sliders. Inspect per-shape OSD data even for declared sliders. The target OSP references an external `dvt vagina anus.osd` for 24 auxiliary records. That file was not found under the scanned mod ShapeData folders. Verify those references in MO2 before exporting an affected body shape. The main body records for the nine controls are present.

**Topology decision** — keep garment vertex indices and triangles unchanged for the first implementation. A spike that follows one bad binding or a missing morph needs a different fix from a coarse triangle cutting through a curved surface. Consider local subdivision only on a separate copy if a per-pose fit demonstrates the latter. Require a complete remap of morphs, skin weights, UVs, normals, partitions, seams and zaps plus a successful rebuild before accepting a topology change.

Preserve good authored morphs. For each shared slider compare what the source body and target body actually do around the garment. A matching name does not guarantee a matching deformation.

- Match the base bodies in a common coordinate system. Use the outfit's own reference where available. For CBBE to 3BA, establish surface correspondence and check seams and anatomical boundaries before transferring anything. Never assume the two bodies share vertex indices.
- For shared controls, transfer the **difference** between target and source body motion onto the authored garment motion. For new controls, transfer the target motion. Preserve independent outfit controls. Flag unavailable source references and ambiguous matches instead of silently treating a missing source as zero.
- Bind garment regions once in the neutral pose using nearby triangles, orientation, connected panels and local offsets. Keep correspondence stable across slider values. Review ambiguous bindings at folds, the inner thighs, underarms and layers.
- Use neighboring attachment points to move rigid ornaments together. Let cloth span gaps. Preserve intentional tucked areas and the original order of overlapping pieces. Avoid applying a skin-tight offset to loose fabric.
- Where the outfit includes an exposed reference body, verify it matches the target body and visible cutouts. Handle body replacement separately from clothing edits, including skinning, partitions, zaps and neck, wrist and ankle seams.

Measure this baseline before adding corrective fitting. A conversion that already passes should go straight to export verification.

## 4. Repair connected regions across multiple poses

**First experiment** — test whether fitting the combined Winterweight motion reduces spikes without making the neutral garment float. Winterweight moves many sliders together along a single direction per branch. An error in several individual slider transfers can add up at one corner.

1. Find connected patches around confirmed defects. Include a surrounding band to distribute motion. Keep seams coupled, protect attachment order and hold unaffected boundaries fixed. Use confidence flags where clearance direction is ambiguous.
2. Compute a temporary target shape per failing pose. Minimize visible intersections while penalizing sudden changes in edge length, triangle collapse, sharp bends, excessive gaps and shifts of hardware. Use the source garment's local shape and neighboring motion as references.
3. Fit those targets jointly back into **one set of editable slider deltas**. Each pose predicts a correction from the sum of its signed slider weights times the same unknown deltas. Keep correct baseline poses in the fit. Prefer small, spatially smooth changes and exclude non-positional controls from the unknowns.
4. Because correlated sliders can explain the same motion, penalize changes to well-authored sliders and test those sliders individually. Never create a new corrective slider unless something in game can drive it. Reject a solution that relies on large opposing changes cancelling out.
5. Rebuild the poses from the saved output. Recompute intersections, add the worst missed pose and repeat only while measurements improve. If a target works per pose but cannot be represented by shared morphs, report the conflicting poses. If even a free per-pose fit fails, inspect the geometry, layer constraints and bindings before blaming slider capacity.

Compare the simple baseline and the joint repair on identical inputs. Keep the simpler result wherever the repair fails. Do not silently ship unresolved pieces or combine incompatible halves of an attachment.

## 5. Decide what passes

**Exterior visibility is the deciding criterion.** Body self-contact, including breast-to-torso overlap, is outside the repair objective. Keep raw intersections and stretch measurements for diagnosis only. Check the built outfit's embedded body, active zaps, texture cutouts and frontmost opaque surface from multiple angles. Compare designed openings against rest. Prioritize visible breakthroughs, floating seams and silhouette spikes. A hidden vertex can still move visible neighbors, so evaluate the surrounding patch before editing it.

Use the [Cassandra exterior comparison](archive/reports/cassandra/index.html) as a control. Edge 1966–3490 is a known transparent false positive. Verify the small lower-cup patch separately at full gain from below. Require in-game confirmation before treating marginal static contacts as player-visible failures.

| Failure | Measure and inspect |
| --- | --- |
| Skin through cloth | Triangle crossings, visible affected area, depth and location. Check both body and clothing surfaces, including triangle interiors. Exclude intentionally uncovered areas and removed skin. |
| Spikes and folds | Edge stretch relative to source and neighboring edges, abrupt changes of bend, collapsed or flipped faces, local protrusions and silhouette close-ups. Inspect thin straps even if no edge passes a global threshold. |
| Overcorrection | Extra air gaps versus the intended fit, seam separation, layer crossings, displaced attachments and distorted rigid details. |
| Runtime-only failure | Compare the static build, then skinned poses with node changes, then physics in motion. Route discrepancies to skin weights, node transforms, physics or build configuration as supported by the evidence. |

Set tolerances from measured build precision and visually labeled clean and failing examples. Record the worst defect and affected region alongside totals. Do not accept an average improvement that introduces a visible defect in a previously clean case.

**Pilot exit criteria**

- Unchanged projects survive round trip. Converted projects build, retain their controls and reproduce predicted geometry within measured precision.
- The two reproduced defects are visibly resolved in the built output. Clean controls, reserved outfits and intermediate weights show no new visible clipping, spikes, detached trim or unacceptable gaps. Report merged and experimental cases individually. Reject any change that improves an experimental case by damaging gameplay fit.
- Check idle, walking, crouching and raised arms in game with the same configuration. Record any failure that occurs only during movement.
- Export a separate mod with a per-outfit report and before/after views. Mark unverified or failed assemblies for review and keep original files intact. Batch processing comes after this pilot.

## First implementation deliverable

Build a read-only report for the three pilot outfits on the two primary profiles. Show missing per-shape morph coverage, first failing interval, affected surface, worst stretched edge and matched views. Include one unchanged build as a round-trip check. Use the report to choose the first repair and repeat it on the six reserved projects before extending the pipeline.
