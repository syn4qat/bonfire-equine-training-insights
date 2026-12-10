# Bonfire project status

The engineering foundation is complete on `feature/engineering-foundation`. Bonfire currently provides a local, single-session dashboard for a compatible Garmin Blaze CSV. Analytical fixes, dashboard refinements, and upload are proposals awaiting product-owner approval. See the [Development plan](DEVELOPMENT_PLAN.md) for priorities and acceptance criteria.

## Implemented

- Startup reads the default `data/TimeSeriesData.csv`. Python callers can supply another path and a heart rate zone reference through `create_app`. Relative paths supplied by the caller follow the caller's working directory. The default CSV and stylesheet resolve from the project directory.
- The dashboard displays session metadata, duration, observed peak heart rate, and a distance KPI. It provides stride and gait, heart rate, and combined timelines, as well as zone-by-gait donuts and an interactive stride-observation grid.
- The foundation separated CSV loading, Pandas calculations, Plotly charts, and Dash layout. Existing calculations and dashboard output were preserved. The zone reference defaults to 216 bpm. The existing zone thresholds are 50%, 60%, 70%, 80%, and 90% of the reference. Intervals exclude their lower bound and include their upper bound.
- `d8b83d8` added the synthetic CSV fixture and dashboard characterization tests. `c0d2183` extracted the modules, added analysis and startup coverage, and updated the README.

## Verification baseline

- Four characterization tests passed against the original implementation. Seven tests passed after the extraction using Python 3.15 and the pinned runtime requirements. `pip check` and `git diff --check` passed. Dash's pytest plugin emitted one deprecation warning.
- The checked-in export produced identical serialized Dash layouts before and after the extraction. The CLI served the dashboard over HTTP when launched from `/tmp`. Browser interactions were outside the automated checks.
- The checked-in export contains 3,365 observations spaced one second apart and 841 stride snapshots spaced four seconds apart. Among the 840 stride intervals there were no counter decreases or intervals with increases in multiple gait counters. Distance and GPS fields are blank. This export cannot validate distance semantics, mixed gait intervals, counter resets, or irregular sampling.

## Reproduce locally

Create a virtual environment and use Python 3.11 or newer for the pinned dependencies. Python 3.15 was used for the foundation verification.

```bash
python -m pip install -r requirements.txt
python -m pip install pytest
python -m pytest
python app.py
```

Open the local address printed by Dash. Inspect the KPI row, timelines, legends and hover text, donuts, and table sorting and filtering. The test suite uses synthetic data. Use the checked-in export only for local compatibility checks unless its provenance has been confirmed for broader use.

## Outstanding and next steps

- **Critical.** Blank distance displays as zero. Stride inference can misclassify incomplete, reset, tied, or unordered counters. Distribution percentages obscure missing heart rate coverage. Startup lacks a validation boundary for bad files and mixed metadata.
- **Recommended.** Fix duration formatting beyond an hour, clarify the distinction between the configured zone reference and the observed peak, make the layout responsive, and measure startup and layout payload before further performance work.
- **Planned.** CSV upload, callbacks, multi-session analysis, and GPS exploration are absent. The dashboard has no control for the zone reference.
- **Next review.** Seek approval for the analytical correctness milestone, then add synthetic regression fixtures and document each intentional change to reported results. Confirm cumulative distance semantics with representative exports before expanding that calculation.
