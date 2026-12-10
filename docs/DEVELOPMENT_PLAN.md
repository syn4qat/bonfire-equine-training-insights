# Bonfire development plan

Bonfire is a local, independent analytics dashboard for Garmin Blaze CSV exports. The product owner approves analytical semantics and architectural changes.

| Decision or milestone | Status |
| --- | --- |
| Keep the local Python, Pandas, Dash, Plotly and Dash AG Grid stack | Approved |
| Characterize existing behavior and extract the analysis pipeline | Complete on `feature/engineering-foundation` |
| Preserve the approved heart rate thresholds and the configurable 216 bpm default | Implemented |
| Add one-session CSV upload, reference controls and dashboard refinement | Implemented for v0.2 review |
| Correct missing-measurement, elapsed-time and stride-comparison defects | Implemented for v0.2 review |
| Confirm distance semantics and gait inference for mixed increases | Product-owner review and representative exports needed |
| Add multi-session analysis, linked zoom or GPS exploration | Proposals |

## Architecture

- `app.py` provides the local entry point and the optional CSV preload for Python callers.
- `bonfire/data.py` validates the export structure and session metadata, parses time fields, and sorts observations.
- `bonfire/analysis.py` computes KPIs, zones, inferred gait and coverage independently of Dash.
- `bonfire/figures.py` and `bonfire/layout.py` build views and accessible feedback from processed results.
- `bonfire/callbacks.py` coordinates a single browser's current upload and reference. The callback replaces the session view and clears it on a validation error. Uploaded data is processed in memory.
- `tests/` uses synthetic fixtures for validation, calculations, figures and dashboard callbacks. GitHub Actions runs the suite on Python 3.12.

## Review and next milestone

1. **Validate export variants.** Use anonymized sessions with irregular sampling, missing measurements, mixed gait counter changes and resets. Confirm cumulative distance semantics and whether the maximum can be labeled a session total. Decide what evidence should qualify a multi-counter interval for a gait label. Retain the current largest-unique-delta rule until a change is approved.
2. **Define temporal summaries before implementation.** Agree on how to attribute intervals across measurement gaps and zone transitions if elapsed-time distributions are requested. The current donuts are observation-based.
3. **Evaluate multi-session workflows.** Once single-session validation is stable, define comparable metrics and inputs. Linked zoom and GPS analysis remain optional. GPS evaluation requires representative coordinates.

Use synthetic regression fixtures and document any approved change to reported results. See [project status](PROJECT_STATUS.md) for the current limits.
