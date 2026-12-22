# Bonfire project status

Bonfire v0.2.0 is the first interactive single-session release, built on the engineering foundation. The product owner approved the functionality. The product owner merged v0.2.0 into main.

| Area | Foundation | v0.2 |
| --- | --- | --- |
| Session selection | CSV read at startup | Upload and replace one validated export from the dashboard |
| Heart rate reference | Python setting | Editable bpm reference, explicit cutoffs, and a separate recorded peak |
| Missing measurements | Blank distance shown as zero and empty gait donuts used placeholder values | Unavailable KPIs, chart gaps, empty states and sample coverage |
| Time and gait | Export row order, string duration and first-row zero deltas | Parsed elapsed time, sorted observations and explicit unknown gait |
| Presentation | Fixed grids, original chart styling | Full-width responsive primary timelines with zoom, pan and hover, plus a sortable, filterable, paginated stride table |

## Product approval

The heart rate and combined gait and heart rate timelines now use the full dashboard content width and dedicated responsive heights. The stride timeline also has a dedicated height. The zone distributions remain in a compact grid.

The product owner confirmed that the final distance value in the tested export is the session total and that the largest stride increase determines the gait in an interval with multiple increases. Those rules already match the current calculation for cumulative distance exports and complete, nondecreasing stride snapshots with a unique largest increase.

## Verification

- The starting commit `aa12cc5` passed seven baseline tests under Python 3.12.
- All 36 v0.2 tests passed under Python 3.12. They cover validation, analysis, figures and the Dash callback HTTP route with synthetic inputs. Dash emitted one pytest plugin deprecation warning. Headless Chromium verified selection and drag and drop, replacement, invalid uploads clearing old results, reference updates, grid sorting and filtering, and a 390 px viewport with no page overflow.
- Final verification used a fresh Python 3.12 environment. The full 36-test suite, dependency consistency check and Chromium smoke test passed. The Python runtime dependency audit found no known vulnerabilities, and the secret scan reported zero candidates. Removed screenshots returned HTTP 404.
- Release examples and test fixtures use synthetic input. The legacy export and screenshots were removed from the release tree. They remain in older Git commits.

## v0.2 release limits

- Only one session is displayed. Input compatibility is limited to the documented Garmin Blaze headers and CSV format. No session history, persistence, GPS analysis or multi-session comparisons are available.
- Distribution percentages count valid observations. They do not estimate time spent in a zone. Irregular sampling is retained and displayed on the actual elapsed-time scale.
- The first stride snapshot has no predecessor. Changes across missing or reset counters are unknown. A unique largest count increase remains the working gait inference when several counters increase.
- The distance metric retains the maximum valid value. In a cumulative export like the one reviewed, the final recorded distance is the session total. Other export variants may use different semantics.
- The application is intended for local use. Its Dash development server has no user authentication.
- The heart rate reference is exploratory. Zone methodology retains the approved thresholds and interval inclusivity.


## v0.3 on main

- Analysis, Session data and Settings have separate views. Analysis has two linked timelines and a click-to-select gait window. Stride frequency is in the gait tooltip and interval summary. Session data holds the snapshot distributions and stride table.
- Mixed gait uses the largest usable recorded gait-time change, with faster gait as the tie-breaker. A click extends across interruptions shorter than 10 seconds. Missing or unknown intervals break the window. Selections with less than 10 assigned seconds are labeled as short segments.
- Gait statistics report assigned seconds, heart-rate coverage, the time-weighted mean and P10/P90, and the observed minimum and maximum. Heart rate can lag gait.
- Recovery is a session-level reading for the final continuous recorded no-stride period after movement. Checkpoints require recorded stride and heart-rate coverage. This applies independently of Garmin recovery settings.
- Interval distance requires recorded readings at both selected bounds and nondecreasing readings in between. The interpretation relies on cumulative distance.

## v0.4.0 training diary

- The training diary imports paired Garmin Blaze files from a direct ZIP or a single wrapper ZIP into local SQLite. It retains the original summary and time series, and reports duplicate, conflicting and invalid activities.
- Weekly zone estimates use one saved reference per horse. The archive has timestamp offsets, so weeks follow the local activity start dates. The diary exposes unknown heart-rate time, edge-week uncertainty and distance coverage.
- The weekly chart opens session choices, and an imported activity opens the existing single-session analyzer. Session data includes the Garmin summary.
- Bout comparisons use the same horse, activity type and gait. Profiles align at bout onset and use the covered period after the first 10 seconds for summary metrics. Recovery groups use the preceding gait and 10-bpm stop range as a proxy for similar effort. Heart-rate lag, terrain and conditions can still affect comparisons.
- The supplied archive has one horse, so tests use synthetic examples for isolation and time-zone boundaries. Horse identity currently uses the exported name.
- Monthly heart-rate boxes compare eligible bout medians by horse, local calendar month, activity type and gait. Sparse or zero-spread groups remain visible without flags. The view uses stored bouts and requires no reimport.

### v0.4.0 verification

The product owner approved the diary and comparison workflow for merge. All 59 local tests passed under Python 3.12 and the dependency check passed. Chromium checks covered desktop and mobile layouts, monthly flags and opening a session from the chart. The README screenshots use synthetic sessions.
