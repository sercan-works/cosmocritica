# Engine validation

`generate_reference.py` produces Swiss Ephemeris positions for 1000 seeded instants
(1851–2148, with extra samples at both ends). It runs in an **isolated** virtualenv
because pyswisseph is AGPL-licensed and must never enter the application:

```bash
python3 -m venv .venv-validation
.venv-validation/bin/pip install -r requirements/validation.in
mkdir -p var/swisseph && cd var/swisseph
curl -fLO https://raw.githubusercontent.com/aloistr/swisseph/master/ephe/sepl_18.se1
curl -fLO https://raw.githubusercontent.com/aloistr/swisseph/master/ephe/semo_18.se1
cd ../..
.venv-validation/bin/python -I tools/validation/generate_reference.py --ephe var/swisseph \
    --n 1000 --seed 42 --out cosmocritica/modules/humandesign/tests/fixtures/reference_activations.json
.venv/bin/pytest -m reference
```

## Results (first run, 2026-12-07)

| Check | Result |
|---|---|
| Same-instant positions (Sun, Moon, planets) | ≤ 0.013″ typical; ≤ 4.6″ only for planets in conjunction with the Sun (solar light deflection modelled differently) |
| True lunar node | ≤ 0.06″ |
| Design moment (88° solar arc) | ≤ 0.05 s |
| Civil time → TT, 1851–2025 | ≤ 0.66 s (after treating pre-1972 civil time as UT1) |
| Gate / line / color / tone away from boundaries | 0 mismatches in > 15 000 comparisons per level |

The run uncovered one real bug, now fixed: Skyfield reads pre-1972 datetimes as
UTC with the 1972 offset frozen, which shifted historical births by up to ~45 s.
Civil time before 1972 is now interpreted as UT1.

After 2026 the two libraries extrapolate ΔT differently (up to ~50 s by 2149). That
only affects future instants, never births.

`golden_charts.yaml` holds regression snapshots (one per type/authority/definition
combination). Entries marked `verified: false` still need a manual cross-check
against an external calculator.
