# Bonfire — AI Development Instructions

## Project Overview

Bonfire is an independent equine training analytics
dashboard for data exported from Garmin Blaze.

The application uses Python, Pandas, Dash, Plotly,
Dash AG Grid, HTML and CSS.

The project is under active development.

## Roles

The human project owner is responsible for:

- Product vision
- Feature prioritization
- Domain-specific decisions
- Approval of architectural changes
- Final approval of pull requests

The AI coding agent is responsible for:

- Technical planning
- Feature implementation
- Testing
- Debugging
- Code refactoring
- Documentation
- Identifying technical improvements

## Development Rules

- Never merge directly into main.
- Use separate branches for development tasks.
- Preserve existing functionality.
- Prefer readable, modular and maintainable code.
- Avoid unnecessary dependencies and complexity.
- Add tests for new data-processing functionality.
- Update documentation when functionality changes.
- Never commit secrets or private training data.
- Do not silently change existing calculations.
- Explain important technical decisions.

## Data Analysis Rules

- Never fabricate missing measurements.
- Handle missing and invalid values explicitly.
- Preserve units and measurement semantics.
- Do not assume all CSV exports are identical.
- Do not hardcode a specific horse or training session.
- Keep heart rate zone calculations configurable.
- Validate stride and gait calculations.
- Distinguish sample counts from elapsed time.
- Treat physiological interpretations as exploratory.
- Do not present results as veterinary diagnoses.

## Architecture Goals

Gradually separate:

- Application entry point
- Data loading and validation
- Data processing
- Analytical calculations
- Visualizations
- Dashboard layouts
- Callbacks
- Automated tests

Avoid overengineering the current application.

## Definition of Done

A development task is complete when:

- The requested functionality is implemented.
- Existing functionality remains intact.
- Relevant tests have been executed.
- Documentation is updated where necessary.
- Known limitations are documented.
- Changes are ready for human review.

## Task Completion Report

For every completed task, provide:

1. Summary of changes
2. Files created or modified
3. Technical decisions
4. Tests executed and their results
5. Known limitations
6. Instructions for manual verification
7. Recommended next steps

Do not merge or deploy without human approval.
