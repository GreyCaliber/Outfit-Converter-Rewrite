# Rewrite handoff · Batch 7 · 2026-12-28

Start here. For the normal workflow read only the [Batch 7 section](README.md#batch-7--local-fit-checks-and-compact-batch-review). The [original plan](PLAN.md) records earlier experiments and preset evidence.

## Current baseline

Use this independent converter for original CBBE/3BA outfits → Devourment 3BA. The nine-project pilot covers 3BA. Original CBBE-only inputs, a 200+ pack and in-game physics still need validation. Keep the sibling pipeline and DV Bench separate. Comparisons are useful, but their outputs are unsuitable as conversion inputs.

| Build | Folder under `reports/` | Status |
| --- | --- | --- |
| 5 | `batch_20261228_090755_839567` | Nine outfits in MO2, earlier visual baseline |
| 6 | `batch_20261228_092707_452769` | Nord Plate only in MO2, rear belt passed user review |
| **7** | **`batch_20261228_095513_223505`** | Full nine, offline verification, ZIP in workspace only |
| 7 subset | `batch_20261228_095836_506016` | Plate and Blades rerun matched the full run's NIF, OSD and OSP bytes |

Batch 7 passed 53 tests. Compared with Batch 6 for Plate and Batch 5 for the rest, only two pieces changed. Plate's upper strap bend fell from 56% to 13% of its span on full Plus. A five-vertex tip of Blades' lower armor disappeared beneath the left breast. Both were checked on exported meshes. Grey waived another BodySlide check for these fixes. Grey handles MO2 refresh. Avoid building two versions to the same game path.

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
