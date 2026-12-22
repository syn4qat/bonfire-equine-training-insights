# Bonfire — Equine Training Insights

Bonfire is an independent Python dashboard for exploring training sessions exported from Garmin Blaze. It uses Dash, Plotly, Pandas and Dash AG Grid to show session metrics, inferred gait, heart rate and stride observations.

## Bonfire v0.4 development preview

Import Garmin Blaze ZIP exports into a local training diary. Review weekly duration and time in heart-rate zones, open any imported session for the interactive timelines, and compare gait bouts and final-stop recovery across sessions. Individual CSV uploads are available in **Analysis**.

## Get started

Use Python 3.11 or newer. GitHub Actions uses Python 3.12.

```bash
git clone https://github.com/syn4qat/bonfire-equine-training-insights.git
cd bonfire-equine-training-insights
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

On Windows PowerShell, activate the environment with `.venv\Scripts\Activate.ps1`. Open the address printed by Dash, usually `http://127.0.0.1:8050`.

1. Choose or drop a Garmin Blaze CSV into **Training session**. Use `tests/fixtures/session.csv` for a synthetic example.
2. Enter a positive, finite **Maximum heart rate reference (bpm)** and press Enter or leave the field. The boundaries, chart colors and distribution update together. The recorded peak stays tied to the session measurements.
3. Drop a different file to replace the session. A rejected file clears the previous result and shows the reason.

The browser sends the CSV to the local Dash process for in-memory analysis. Reloading clears the browser's selection. Start Bonfire on your own computer using the default loopback address. The development server has no user authentication. Keep personal sessions outside the checkout or in the ignored `data/` directory, and use the synthetic fixture for demonstrations.

## Use the training diary

1. Open **Training diary** and upload the Garmin ZIP. Each activity folder needs a UTF-8 `ActivitySummary.csv` and `TimeSeriesData.csv`. Bonfire accepts the export ZIP directly or inside one wrapper ZIP. **Import details** lists new sessions, duplicates and activities needing review.
2. Select a horse. Set and save its zone reference to compare the weeks using the same thresholds. Click a weekly bar or select its start date, then choose a session and **Open in Analysis**. Session data includes the original Garmin summary alongside the existing analysis.
3. In **Monthly heart rate by gait**, choose a calendar month and activity type. Each point is one eligible bout’s time-weighted median. Click a point to open its session or expand **Review flagged bouts** for timestamps. The manual comparison below still covers all months.
4. Choose an activity type and gait, then select two to eight bouts. The timelines start at the bout onset. The comparison uses continuous bouts of at least 30 seconds with at least 90% heart-rate coverage after the first 10 seconds. Mean stride frequency uses complete stride intervals after settling. The cadence plot shows median heart rate and P10–P90.
5. Choose a group in **Final-stop recovery** to compare eligible 10-, 30- and 60-second drops. Groups use the same activity type, preceding gait and 10-bpm stop-heart-rate band as a proxy for comparable effort. Each checkpoint shows its own session count.

The monthly box spans the 25th to 75th percentiles (linear interpolation) with a line at the median. Whiskers reach the outermost unflagged values. Diamonds fall strictly more than 1.5 box widths beyond either edge. Flags require at least eight bouts across three sessions and a nonzero box width. These are exploratory guardrails. Each bout counts equally, so sessions with many repetitions influence the range more. The chart can miss brief peaks and shifts affecting the whole month. Check the preceding gait and effort before interpreting a flag.

The diary stores imports and per-horse references in `data/diary.sqlite3`, an ignored local database. Set `BONFIRE_DIARY_PATH` to use another file. Imported activities persist across restarts. Bonfire groups records by the exported horse name and uses the activity's local start date. Weeks at the edges of the recorded date range may be partial. Weekly distance counts only sessions whose nondecreasing time-series distance agrees with the Garmin summary within one meter. Identical repeat imports reuse the first entry. Exports with the same horse and start time but different contents are reported for review.

The upload cap is 32 MiB for the ZIP, 128 MiB of advertised unpacked members and 10 MiB per CSV. Bonfire reads members in memory.

## Analyze a training interval

In **Analysis**, click a point in **Gait and heart rate** to select its bout. The two linked timelines highlight the window. Hover over the same plot to see the stride frequency for a snapshot's interval. Use **From (s)** and **To (s)** to select any passage by keyboard, or zoom and choose **Use chart view**. **Full session** clears the analytical selection.

The interval summary reports time in each heart-rate zone, stride frequency and heart-rate statistics by assigned gait. **Session data** holds the observation distributions and the sortable stride table. **Settings** holds your maximum heart-rate reference and current zone boundaries.

## Compatible CSV exports

