# Bonfire project status

Bonfire v0.2 adds interactive single-session analysis on top of the engineering foundation in `feature/engineering-foundation`.

| Area | Foundation | v0.2 |
| --- | --- | --- |
| Session selection | CSV read at startup | Upload and replace one validated export from the dashboard |
| Heart rate reference | Python setting | Editable bpm reference, explicit cutoffs, and a separate recorded peak |
| Missing measurements | Blank distance shown as zero and empty gait donuts used placeholder values | Unavailable KPIs, chart gaps, empty states and sample coverage |
| Time and gait | Export row order, string duration and first-row zero deltas | Parsed elapsed time, sorted observations and explicit unknown gait |
| Presentation | Fixed grids, original chart styling | Responsive controls, KPIs, timelines and sortable, filterable, paginated observations |

## Verification

- The starting commit `aa12cc5` passed seven baseline tests under Python 3.12.
- All 36 v0.2 tests passed under Python 3.12. They cover validation, analysis, figures and the Dash callback HTTP route with synthetic inputs. Dash emitted one pytest plugin deprecation warning. Headless Chromium verified selection and drag and drop, replacement, invalid uploads clearing old results, reference updates, grid sorting and filtering, and a 390 px viewport with no page overflow.
- The checked-in export is a local compatibility check only. It has 3,365 observations and 841 stride snapshots. The before-and-after check preserved duration, peak heart rate, zone assignments and observation counts. Blank distance changed from zero to unavailable. Exactly one gait label changed, from “No Stride” to “Unknown” at the first snapshot. Use synthetic data for demonstrations and screenshots.

## Remaining limits

- Only one session is displayed. Input compatibility is limited to the documented Garmin Blaze headers and CSV format. No session history, persistence, GPS analysis or multi-session comparisons are available.
- Distribution percentages count valid observations. They do not estimate time spent in a zone. Irregular sampling is retained and displayed on the actual elapsed-time scale.
- The first stride snapshot has no predecessor. Changes across missing or reset counters are unknown. A unique largest count increase remains the working gait inference when several counters increase.
- The distance metric retains the maximum valid value. Additional representative exports are needed to determine which distance measurements can be interpreted as totals.
- The heart rate reference is exploratory. Zone methodology retains the approved thresholds and interval inclusivity.
