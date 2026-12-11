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
| Keep the distance KPI for cumulative exports | Confirmed in the v0.2 product review |
| Classify mixed gait by recorded time and prefer the faster gait on ties | Approved for v0.3 |
| Add synthetic regression coverage and continuous integration | Complete in v0.2.0 |

## Architecture

- `app.py` provides the local entry point and the optional CSV preload for Python callers.
- `bonfire/data.py` validates the export structure and session metadata, parses time fields, and sorts observations.
- `bonfire/analysis.py` computes KPIs, zones, inferred gait and coverage independently of Dash.
- `bonfire/figures.py` and `bonfire/layout.py` build views and accessible feedback from processed results.
- `bonfire/callbacks.py` coordinates a single browser's current upload and reference. The callback replaces the session view and clears it on a validation error. Uploaded data is processed in memory.
- `tests/` uses synthetic fixtures for validation, calculations, figures and dashboard callbacks. GitHub Actions runs the suite on Python 3.12.

## v0.3 first version

1. **Time and data quality.** Calculate time-based summaries on elapsed intervals with explicit coverage. Verify optional cumulative gait clocks before using them to resolve mixed intervals. Initial gap cutoff is three times the median positive interval for each stream.
2. **Session and interval analytics.** Deliver estimated zone time, heart-rate statistics by assigned gait, and observed stride rates. Use 10-second confirmation for gait bouts and short interruptions. Show approximate gait transitions with before and after heart-rate averages when both windows are covered.
3. **Interval exploration.** Synchronize horizontal navigation and keep the analytical window explicit. Retain the approved dashboard identity, local upload, distance KPI and snapshot-based analyses.
4. **Post-stop observations.** Report covered heart-rate drops after a confirmed movement bout followed by uninterrupted no-stride time. Garmin recovery fields are outside this calculation.

Validate the first version against anonymized exports with irregular sampling, gradual transitions and pauses. Confirm cadence and optional counter semantics across more export variants. Preserve the session-level interval layer and its coverage metadata for a future comparison design. Multi-session storage, cross-session comparison views and GPS remain future proposals.

Use synthetic regression fixtures and document intentional changes to reported results. See [project status](PROJECT_STATUS.md) for the current limits.
