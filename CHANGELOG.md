# Changelog

## Unreleased — v0.4 training diary

- Added monthly heart-rate box plots by gait with high and low flags, session links and a review table.
- Added local Garmin ZIP import with duplicate and conflicting re-export detection, an import report and a persistent SQLite diary.
- Added per-horse heart-rate references, weekly zone and unknown time, recorded duration, distance coverage and drill-down into v0.3 Analysis.
- Added onset-aligned cadence and heart-rate charts for comparable gait bouts, with cadence versus median heart rate and P10–P90.
- Added final-stop recovery trends grouped by activity type, gait and stop-heart-rate band, with checkpoint eligibility counts.

## v0.3 — Interval analytics

- Added synchronized heart-rate and gait timelines, click-to-select bouts, elapsed-time zone estimates and time-weighted gait statistics.
- Combined gait, heart rate and interval stride frequency in one interactive chart. Split analysis, snapshot data and heart-rate settings into separate views.
- Mixed gait uses recorded time, then faster gait for a tie. Mixed snapshots without usable times are unknown.
- Added observed BPM changes after the final recorded stop and time-weighted P10–P90 alongside the measured heart-rate extremes.

## v0.2.0 — Interactive training analytics

- Added local drag-and-drop CSV loading, file replacement, validation feedback and an initial dashboard without a preselected session.
- Added an editable maximum heart rate reference, displayed limits for all zones and retained the approved interval semantics. The recorded peak remains a separate metric.
- Fixed blank distance and invalid heart rate handling. Chart segments stop at missing readings. Gait distributions report valid observation counts and missing coverage without fabricated pie slices.
- Parse duration and order observations before calculating stride deltas. First snapshots, resets, incomplete comparisons and ties are labeled unknown. The largest unique positive delta still determines inferred gait.
- Enlarged the heart rate and gait timelines for desktop exploration, with responsive sizing, zoom, pan and hover. Kept compact zone distributions and added pagination to the sortable, filterable stride table.
- Expanded synthetic data, analytics and callback tests and added GitHub Actions verification.
- Removed the legacy training export and screenshots from the release tree. Demonstrations and tests use synthetic data.
