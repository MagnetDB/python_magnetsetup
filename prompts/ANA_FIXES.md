# Fix `ana.py` (python_magnetsetup → magnettools objects)

**Status (2026-11-30):** implemented on branch `fix/ana` of this repo (the
magnetdb-duckdb-demo submodule copy); tests in `tests/test_ana.py`. Decisions
taken: (1) `BMagnet` drops `fillingfactor`; (2) N of a Supra with a struct is
computed in `ana.py` (`_struct_nturns`); (3) Supra L and B are checked against
magnettools' own reading of `hifimagnet-projects/Hybride/12022015N.d` (outsert:
L = 3.0368 H, Bz(0) = 8.509 T at J = 26.9 MA/m², matched to 1e-9), with a
`debian/changelog` note. Also fixed, not listed below: `UMagnets` iterated
`struct.dblepancakes` (the attribute is `dblpancakes`); the HTS struct is
looked up in the geometry paths and the Supra's own z centre is kept
(`HTSInsert.fromcfg` centres the insert on 0), from `PLAN_supra_detail_levels.md`.
Still open: `setup()` looks the assembly yaml up with `findfile`, which raises
instead of returning a false value, so its "write `<name>.yaml`" fallback
never runs. Line numbers below refer to the pre-fix file.

Plan drafted 2026-11-23. It follows the inductance review in
`my-magnettools/prompts/inductance-sections.md`. That plan's step 7
(`magnet_sections` / `assembly_sections`) reuses the builders in `ana.py`, so do
this plan **first**.

Line numbers refer to the working-tree `ana.py` on branch `msite_to_assembly`,
which has uncommitted changes. Commit or stash those first.

## Issues

All checked against python_magnetgeo and magnettools sources.

### Supras: the branch is broken end to end

| # | Issue | Where | Effect |
|---|---|---|---|
| S1 | `if smagnet.detail is None`: `detail` defaults to `DetailLevel.NONE` (a `StrEnum`), never `None` | `magnet_setup` L292 | the single-element branch is never taken |
| S2 | the local `UMagnets = mt.VectorOfUnifs()` hides the module function `UMagnets` | `magnet_setup` L262, L297 | `UMagnets(sstruct, …)` raises `TypeError` |
| S3 | `detail == "dblepancake" / "pancake" / "tape"`, while `DetailLevel` values are `"DBLPANCAKE"`, `"PANCAKE"`, `"TAPE"` | `UMagnets` L182–201 | no branch matches, so it **silently returns an empty vector** |
| S4 | `UMagnet(struct)` reads `struct.dblepancakes`, `r0/r1/h/z0`, `getArea()`, `getFillingFactor()`. A `Supra` has none of these (it has `r`, `z`, `n`); `HTSInsert` has no `getArea` / `getFillingFactor` | `UMagnet` L127–150 | `AttributeError` |
| S5 | units: `UMagnets` passes mm (`struct.r0/r1`, `h`, `zm`, tape `r`, `w`, `h_t`); `UMagnet` scales r and h but not `z0` | L149, L186–219 | geometry 1000× off, so L and B are wrong |
| S6 | **filling factor**: in magnettools C++, `Filling_Factor` means `1/N_turns` everywhere. It is not a geometric fraction. The mutual and force kernels divide by `ff·S·ff₁·S₁`; circuit R = `Resistance()/ff²`; circuit I = `get_Current()·ff`; the `.d` reader and writer use `1/n_turn`; B uses only J. `UMagnets` / `UMagnet` pass the geometric tape fraction (`dp/pancake/tape.getFillingFactor()`) | L141, L183, L190, L203 | L is wrong by a factor (N·ff_geo)² |
| S7 | current density per unit current: `UMagnet` uses `n / A[mm²] · 1e-6` (should be `· 1e6`); `UMagnets` uses `2n / S[mm²]` (A/mm²) | L145, L185, L192, L205 | B is wrong (L does not depend on J) |
| S8 | double-pancake level uses the insert radii `struct.r0/r1`, while J uses `dp.getArea()` (pancake radii) | L186 | element extent does not match its J |

### Helices, Bitters, entry points

| # | Issue | Where | Effect |
|---|---|---|---|
| H1 | `HMagnet` restarts `index = 0` for each Insert; `assembly_setup` concatenates Tubes/Helices without an offset | L57, L362–367 | 2nd Insert's Tubes point to the 1st Insert's helices; `_tube_range` raises |
| E1 | `setup()` calls `assembly_setup(MyEnv, confdata, debug, session)`, which takes 3 parameters | L436 | `TypeError` for every assembly through `setup()` / CLI |
| E2 | `main()`: `args._` does not exist | L473 | `AttributeError` with `--debug` |
| E3 | `main()`: `--magnet` / `--assembly` are accepted, but their code is commented out, so `confdata` is undefined | L487–499 | `UnboundLocalError` |
| B1 | `zip(..., strict=False)` between geometry objects and config lists | L58, L283 | a missing or extra entry is silently dropped |
| B2 | `BMagnet` ignores its `fillingfactor` argument (recomputes `f = 1/n` per section, which is correct); `magnet_setup` computes `1/get_Nturns()` for nothing; `j = … if f != 1 else …` has identical branches | L87, L116–117, L285 | dead code, misleading signature |

Not a bug: `BMagnet` starts at `z = -modelaxi.h`. ModelAxi is centred on z = 0 in
the object frame, and Insert / Bitters / Supras have no axial shift attribute.

