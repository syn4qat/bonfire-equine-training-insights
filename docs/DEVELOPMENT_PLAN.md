# Bonfire development plan

Bonfire is a local, independent analytics dashboard for Garmin Blaze CSV exports. It helps users explore relationships between heart rate, stride-counter changes, and inferred gait during equine training. The dashboard complements Garmin's application. Physiological interpretations are exploratory.

## Decisions and approval

| Decision or milestone | Status |
| --- | --- |
| Keep the local Python, Pandas, Dash, Plotly, Dash AG Grid, HTML, and CSS stack | Approved project constraint |
| Establish characterization tests, modularize the pipeline, and document existing behavior | Approved and implemented |
| Preserve existing calculations during foundation extraction and make the 216 bpm zone reference configurable from Python | Approved and implemented |
| Correct analytical behavior, refine the dashboard, and add CSV upload | Proposed, pending product-owner approval |
| Add multi-session analysis, linked zoom, or GPS exploration | Optional proposals |

The product owner approves analytical semantics and architectural changes. The ordering below is the proposed roadmap following the approved foundation. See [Project status](PROJECT_STATUS.md) for what is present in the branch.

## Architecture and data flow

| Layer | Current responsibility |
| --- | --- |
| `app.py` | `python app.py` starts Dash locally. `create_app(csv_path=..., zone_reference_bpm=...)` composes the pipeline. Default CSV and assets resolve relative to the project. Importing the module does not read the CSV. |
| `bonfire/data.py` | `load_session_csv` reads one export using Pandas CSV defaults. Schema and value validation are proposed. |
| `bonfire/analysis.py` | `analyze_session` copies the export, parses timestamps and durations, derives heart rate zones and gait, and returns a `SessionAnalysis` with metadata, KPIs, full and stride-only DataFrames, and sample counts by gait and zone. It has no Dash dependency. |
| `bonfire/figures.py` | Builds the gait timeline, zone-colored heart rate timeline, combined gait/zone scatter, and five donuts. The heart rate traces share the time axis and mask values using each row and its next row's zone. |
| `bonfire/layout.py` and `assets/style.css` | Assemble and style the header, KPI cards, figures, and sortable, filterable, resizable grid. The grid currently serializes almost all stride rows' columns, omitting recovery fields. |
| `tests/` | Synthetic CSV characterization, calculation tests, and Dash test-client checks. |

The current loader and analysis expect `Timestamp`, `Horse Name`, `Activity Type`, `Activity Duration`, `Distance (m)`, `Heart Rate`, and the four `Stride Count` columns for Gallop, Canter/Light Gallop, Trot/Jog, and Walk. Stride snapshots are sparse. Analysis drops rows with all four stride counters missing before differencing the remaining rows. The highest delta assigns gait and a zero sum assigns “No Stride.” The combined scatter and zone summaries pair inferred gait with heart rate on the same row. The donuts count samples with a recognized zone.

Keep the current module boundaries. Add validation at the loading boundary as input support expands. Keep calculation rules in the Pandas analysis layer and presentation rules in the figures and layout layers. Add a callbacks module when upload introduces interactive state. DataFrames and small explicit result types fit the current scope.

## Technical assessment

### Critical correctness issues

| Finding | Current behavior and impact |
| --- | --- |
| Missing distance | Blank distance is filled with zero before the maximum is taken. Every distance value in the checked-in export is blank, so the KPI incorrectly implies zero measured distance. Taking the maximum also presumes cumulative distance semantics. |
| Stride inference | Undefined deltas become zero. Input order controls comparisons, ties favor the first column, and negative deltas can cancel positive ones. The first snapshot is labeled “No Stride” even though it has no preceding snapshot. Resets, partial records, and reordered rows can distort inferred gait. |
| Distribution denominator | Unknown heart rate is excluded, and a gait without observations gets a synthetic 100% “No Data” slice. Irregular cadence makes sample percentages unsuitable as elapsed-time percentages. |
| Input failures and mixed sessions | Missing files, missing headers, empty exports, and malformed values can fail at startup. The first row supplies horse and activity labels, which can misrepresent an export with conflicting metadata. |
| Zone interpretation | The 216 bpm default is configurable in Python but absent from the dashboard. The KPI reports a measured peak and the zones use a configured reference. The UI needs to identify both. |

