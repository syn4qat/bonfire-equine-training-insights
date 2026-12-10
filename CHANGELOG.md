# Changelog

## v0.2 — Interactive training analytics

- Added local drag-and-drop CSV loading, file replacement, validation feedback and an initial dashboard without a preselected session.
- Added an editable maximum heart rate reference, displayed limits for all zones and retained the approved interval semantics. The recorded peak remains a separate metric.
- Fixed blank distance and invalid heart rate handling. Chart segments stop at missing readings. Gait distributions report valid observation counts and missing coverage without fabricated pie slices.
- Parse duration and order observations before calculating stride deltas. First snapshots, resets, incomplete comparisons and ties are labeled unknown. The largest unique positive delta still determines inferred gait.
- Refined the responsive layout, chart axes and hover information. Kept sortable and filterable stride observations and added table pagination.
- Expanded synthetic data, analytics and callback tests and added GitHub Actions verification.
