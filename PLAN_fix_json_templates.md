# Plan: fix the 9 broken json templates

**Status (2026-11-25): ✅ done, committed `e78a6c3`** (revision included). Open questions take their
defaults: `Stat_Temperature` stays removed, edits on `msite_to_assembly`,
python_magnetdb's copy not checked, E1 / E6 not included.

Found by `magnetdb-duckdb-demo/to_duckdb/plans/PLAN_setup_simulation.md`
(step 5): every Feel++ setup with one of the models below fails.

## Goal

The 9 Axi cfpdes json templates broken by `f8d15d4` parse again and render
to valid json, for one magnet and for an assembly of several magnets. No other
behaviour changes: the `Stat_Temperature` removal of `f8d15d4` stays.

## Context

- `f8d15d4` (2026-02-23, "remove stats for T over whole comput domain")
  removed the `Stat_Temperature` entry after the `T_magnet` list, and with it
  the list's closing `{{/T_magnet}}` and the last item's trailing comma.
  chevron stops with `Unexpected EOF: the tag "T_magnet" was never closed`.
- Templates (`templates/cfpdes/Axi/<model>/json.mustache`): `thelec`,
  `thmag`, `thmag_hcurl`, `thmagel`, `thmagel_hcurl`, `thmqs`,
  `thmqs_hcurl`, `thmqsel`, `thmqsel_hcurl`. The other 342 templates under
  `templates/` parse (checked 2026-11-25).
- Comma convention: every list item ends with `},`; `jsonmodel.entry()`
  removes the comma before a closing brace (`},\s+}\n` → `}\n}\n`), as for
  the `power_magnet` list of the same block. With the closing tag only, two
  magnets would render two entries with no comma between them.
- Fix in each file: the last `T_magnet` item ends with `},` again (its text
  before `f8d15d4`), then the line `{{/T_magnet}}`, before the closing `}` of
  `Statistics`.

## Files affected

| File | Action |
|---|---|
| `PLAN_fix_json_templates.md` | create: this plan and its results |
| the 9 `python_magnetsetup/templates/cfpdes/Axi/<model>/json.mustache` | edit: two lines each |
| `tests/test_templates.py` | create: every template under `templates/` tokenizes with chevron |

## Steps

1. Write this plan file → verify: it exists. ✅ 2026-11-25
2. Baseline: `.venv/bin/python -m pytest -o addopts="" tests` from the
   submodule root → verify: count recorded.
3. Test first, `tests/test_templates.py`: one parametrized test per template,
   `chevron.tokenizer.tokenize` runs to the end → verify: exactly the 9
   templates fail, the other 342 pass.
4. Fix the 9 templates → verify: all 351 pass; the rest of the suite
   unchanged.
5. Rendering check with real data, read-only, with
   `magnetdb-duckdb-demo/to_duckdb/setup_simulation.py` on the latest DuckDB
   file into a scratch directory: `M9_A230801_00 --magnet M23072801`
   (`thelec`), and the assembly with both magnets (`thmag_hcurl`,
   `gradHZ`) → verify: both json files parse; `Statistics` holds one
   `Stat_T_<name>` per magnet and no `Stat_Temperature`.
6. Report; nothing committed unless asked (then: commit on
   `msite_to_assembly`, bump the superproject pin).

## Revision (approved 2026-11-25): assembly branch of `setup()`

Added after step 5 found a second bug (see Results 5).

| File | Action |
|---|---|
| `python_magnetsetup/setup.py` (lines 541–543) | edit: `findfile()` returns a path string; use it directly (`print(f)`, `getObject(f)`) instead of `f.name` |
| `tests/test_setup_assembly.py` | create: `setup()` for an assembly with fake `findfile`, `getObject` and `assembly_setup` (the latter raises a sentinel to stop early); `getObject` must receive the path string |

7. Test first → verify: it fails with `AttributeError`.
8. Fix `setup.py` → verify: it passes; suite 369 passed.
9. Rerun the assembly setup of step 5 → verify: the json parses, one
   `Stat_T_<name>` per magnet, no `Stat_Temperature`; report.

Out of scope: the empty magnet name in `Stat_T_` / `PowerM_` of magnet
setups (`setup()` passes `""`, line 524); for the python_magnetsetup branch
with E1 / E6.

## Open questions

1. `Stat_Temperature` stays removed (default), as `f8d15d4` intended.
2. Branch: `msite_to_assembly` (default) or a new branch.
3. python_magnetdb's own copy of python_magnetsetup may carry the same
   templates: not checked here.
4. E1 and E6 are separate.

## Results

2. (2026-11-25) Baseline: **16 passed**.
3. (2026-11-25) `tests/test_templates.py`: 9 failed (exactly the 9 templates
   above), 359 passed.
4. (2026-11-25) The 9 templates fixed (two lines each: `},` and
   `{{/T_magnet}}`, the reverse of that part of `f8d15d4`): **368 passed**.
5. (2026-11-25, **stopped for re-plan**) On
   `magnetdb-2026-11-16-m8hybrid.duckdb`:
   - **`M9_A230801_00 --magnet M23072801`, `thelec`: passes.** cfg, json and
     `setup.json` written; the json parses; `PostProcess/heat/Measures/Statistics`
     holds one `Stat_T_` entry and no `Stat_Temperature`; `Parameters` has
     280 `U_*`, 280 `N_*`, 14 `Area_*`. (`Stat_T_` and `PowerM_` have an
     empty name because `setup()` passes `""` as the magnet name in its
     magnet branch, line 524; not changed by this plan.)
   - **Assembly, `thmag_hcurl`, `gradHZ`: fails before the templates**, in
     `setup()` line 542, `AttributeError: 'str' object has no attribute
     'name'`. `findfile()` (`file_utils.py`) returns a path string, but the
     assembly branch (lines 541–543) uses `f.name` twice and catches only
     `FileNotFoundError`. Every assembly setup through `setup()` fails, through
     python_magnetdb as well. Fixing it needs `setup.py`, which is not in this
     plan's files.
7. (2026-11-25) `tests/test_setup_assembly.py` (real `findfile` on a temp
   YAML, fake `getObject` and `assembly_setup`): failed with
   `AttributeError: 'str' object has no attribute 'name'` at `setup.py:542`.
8. (2026-11-25) `setup.py` fixed (`print(f)`, `getObject(f)`):
   **369 passed**; `ruff check` clean on both new test files.
9. (2026-11-25) Assembly `M9_A230801_00`, both magnets, `thmag_hcurl`,
   `gradHZ`, on `magnetdb-2026-11-16-m8hybrid.duckdb`: passes. The json
   parses; `PostProcess/heat/Measures/Statistics` holds `Stat_T_M23072801`
   and `Stat_T_M9Bitters-newBi08` (and the two `PowerM_` entries), no
   `Stat_Temperature`; `Parameters` has 283 `U_*`, 283 `N_*`, 14 `Area_*`.
