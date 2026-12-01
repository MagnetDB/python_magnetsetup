# Plan: keep every part of a multi-part Bitters / Supras magnet in `magnet_setup()`

**Status (2026-11-25): ✅ done, committed `f1cf3d7`.**

Found by `magnetdb-duckdb-demo/to_duckdb/plans/PLAN_setup_simulation.md`
(step 6). Follows [PLAN_fix_json_templates.md](PLAN_fix_json_templates.md)
(`e78a6c3`).

## Goal

A Bitters (or Supras) magnet made of several parts is set up with **all** its
parts: their Parameters, Materials, Models and post-processing entries. Single-part
magnets and inserts are unchanged.

## Context (checked 2026-11-25, read-only)

- On `magnetdb-2026-11-16-m8hybrid.duckdb`, `M9Bitters-newBi08` has two
  Bitter parts, `M9_newBi08` (inner) and `M9Be` (outer). Its setup
  (`thmag_hcurl`, `gradHZ`, through `to_duckdb/setup_simulation.py`) runs
  `Bitter_setup` for both, but the json holds only `M9Be`: Parameters
  `U_M9Be_B1..3`, `N_M9Be_*`, `M9Be` slits; Materials `Conductor_M9Be`,
  `Insulator_M9Be`. The assembly `M9_A230801_00` loses `M9_newBi08` in the
  same way.
- **Cause:** in `setup.py` `magnet_setup()`, the Bitters and Supras branches
  do, for each part:

  ```python
  (tdict, tmat, tmodels, tpost) = Bitter_setup(...)
  (mdict, mmat, mmodels, mpost) = _setup(mname, "Bitter", cad.name, tdict, tmat, tmodels, tpost, debug)
  ```

  `_setup()` starts from empty dicts and returns only the part it was given,
  so each part replaces the previous one; only the last survives.
- **Regression:** before `b7a8359` (2025-11-07, "up for magnetgeo 1.0.0 and
  later"), the loop merged each part into the running `mdict` / `mmat` /
  `mmodels` / `mpost` with `NMerge`. The refactor moved that code into
  `_setup()` and lost the accumulation. Every multi-part Bitters magnet set
  up since then (python_magnetdb included) misses all parts but the last;
  L_B, M_HB and the Bitters resistance from such setups are wrong.
- `NMerge(dict1, dict2)` appends list items not already in `dict2`, adds new
  keys, and keeps `dict2`'s value for a non-list key already present (first
  value wins). `assembly_setup()` already uses it to merge magnets.
- `_setup()` also cleans up: merges the `Current` / `Power` entries into one
  `part_electric` list, and merges `init_temp`, `power_magnet` and
  `T_magnet` entries that share a magnet name (it raises if the names
  differ). Several parts of one magnet produce exactly such same-name
  entries.

## Files affected

| File | Action |
|---|---|
| `PLAN_fix_multipart_magnets.md` | create: this plan and its results |
| `python_magnetsetup/setup.py` | edit: `magnet_setup()`, Bitters and Supras branches only |
| `tests/test_magnet_setup_multipart.py` | create |

`_setup()` itself is not changed.

## Approach

In each of the two branches: merge every part's raw dicts into one
accumulator with `NMerge` (models per physic, as `assembly_setup()` does), and
call `_setup()` **once**, after the loop, on the accumulator. The clean-up of
`_setup()` then sees every part.

```python
adict, amat, amodels, apost = {}, {}, {}, {}
for i, obj in enumerate(confdata["Bitter"]):
    (tdict, tmat, tmodels, tpost) = Bitter_setup(...)
    NMerge(tdict, adict, ...)
    NMerge(tmat, amat, ...)
    for physic in tmodels:
        NMerge(tmodels[physic], amodels.setdefault(physic, {}), ...)
    NMerge(tpost, apost, ...)
(mdict, mmat, mmodels, mpost) = _setup(mname, "Bitter", cad.name, adict, amat, amodels, apost, debug)
```

