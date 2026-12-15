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

## Proposed charts and Garmin archive exploration

The archived Runalyze project groups pace with heart rate, compares splits, and aggregates activity by calendar week. Choochoo demonstrates a training diary and calendar. For Bonfire, use these ways to navigate and compare sessions while retaining equine measures and their units. [Runalyze pace and heart rate](https://github.com/Runalyze/Runalyze/blob/archive/inc/core/View/Activity/Plot/PaceAndHeartrate.php) · [Runalyze splits](https://github.com/Runalyze/Runalyze/blob/archive/inc/core/View/Splits/Table.php) · [Runalyze weekly chart](https://github.com/Runalyze/Runalyze/blob/archive/inc/draw/class.PlotWeekSumData.php) · [Choochoo training diary](https://github.com/andrewcooke/choochoo)

1. **Comparable repetitions.** Adapt running splits to a few manually chosen or click-selected bouts. Align them by seconds since onset and compare cadence, median or percentile HR, and coverage for the same gait. Keep the samples around onset visible so heart-rate lag can be interpreted. Compare pace or speed only for export variants that provide trustworthy distance or speed.
2. **Archive feasibility.** Inspect an example ZIP locally. Inventory member types, layouts and timestamp fields, and check how horse identity and activity identifiers are represented. Determine whether the export has session summaries, sensor time series, or both. Prove import with synthetic fixtures for the observed structure. For an eventual importer, inspect members without extracting the archive, bound decompressed bytes, reject encrypted or unsupported members with clear messages, and report groups of duplicates and incomplete activities.
3. **Weekly training diary.** Start with activity counts and elapsed training time per horse and local calendar week. Mark incomplete weeks and missing days explicitly. Add comparable distance only for verified cumulative totals. Add a stacked zone-time breakdown with unknown time visible when the archive has sufficient heart-rate time series. Use one comparable zone reference for the comparison and drill from each week into its sessions.
4. **Gait and recovery trends.** After validating the archive, compare matched-gait cadence and covered heart-rate ranges across sessions, and chart final-stop drops only for sessions with comparable follow-up. Show coverage and sample counts so sparse weeks do not look like systematic changes. Leave fitness scores and training-load targets for separate validation.

Fixture commits use synthetic data. Keep archives and identifiable sessions local.
