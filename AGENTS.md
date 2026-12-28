# Working on the converter

Start with [HANDOFF.md](HANDOFF.md). Use [README.md](README.md#large-packs) for commands. For routine reviews, check the changed source, tests, fixtures and active documentation. Include untracked Python files in the review.

* Review `reports/` only for a specific run. Start with `triage.json` or `python -B batch_review.py reports\<run> --brief`. Open individual views and full logs as needed.
* Skip `archive/` and `PLAN.md` unless tracing an earlier experiment. The [archive index](archive/README.md) summarizes those results.
* Skip the bundled `io_scene_nifly/` internals unless the change involves that dependency. Several stage scripts still supply functions to the current batch runner. See the dependency list in the handoff.
* Run `python -B -m unittest discover -s tests` from the project root. Keep generated previews and caches local.
