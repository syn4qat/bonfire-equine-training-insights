# Bonfire — Equine Training Insights

Bonfire is an independent Python dashboard for exploring training sessions exported from Garmin Blaze. It uses Dash, Plotly, Pandas and Dash AG Grid to show session metrics, inferred gait, heart rate and stride observations.

## Bonfire v0.2.0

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

## Compatible CSV exports

Select one comma-separated UTF-8 file of up to 10 MiB. The required headers are `Timestamp`, `Horse Name`, `Activity Type`, `Activity Duration`, `Distance (m)`, `Heart Rate`, and the four stride count columns for `Gallop`, `Canter/Light Gallop`, `Trot/Jog`, and `Walk`. See the synthetic fixture for exact header spelling.

Each file must identify one horse and activity type. Metadata can be blank on individual rows when the remaining values agree. Each row needs a valid, unique timestamp and a unique elapsed duration in `HH:MM:SS` format with optional fractional seconds. Out-of-order rows are sorted by elapsed duration. Duplicate times and conflicting timestamp/duration order are rejected. Measurements can be missing.

## Reading the dashboard

- **Heart rate zones.** The reference defaults to 216 bpm. The existing boundaries are 50%, 60%, 70%, 80%, and 90% of the reference. Each interval excludes its lower bound and includes its upper bound. Nonpositive, missing and invalid heart rate measurements leave gaps. A line segment takes the zone of its ending observation.
- **Duration and distance.** Duration is the maximum parsed elapsed duration. Distance is the maximum valid recorded distance, with missing measurements shown as unavailable. For a cumulative distance export with nondecreasing measurements, this is the last valid distance and represents the session total.
- **Inferred gait.** A complete, nondecreasing pair of stride snapshots supports gait inference. The largest unique positive change determines gait. All-zero changes are labeled “No Stride.” First snapshots, incomplete comparisons, resets and tied maxima are labeled “Unknown.” Rows without any stride counts are omitted from the stride view.
- **Distribution.** Donuts report the share of valid heart rate observations within each inferred gait. They show missing or invalid readings separately. Sample shares can differ from elapsed-time shares, particularly with irregular sampling.

Bonfire displays one session at a time and has no saved session history or GPS view. Large uploads can take longer to redraw. The visualizations are exploratory. They are not veterinary advice or validated recommendations for a horse's training intensity.

## Develop and test

```bash
python -m pip install pytest
python -m pip check
python -m pytest
```

The tests use synthetic CSV data and Dash's HTTP test client. GitHub Actions runs the same suite on Python 3.12. To verify the UI manually, upload the fixture, set the reference to 140 bpm, and check that the first stride observation changes from No Zone to Zone 3. Drop a CSV with missing headers and check that the error replaces the session view. Select the fixture again, try sorting and filtering the stride grid, and resize the browser to a narrow viewport.

`app.py` composes the application. Python callers can preload a session with `create_app(csv_path=..., zone_reference_bpm=...)`. The `bonfire/` package separates CSV validation, analysis, figures, layout and callbacks. The analysis layer is independent of Dash.

See the [project status](docs/PROJECT_STATUS.md), [development plan](docs/DEVELOPMENT_PLAN.md), and [changelog](CHANGELOG.md) for limitations and priorities.

Bonfire is an independent, unofficial project. It is not affiliated with, endorsed by, or sponsored by Garmin Ltd. Garmin and Blaze are referenced to identify the compatible data source.
