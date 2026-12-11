# Bonfire development plan

Bonfire is a local, independent analytics dashboard for Garmin Blaze CSV exports. The product owner approves analytical semantics and architectural changes.

| Decision or milestone | Status |
| --- | --- |
| Keep the local Python, Pandas, Dash, Plotly and Dash AG Grid stack | Approved |
| Characterize existing behavior and extract the analysis pipeline | Complete |
| Preserve the approved heart rate thresholds and the configurable 216 bpm default | Complete in v0.2.0 |
| Add one-session CSV upload, reference controls and dashboard styling | Complete and accepted |
| Give the primary timelines more space for detailed exploration | Complete and accepted |
| Correct missing-measurement, elapsed-time and stride-comparison defects | Complete in v0.2.0 |
| Keep the distance KPI for cumulative exports and use the largest stride increase for mixed-gait intervals | Confirmed in the v0.2 product review |
| Add synthetic regression coverage and continuous integration | Complete in v0.2.0 |

## Architecture

- `app.py` provides the local entry point and the optional CSV preload for Python callers.
- `bonfire/data.py` validates the export structure and session metadata, parses time fields, and sorts observations.
- `bonfire/analysis.py` computes KPIs, zones, inferred gait and coverage independently of Dash.
- `bonfire/figures.py` and `bonfire/layout.py` build views and accessible feedback from processed results.
- `bonfire/callbacks.py` coordinates a single browser's current upload and reference. The callback replaces the session view and clears it on a validation error. Uploaded data is processed in memory.
- `tests/` uses synthetic fixtures for validation, calculations, figures and dashboard callbacks. GitHub Actions runs the suite on Python 3.12.

## Proposed v0.3 priorities

1. **Validate export variants and surface data quality.** Review anonymized exports with irregular sampling, missing measurements, mixed gait counter changes and resets. Translate each supported case into a synthetic fixture. Provide actionable feedback on incompatible exports and show coverage for supported inputs. Confirm cumulative distance behavior for each additional export variant before treating its maximum as a session total.
2. **Specify elapsed-time summaries.** Agree on how to attribute intervals across measurement gaps, zone transitions and unknown gait. After approval, show elapsed time and its coverage separately from observation counts. Verify the policy against synthetic sessions with known intervals before displaying time percentages.
3. **Link equivalent timeline views.** Evaluate whether the same time range should follow zoom, pan and reset across the primary charts. Verify that a single-session upload and smaller viewports remain easy to navigate.

Treat multi-session comparisons and GPS as later proposals. Multi-session comparison depends on stable single-session metrics. GPS evaluation requires representative coordinates. The v0.3 priorities are proposed work and remain pending product-owner review.

Use synthetic regression fixtures and document any approved change to reported results. See [project status](PROJECT_STATUS.md) for the current limits.