Select one comma-separated UTF-8 file of up to 10 MiB. The required headers are `Timestamp`, `Horse Name`, `Activity Type`, `Activity Duration`, `Distance (m)`, `Heart Rate`, and the four stride count columns for `Gallop`, `Canter/Light Gallop`, `Trot/Jog`, and `Walk`. See the synthetic fixture for exact header spelling.

Each file must identify one horse and activity type. Metadata can be blank on individual rows when the remaining values agree. Each row needs a valid, unique timestamp and a unique elapsed duration in `HH:MM:SS` format with optional fractional seconds. Out-of-order rows are sorted by elapsed duration. Duplicate times and conflicting timestamp/duration order are rejected. Measurements can be missing. Garmin's four cumulative `Time in Gait <gait>` fields are optional clock durations. When `Time in Gait Rest` is present, the five changes must add up to the snapshot interval. All used counters must be nondecreasing.

## Reading the dashboard

- **Heart rate zones.** The reference defaults to 216 bpm. The existing boundaries are 50%, 60%, 70%, 80%, and 90% of the reference. Each interval excludes its lower bound and includes its upper bound. Nonpositive, missing and invalid heart rate measurements leave gaps. A line segment takes the zone of its ending observation.
- **Duration and distance.** Duration is the maximum parsed elapsed duration. Distance is the maximum valid recorded distance, with missing measurements shown as unavailable. For a cumulative distance export with nondecreasing measurements, this is the last valid distance and represents the session total.
- **Assigned gait.** When usable gait times are available, the moving gait with the greatest time increase wins. A tie goes to the faster gait, ordered Gallop, Canter/Light Gallop, Trot/Jog, Walk. Without usable times, a complete count interval with only one increase can still be assigned. Mixed counts with missing or inconsistent times, first snapshots, incomplete comparisons and resets are unknown. All-zero stride deltas indicate “No Stride” unless usable gait times indicate movement.
- **Bout selection.** Bonfire follows the clicked gait backward and forward, bridging known interruptions shorter than 10 seconds. An interruption of 10 seconds or more, unknown gait, or a gap ends the selection at the last matching boundary. The selected span can include interruptions. Its assigned time counts only the clicked gait, with under 10 assigned seconds labeled a short segment.
- **Time and stride coverage.** Estimated zone time uses the zone of the ending reading, with valid heart rate at both ends. Heart-rate and stride intervals longer than three times their respective median spacing are treated as gaps. Stride frequency is the summed stride increase per minute for each interval. Selected stride totals include complete intervals only. Gait-level heart-rate statistics describe the assigned interval, including mixed intervals that have a time-based winner. The stride snapshots give no ordering within such intervals.
- **Heart rate by gait.** Assigned seconds and heart-rate coverage are shown separately. Mean and P10–P90 are weighted by covered time. Lowest and highest are observed readings. The percentiles reduce the influence of brief extremes. Heart rate can lag changes in gait.
- **After the final stop.** Recovery uses only the last recorded, continuous no-stride period after movement, with at least 10 seconds of zero counts and stride observations near the end of the session. The table reports BPM drops at 10, 30 and 60 seconds where heart-rate and no-stride coverage reach the checkpoint. This is a descriptive measure.
- **Distribution.** Donuts report the share of valid heart rate observations within each inferred gait. They show missing or invalid readings separately. Sample shares can differ from elapsed-time shares, particularly with irregular sampling.

The Analysis view displays one session at a time. The diary summarizes recorded training and highlights missing heart-rate coverage. Large archives can take longer to process. The visualizations are exploratory. They are not veterinary advice or validated recommendations for a horse's training intensity.

## Develop and test

```bash
python -m pip install pytest
python -m pip check
python -m pytest
```

The tests use synthetic CSV data and Dash's HTTP test client. GitHub Actions runs the same suite on Python 3.12. To verify the UI manually, upload the fixture, set the reference to 140 bpm in **Settings**, and check that the first stride observation changes from No Zone to Zone 3. Drop a CSV with missing headers and check that the error replaces the session view. Select the fixture again, open **Session data** to try sorting and filtering the stride grid, and resize the browser to a narrow viewport. Set the analysis window to 2–8 seconds and check that the zone-time table shows six covered seconds. Use a chart zoom to set a different window and check that only **Use chart view** updates the selection.

`app.py` composes the application. Python callers can preload a session with `create_app(csv_path=..., zone_reference_bpm=...)` and pass `diary_path` to choose a separate diary database. The `bonfire/` package separates CSV validation, analysis, figures, layout and callbacks. The analysis layer is independent of Dash.

See the [project status](docs/PROJECT_STATUS.md), [development plan](docs/DEVELOPMENT_PLAN.md), and [changelog](CHANGELOG.md) for limitations and priorities.

Bonfire is an independent, unofficial project. It is not affiliated with, endorsed by, or sponsored by Garmin Ltd. Garmin and Blaze are referenced to identify the compatible data source.
