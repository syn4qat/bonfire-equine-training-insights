# Bonfire — Equine Training Insights

Bonfire is an independent Python dashboard for exploring training sessions exported from Garmin Blaze. It uses Dash, Plotly, Pandas and Dash AG Grid to show session metrics, inferred gait, heart rate and stride observations.

## Bonfire v0.3 development preview

Open and replace a single training session with a CSV upload. Explore heart rate and gait on full-width interactive timelines with zoom, pan and hover. Secondary charts summarize heart rate zones by gait, and the paginated stride table supports sorting and filtering.

## Get started

Use Python 3.11 or newer. The v0.2 workflow was verified with Python 3.12.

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

## Analyze a training interval

Use **From (s)** and **To (s)** to select a passage or zoom a chart and choose **Use chart view**. All four timelines share the horizontal viewport. Zooming and panning leave the analytical selection in place. **Full session** resets the analytical selection.

The interval summary reports estimated time in each heart-rate zone, valid heart-rate coverage, heart-rate statistics by assigned gait, and stride frequency. Observation-based zone distributions and the full-session cards remain available.

## Compatible CSV exports

Select one comma-separated UTF-8 file of up to 10 MiB. The required headers are `Timestamp`, `Horse Name`, `Activity Type`, `Activity Duration`, `Distance (m)`, `Heart Rate`, and the four stride count columns for `Gallop`, `Canter/Light Gallop`, `Trot/Jog`, and `Walk`. See the synthetic fixture for exact header spelling.

Each file must identify one horse and activity type. Metadata can be blank on individual rows when the remaining values agree. Each row needs a valid, unique timestamp and a unique elapsed duration in `HH:MM:SS` format with optional fractional seconds. Out-of-order rows are sorted by elapsed duration. Duplicate times and conflicting timestamp/duration order are rejected. Measurements can be missing. Garmin's four cumulative `Time in Gait <gait>` fields are optional clock durations. When `Time in Gait Rest` is present, the five changes must add up to the snapshot interval. All used counters must be nondecreasing.

## Reading the dashboard

- **Heart rate zones.** The reference defaults to 216 bpm. The existing boundaries are 50%, 60%, 70%, 80%, and 90% of the reference. Each interval excludes its lower bound and includes its upper bound. Nonpositive, missing and invalid heart rate measurements leave gaps. A line segment takes the zone of its ending observation.
- **Duration and distance.** Duration is the maximum parsed elapsed duration. Distance is the maximum valid recorded distance, with missing measurements shown as unavailable. For a cumulative distance export with nondecreasing measurements, this is the last valid distance and represents the session total.
- **Assigned gait.** When usable gait times are available, the moving gait with the greatest time increase wins. A tie goes to the faster gait, ordered Gallop, Canter/Light Gallop, Trot/Jog, Walk. Without usable times, a complete count interval with only one increase can still be assigned. Mixed counts with missing or inconsistent times, first snapshots, incomplete comparisons and resets are unknown. All-zero stride deltas indicate “No Stride” unless usable gait times indicate movement.
- **Confirmed bouts.** A gait must accumulate at least 10 assigned seconds. A return within 10 seconds bridges a known interruption. After 10 consecutive seconds in other gaits, the former bout ends at its last matching boundary. Missing data or unknown gait ends a bout at the last matching boundary. A bout's assigned seconds exclude interruptions.
- **Time and stride coverage.** Estimated zone time uses the zone of the ending reading, with valid heart rate at both ends. Heart-rate and stride intervals longer than three times their respective median spacing are treated as gaps. Stride frequency is the summed stride increase per minute for each interval. Selected stride totals include complete intervals only. Gait-level heart-rate statistics describe the assigned interval, including mixed intervals that have a time-based winner. The stride snapshots give no ordering within such intervals.
- **After movement stops.** A confirmed movement bout followed immediately by at least 10 continuous seconds without counted strides qualifies for an exploratory reading. The summary shows the observed drop in BPM from the stop to 10, 30 and 60 seconds where contiguous heart-rate and no-stride coverage reach the checkpoint. Garmin recovery fields are unused. The drop is a descriptive measure.
- **Approximate transitions.** Adjacent confirmed movement bouts can show an estimated change time and the mean heart rate in the 10 covered seconds on either side. The stride sampling interval limits timing precision.
- **Distribution.** Donuts report the share of valid heart rate observations within each inferred gait. They show missing or invalid readings separately. Sample shares can differ from elapsed-time shares, particularly with irregular sampling.

Bonfire displays one session at a time and has no saved session history or GPS view. Large uploads can take longer to redraw. The visualizations are exploratory. They are not veterinary advice or validated recommendations for a horse's training intensity.

## Develop and test

```bash
python -m pip install pytest
python -m pip check
python -m pytest
```

The tests use synthetic CSV data and Dash's HTTP test client. GitHub Actions runs the same suite on Python 3.12. To verify the UI manually, upload the fixture, set the reference to 140 bpm, and check that the first stride observation changes from No Zone to Zone 3. Drop a CSV with missing headers and check that the error replaces the session view. Select the fixture again, try sorting and filtering the stride grid, and resize the browser to a narrow viewport. Set the analysis window to 2–8 seconds and check that the zone-time table shows six covered seconds. Use a chart zoom to set a different window and check that only **Use chart view** updates the selection.

`app.py` composes the application. Python callers can preload a session with `create_app(csv_path=..., zone_reference_bpm=...)`. The `bonfire/` package separates CSV validation, analysis, figures, layout and callbacks. The analysis layer is independent of Dash.

See the [project status](docs/PROJECT_STATUS.md), [development plan](docs/DEVELOPMENT_PLAN.md), and [changelog](CHANGELOG.md) for limitations and priorities.

Bonfire is an independent, unofficial project. It is not affiliated with, endorsed by, or sponsored by Garmin Ltd. Garmin and Blaze are referenced to identify the compatible data source.