### Recommended improvements

- Parse the duration KPI from elapsed time. The raw maximum currently compares strings, and the synthetic date axis uses `%M:%S`, which wraps after an hour. Define the line color at zone transitions and show gaps at missing heart rate readings.
- Keep the KPI and chart hierarchy. Align the timelines, improve contrast for pale zone colors, reduce repeated legends, and show each distribution's count and coverage. Add responsive layouts for the fixed four-column KPI grid and two-column donut grid. Give primary table fields clear labels and units.
- Use narrower grid payloads and measure startup time and serialized layout size on the bundled export and a longer synthetic session. The foundation removed repeated full-frame copies in the heart rate chart. Repeated time-axis data and eager construction of eight figures are still present. No performance bottleneck has been established.
- Confirm provenance with the product owner before reusing the checked-in export or screenshots as public examples. They contain identifying session details. Add only synthetic fixtures to source control.

### Optional enhancements

Consider shared zoom once elapsed-time axes align. Revisit multi-session trends after single-session validation and upload are stable. GPS work requires representative exports containing coordinates. The checked-in export has none.

## Prioritized roadmap

1. **Foundation — complete.** Characterize current calculations with synthetic data, extract the pipeline, preserve the entry point, expose the existing zone reference as a Python setting, and document the verification baseline.
2. **Analytical correctness — proposed next milestone.** Validate usable elapsed time and session metadata, sort by parsed elapsed time, detect duplicate elapsed times, and report actionable failures. Allow missing optional measurements and show unavailable states. Calculate and display duration consistently beyond an hour. Preserve missing distance and confirm cumulative semantics before applying a maximum to further export variants. Preserve the existing heart rate zone percentages and boundary inclusivity, expose the reference, distinguish peak recorded heart rate, and treat missing, nonnumeric, nonfinite, and nonpositive heart rate as unavailable. Break heart rate lines at explicit missing readings and color segments by their ending observation's zone.
3. **Gait and coverage — part of the proposed correctness milestone.** Compare consecutive usable counter snapshots. The first snapshot, incomplete comparisons, and decreases yield unknown gait. Valid zero deltas yield “No Stride.” Preserve a unique largest positive delta as inferred gait, mark tied positive maxima unknown, and leave unsampled rows unclassified. Keep zone distributions sample-based, show the valid-heart-rate denominator and the count with missing heart rate, and render empty distributions without fabricated samples.
4. **Dashboard refinement — proposed.** Align elapsed-time scales, use a consistent palette and legend, add responsive grids, and narrow the default table while preserving sorting and filtering. Measure startup and payload before considering additional optimization.
5. **CSV upload — proposed, separate milestone.** Reuse the startup pipeline and validate a single CSV before updating the view. Keep the last valid view if validation fails and show the error. Keep uploads local to the running app with no persistence.
6. **Optional work.** Evaluate shared zoom, multi-session comparisons, and GPS when the preceding milestones and representative exports support them.

## Test strategy and acceptance

- Use pytest with small synthetic exports. Extend unit and pipeline coverage for missing headers and measurements, malformed values, conflicting metadata, duplicate and unordered times, sessions over an hour, zero versus absent distance, zone edges, irregular sampling, missing and reset stride counters, ties, and empty or partially covered distributions.
- Assert chart behavior and layout structure with Plotly figures and Dash test-client responses. Cover elapsed-time labels, zone segment colors, explicit gaps, sample denominators, and empty states. Add upload success, validation failure, and previous-view retention tests with the upload milestone.
- Before review, compare the bundled session locally and explain every intentional result change. Check desktop and narrow layouts, hover, legends, and grid filtering in a browser. Report exact test commands, results, limitations, and manual verification steps.
