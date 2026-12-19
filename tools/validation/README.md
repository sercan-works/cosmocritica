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

## Western layer: houses, Chiron, Lilith, speeds

`generate_western_reference.py` adds 600 samples (random instants 1851–2148 and places,
10 % near and 10 % beyond the polar circles) with Swiss Ephemeris house cusps (Placidus,
Porphyry, Equal, Whole Sign), Chiron, mean Lilith, the mean node and daily speeds.
Chiron needs the asteroid file:

```bash
cd var/swisseph && curl -fLO https://raw.githubusercontent.com/aloistr/swisseph/master/ephe/seas_18.se1 && cd ../..
.venv-validation/bin/python -I tools/validation/generate_western_reference.py --ephe var/swisseph \
    --n 600 --seed 7 --out cosmocritica/astro/tests/fixtures/western_reference.json
.venv/bin/pytest -m reference cosmocritica/astro
```

Chiron is not in DE440s. Its table comes from JPL Horizons (`tools/data/build_chiron_table.py`,
32-day grid, cubic Hermite interpolation). The same script writes a fixture of Horizons' own
apparent longitudes, an independent end-to-end check.

| Check (first run, 2026-12-19) | Result |
|---|---|
| Placidus / Porphyry / Equal / Whole Sign cusps, Ascendant, MC, before 2050 | ≤ 0.047″ |
| Same, after 2050 | ≤ 5.4″: Swiss Ephemeris switches to a long-term sidereal-time model (RAMC +1.9″) |
| Placidus → Porphyry fallback beyond the polar circles | same samples as Swiss Ephemeris |
| Mean Lilith (projected mean apogee) | ≤ 0.83″ (different lunar mean elements) |
| Mean node | ≤ 0.15″ |
| Chiron vs Swiss Ephemeris | ≤ 0.98″ (its seas_18 orbit is older) |
| Chiron vs JPL Horizons apparent positions | ≤ 0.37″, a linear −0.22″/century drift from IAU 1976 vs IAU 2006 precession; < 0.08″ after removing it |
| Chiron table interpolation (grid midpoints) | ≤ 1.2 × 10⁻⁸ au (≤ 0.0004″) |
| Daily speeds | ≤ 8 × 10⁻⁵ °/day (Moon), ≤ 1.4 × 10⁻⁴ °/day (true node) |

Two conventions were adopted from this comparison: inside the polar circles the
Ascendant is the horizon point within 180° after the MC (otherwise the formula can return
the setting point), and the mean node now includes nutation in longitude like every other
body (it was 18″ off before; Human Design uses the true node, so no stored chart changes).

`golden_charts.yaml` holds regression snapshots (one per type/authority/definition
combination). Entries marked `verified: false` still need a manual cross-check
against an external calculator.