## Plan

Tests first. New `tests/test_ana.py` with `pytest.importorskip("magnettools")` and
`pytest.importorskip("python_magnetgeo")`. Small geometry objects are built in the
tests (or YAML fixtures under `tests/data/`). Each step ends with
`pytest tests/test_ana.py` green. Docstrings follow the module's style.

1. **Tests** (they fail first):
   - **Supra, `DetailLevel.NONE`:**
     - one `UnifMagnet`;
     - radii and z in m;
     - `Filling_Factor = 1/N`;
     - scaling check: `Inductance()` with `ff = 1/N` equals N² × the same element
       with `ff = 1`.
   - **Supra, each detail level:**
     - element count is `n_dp`, `2·n_dp`, `2·Σ n_tapes`;
     - Σ turns = N;
     - every element inside `supra.r` × `supra.z`, in m;
     - sum of the section matrix (`Gᵀ M G`) within a few % of the NONE-level L
       (insulation gaps are the only difference).
   - **Two Inserts:** `assembly_setup` gives Tube indices into the global
     `Helices`, and `compute_inductance_matrix` runs (its `_tube_range` radius
     check passes).
   - **Entry points:**
     - `setup()` on an assembly config: no `TypeError`;
     - `main(["--debug", "--datafile", …])` runs;
     - `main([])` exits with a parser error.
   - **Config/geometry mismatch:** one Helix entry missing in the config raises
     `ValueError`.

2. **Supras (S1–S8).**
   - Rename the local vectors so they no longer hide the functions (e.g.
     `umagnets = mt.VectorOfUnifs()`). Same for `BMagnets` / `Helices`, for
     consistency.
   - Dispatch on `DetailLevel`:
     `if smagnet.detail == DetailLevel.NONE` → `UMagnet(smagnet)`, else
     `UMagnets(smagnet.get_magnet_struct(), smagnet.detail)`.
     Append the single element or iterate the vector, not both.
   - `UMagnets`: compare with `DetailLevel.DBLPANCAKE` / `.PANCAKE` / `.TAPE`, and
     raise on an unknown level.
   - `UMagnet(supra)`: build from `supra.r`, `supra.z` (mm → m),
     `ff = 1/N`, `j = N / S` [A/m² per A].
   - Every element: convert all lengths mm → m; `ff = 1/turns in the element`
     (dp: `1/(2·n)`, pancake: `1/n`, tape: `1`); `j = turns / S` [m²];
     radii = pancake radii at dp and pancake level.

   → verify: the Supra tests pass.

3. **Global Tube indices (H1).** In `assembly_setup`, before appending a magnet's
   Tubes, add `len(Helices)` (the helices already collected) to each
   `Tube.set_index`. `magnet_setup` is unchanged: a single magnet starts at 0.
   → verify: the two-Insert test passes.

4. **Entry points (E1–E3).**
   - `setup()`: call `assembly_setup(MyEnv, confdata, debug)` and drop the unused
     `session` (keep the parameter in `setup`'s signature).
   - `main()`:
     - print `vars(args)`;
     - `parser.error(...)` when `--datafile` is missing;
     - keep `--magnet` / `--assembly` hidden until the DB path comes back.

   → verify: the entry-point tests pass.

5. **Strict zips (B1).** `strict=True` in `HMagnet` and in the Bitters branch,
   re-raised as `ValueError` with the magnet name.
   → verify: the mismatch test passes.

6. **`BMagnet` cleanup (B2).** Drop the identical `j` branch. Handle the
   `fillingfactor` argument as chosen in Decision 1.
   → verify: all tests pass, and Bitter/helix inductances from
   `compute_inductance_matrix` are unchanged (`rtol=1e-12`) on an existing
   Insert + Bitters assembly.

## Decisions needed

1. **`BMagnet(fillingfactor=…)`.**
   - **Remove it** (recommended): the only callers are `HMagnet` and
     `magnet_setup`. magnetdb-duckdb-demo and python_magnetapi call
     `assembly_setup` / `magnet_setup` only.
   - Or keep it and document that it is ignored.
2. **Number of turns of a Supra with a `struct`.** `Supra.get_Nturns()` returns
   `-1` when `struct` is set (python_magnetgeo).
   - **Compute N in `ana.py`** (recommended) as `Σ 2·dp.pancake.n` over
     `get_magnet_struct().dblpancakes`, and report the python_magnetgeo issue.
   - Or fix python_magnetgeo first.
3. **Supra J and B values change** (S5, S7). Any Bmap/field result built from
   `ana.py` supras was wrong before. Do you want a note in the changelog, or
   reference values to compare against?

## Out of scope (noticed, not changed)

- `setup()` writes `<name>.yaml` into the working directory when it is not found.
  This is a side effect on a lookup path.
- `msite_setup` was renamed to `assembly_setup`, but three modules of the
  standalone `python_magnetapi` repo still import it, so they fail on import:
  `analysis/inductances.py`, `analysis/hoop_stress.py`,
  `analysis/hoop_stress_parallel.py`. Same for the copy under
  `python_magnetworkflows/python_magnetapi`. Callers that use the current names:
  magnetdb-duckdb-demo, 2026-m1-hifimagnet (`assembly_setup`) and the student
  stress map (`magnet_setup`). `hifimagnet-projects/HL-41/yaml-to-bmap.py` has its
  own `BMagnet`, not affected.
- `Supra.get_Nturns()` returning `-1` with a struct (python_magnetgeo).