## Steps

1. Write this plan file → verify: it exists. ✅ 2026-11-25
2. Baseline: `.venv/bin/python -m pytest -o addopts="" tests` → verify:
   369 passed.
3. Tests first, `tests/test_magnet_setup_multipart.py`: `magnet_setup()` with a
   python_magnetgeo `Bitters` (and `Supras`) object of two parts and a fake
   `Bitter_setup` (`Supra_setup`) returning distinct per-part dicts →
   verify: they fail. Checked: both parts' materials, models and
   `part_electric` entries are kept; one `init_temp` / `power_magnet` /
   `T_magnet` entry for the magnet, listing both parts; one `Current` /
   `Power` entry with both parts. A one-part magnet keeps today's result.
4. Fix `magnet_setup()` as above → verify: the new tests pass; 369 + new
   tests pass.
5. Real-data check, read-only, with `to_duckdb/setup_simulation.py` on the
   latest DuckDB file into a scratch directory (`thmag_hcurl`, `gradHZ`):
   - `--magnet M9Bitters-newBi08`: Materials hold `Conductor_M9_newBi08` and
     `Conductor_M9Be`; Parameters hold `U_` / `N_` entries for both parts;
   - the assembly: same for the Bitters, insert unchanged (280 `U_`, 14
     `Area_` for `M23072801`);
   - `--magnet M23072801`: identical to the step-6 result of
     `PLAN_setup_simulation.md`.

   → verify: as listed; report. The json of each setup parses.
6. Report; nothing committed unless asked (then: commit on
   `msite_to_assembly`, bump the superproject pin).

After this, `PLAN_setup_simulation.md` resumes at step 6 (its integration
test then also checks the Bitters parts) and step 7.

## Assumptions and open questions

1. **Supras:** the same fix, covered by the unit test only. A real-data check
   needs an M8 assembly, which waits for E1 (the Supra branch of
   `magnet_setup`).
2. **First value wins** for a non-list key present in several parts (e.g.
   `temperature_initfile`), as before `b7a8359` and as in `assembly_setup()`.
   Step 5 checks that nothing needed is lost on real data.
3. **python_magnetdb's copy** of python_magnetsetup probably has the same
   regression; not checked, out of scope.
4. Branch: `msite_to_assembly`, as `e78a6c3`.

## Results

2. (2026-11-25) Baseline: **369 passed**.
3. (2026-11-25) `tests/test_magnet_setup_multipart.py`, 4 tests (Bitters and
   Supras, two parts and one part): the two-part tests failed (only
   `Conductor_P2` kept); the one-part tests passed (regression guard).
4. (2026-11-25) `magnet_setup()` fixed: the Bitters and Supras loops merge
   each part into an accumulator (new private `_merge_part()`, `NMerge` as in
   `assembly_setup()`), then call `_setup()` once; `_setup()` unchanged.
   **373 passed**; ruff: new test file clean, `setup.py` 4 findings before and
   after.
5. (2026-11-25) On `magnetdb-2026-11-16-m8hybrid.duckdb`, `thmag_hcurl`,
   `gradHZ`, all three exit 0 and their json parses:

   | Setup | `U_` / `N_` / `Area_` | Bitter parts | Conductors |
   |---|---|---|---|
   | `--magnet M23072801` | 280 / 280 / 14 | — | `H1`…`H14`; json **identical** to the result before this fix |
   | `--magnet M9Bitters-newBi08` | 6 / 6 / 0 (was 3 / 3) | `M9_newBi08`, `M9Be` | `Conductor_M9_newBi08`, `Conductor_M9Be` |
   | assembly `M9_A230801_00` | 286 / 286 / 14 (was 283) | `M9_newBi08`, `M9Be` | 14 insert + both Bitters |

**Status: ✅ done, committed `f1cf3d7`.**
