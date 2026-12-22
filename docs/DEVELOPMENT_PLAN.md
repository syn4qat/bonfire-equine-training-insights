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

## v0.3 session analysis

Current work combines gait, heart rate, and stride frequency in the same exploration flow. Click a gait point to inspect its bout. Session data and heart-rate settings have their own views. Analytical limits and the coverage rules are in [project status](PROJECT_STATUS.md).

## v0.4 training diary and comparisons

Implementation complete and approved for merge. Further validation of the exploratory thresholds across horses remains open.

The archived Runalyze project groups pace with heart rate, compares splits, and aggregates activity by calendar week. Choochoo demonstrates a training diary and calendar. For Bonfire, use these ways to navigate and compare sessions while retaining equine measures and their units. [Runalyze pace and heart rate](https://github.com/Runalyze/Runalyze/blob/archive/inc/core/View/Activity/Plot/PaceAndHeartrate.php) · [Runalyze splits](https://github.com/Runalyze/Runalyze/blob/archive/inc/core/View/Splits/Table.php) · [Runalyze weekly chart](https://github.com/Runalyze/Runalyze/blob/archive/inc/draw/class.PlotWeekSumData.php) · [Choochoo training diary](https://github.com/andrewcooke/choochoo)

1. **Comparable repetitions.** Adapt running splits to a few manually chosen or click-selected bouts. Align them by seconds since onset and compare cadence, median or percentile HR, and coverage for the same gait. Keep the samples around onset visible so heart-rate lag can be interpreted. Compare pace or speed only for export variants that provide trustworthy distance or speed.
2. **Archive import.** The supplied export has 11 activity folders with paired summaries and time series inside a wrapper ZIP. The diary reads those members locally with size limits, verifies the activity starts and identifiers, stores the original sources and reports duplicates, conflicts and incomplete pairs. Synthetic fixtures cover the observed structure.
3. **Weekly training diary.** Group sessions by horse and the Monday of their local start week. Show the recorded duration and coverage, stack zone minutes with unknown time visible, and drill into a week's sessions. Distance coverage uses verified cumulative totals. A saved heart-rate reference recalculates the week's zones from covered sensor time.
4. **Gait and recovery trends.** Compare continuous gait bouts using heart-rate coverage and cadence after settling. Show final-stop checkpoints by activity type, preceding gait and stop-heart-rate band, with their individual sample counts. Review comparisons on additional exports and validate interpretation before introducing fitness scores or training-load targets.
5. **Monthly overview (implemented).** Surface unusual high and low bout medians before manual comparisons. Use within-month box plots and show session links and elapsed times for follow-up. Validate the exploratory thresholds on further horses and months.

Fixture commits use synthetic data. Keep archives and identifiable sessions local.
