# Testing and Coverage Assessment

- **Project:** Shore IT Onboarding
- **Assessment date:** December 21, 2026
- **Development branch:** `feature/production-readiness`
- **Coverage checkpoint:** `a26d660d7c4feced1ac3c9ae72e77603529f9860`
- **Assessment status:** Local regression validation complete; cross-platform CI validation pending.

## Purpose and scope

This document records the testing milestone completed during production readiness.
It describes the measured coverage, the scope of the regression suite, the remaining
defensive branch paths, and how to reproduce and retain the results.

The initial baseline was collected on December 18, 2026, after the obsolete tracked
console module was removed. Both the original baseline and final measurement cover
the same 24 Python source files, including the empty package initializer, and the
same 2,494 executable statements and 764 branch opportunities.

## Measured results

| Metric | Original baseline | Final checkpoint |
| --- | ---: | ---: |
| Tests passed | 697 | 893 |
| Tests skipped | 2 | 2 |
| Subtests passed (reported separately) | Not reported | 225 |
| Test failures | 0 | 0 |
| Source files measured | 24 | 24 |
| Executable statements | 2,494 | 2,494 |
| Statements covered | 2,047 | 2,494 |
| Statements missed | 447 | 0 |
| Statement coverage | 82.08% | 100.00% |
| Branch opportunities | 764 | 764 |
| Branch opportunities covered | 615 | 760 |
| Branch opportunities missed | 149 | 4 |
| Branch coverage | 80.50% | 99.48% |
| Combined statement and branch coverage | 81.71% | 99.88% |

Combined coverage increased by 18.17 percentage points. The regression suite
gained 196 passing test cases (net of replacing an existing placeholder test).
Subtests are reported separately: they are not added to or counted as additional
collected test cases in the table.

The final full suite completed locally in 6.84 seconds. Execution time will vary
by machine and runner. Dependency consistency and Ruff lint validation both
passed, and pytest was executed with warnings treated as errors.

### Environment

The final measurement was reported by pytest on Windows with:

- Python 3.13.15
- pytest 9.2.0
- pytest-cov 7.1.0
- coverage 7.18.0, configured for statement and branch measurement
- The project's pinned development and runtime requirements

The repository's existing CI matrix uses Windows and Ubuntu and Python 3.12
and 3.13. The new testing milestone must still pass that matrix. The results in
this document do not represent fresh cross-platform CI executions.

## Per-module combined coverage

| Source file | Statements missed | Branches missed | Coverage |
| --- | ---: | ---: | ---: |
| `src/__init__.py` | 0 | 0 | 100.00% |
| `src/audit.py` | 0 | 0 | 100.00% |
| `src/audit_export.py` | 0 | 0 | 100.00% |
| `src/audit_filters.py` | 0 | 0 | 100.00% |
| `src/audit_summary.py` | 0 | 0 | 100.00% |
| `src/checklist.py` | 0 | 0 | 100.00% |
| `src/config.py` | 0 | 0 | 100.00% |
| `src/console.py` | 0 | 0 | 100.00% |
| `src/console_reporting_dashboard.py` | 0 | 0 | 100.00% |
| `src/employee.py` | 0 | 0 | 100.00% |
| `src/google_workspace.py` | 0 | 0 | 100.00% |
| `src/group_approval.py` | 0 | 2 | 99.50% |
| `src/group_approval_reporting.py` | 0 | 0 | 100.00% |
| `src/group_catalog.py` | 0 | 0 | 100.00% |
| `src/group_recommendations.py` | 0 | 1 | 99.43% |
| `src/history.py` | 0 | 0 | 100.00% |
| `src/main.py` | 0 | 0 | 100.00% |
| `src/onboarding.py` | 0 | 0 | 100.00% |
| `src/overdue_alerts.py` | 0 | 0 | 100.00% |
| `src/progress_dashboard.py` | 0 | 0 | 100.00% |
| `src/report_inventory.py` | 0 | 0 | 100.00% |
| `src/reporting_dashboard.py` | 0 | 0 | 100.00% |
| `src/task_progress.py` | 0 | 1 | 98.84% |
| `src/username.py` | 0 | 0 | 100.00% |
| **Total** | **0** | **4** | **99.88%** |

The empty initializer has no executable statements or branches and is reported
as 100% by the coverage tool.

## Remaining branch paths

The four missing branch paths are included in the measured result. No coverage
exclusion pragmas were added to remove them from the denominator. Their line
numbers refer to the recorded checkpoint and may change as the application
evolves.

| Source and arc | Rationale |
| --- | --- |
| `group_approval.py:351->364` | The decision replay helper is invoked by the public restore workflow only for the recorded and changed decision event types. The alternative fall-through requires a different type to be supplied directly to that private helper. |
| `group_approval.py:549->532` | Restoration filters event types, requires exactly one creation event at the start, and handles decisions, completion, and reopening. The remaining fall-through would require an unhandled event type after that validation. |
| `group_recommendations.py:80->exit` | The current recommendation rules use distinct group identifiers; program names are normalized and deduplicated before rule evaluation. The internal duplicate guard remains useful if future rules produce overlapping recommendations. |
| `task_progress.py:53->55` | If temporary-file creation fails before assigning the temporary path, the cleanup condition is false and the original exception propagates. Execution does not reach the normal return. Tests exercise both creation failure and replacement failure and verify preservation of existing data. |

These paths appear unreachable under the current implementation's ordinary
validated call sequences. This assessment is based on source review and the
recorded tests, not a formal proof for every possible runtime state. Reassess
these paths if the relevant workflows or rule mappings change.

## Regression scope

The testing improvements cover:

- Application startup and logging, and all primary and reporting console routes.
- Employee input, identity normalization, username collision resolution, and
  read-only Google Workspace directory integration.
- Checklist output, task progress persistence, atomic-write failure handling,
  stable onboarding identity, history migration, and status updates.
- Audit recording, filtering, summaries, exports, and malformed data handling.
- Conservative group recommendations, group policy classification and
  inheritance, approval decisions and lifecycle replay, and approval reporting.
- Onboarding progress, overdue alert classification, report inventory safety,
  date filters, and reporting dashboard error recovery.

New tests use fictional data, temporary storage, or mocked external operations.
The Google Workspace integration tests do not require a live administrator
credential file or perform directory changes. Coverage of code paths is not
equivalent to a guarantee of security, correctness, or successful live
integration under every condition.

### Platform-specific skips

The final Windows run reported:

| Test location | Reported skip reason |
| --- | --- |
| `tests/test_report_inventory.py:141` | Symbolic links unavailable on this system. |
| `tests/test_report_inventory.py:160` | Directory symbolic links unavailable. |

These existing skips are environmental, not test failures. They remain visible
in the summary and must not be removed merely to make local results appear
complete. Confirm that the corresponding checks execute in a CI environment
that supports symbolic links.

## Reproducing the assessment

Run from the repository root with the project's virtual environment active.
Install development requirements if needed, then validate the environment and
run the full suite:

```powershell
python -m pip install -r requirements-dev.txt
python -m pip check
python -m ruff check .
python -m coverage erase
python -m pytest -q -ra -W error --cov=src --cov-branch --cov-report=term-missing --cov-report=html --cov-report=xml:output/coverage.xml --cov-report=json:output/coverage.json
```

The command generates or refreshes:

- `.coverage` — active coverage data
- `htmlcov/index.html` — interactive coverage report
- `output/coverage.xml` — machine-readable coverage report
- `output/coverage.json` — detailed machine-readable coverage report

### Preserve the checkpoint

Retain the original December 18 baseline in
`output/coverage-baseline/`. Preserve the final JSON and XML in
`output/coverage-final-a26d660/`, using a separate directory so later test runs
cannot change the milestone evidence.

Each directory should contain `coverage.json` and `coverage.xml`. Compare
the final copies against their source files using SHA-256 at the time of copying.
These generated reports and the working coverage files are intentionally excluded
from Git. This document is the tracked summary of the checkpoint; do not add
generated coverage reports, local employee data, or credentials to the repository.

## Coverage enforcement and follow-up

The production-readiness CI workflow sets a **99.00% minimum combined coverage
threshold** in each Windows and Ubuntu job for Python 3.12 and 3.13. The pytest
command includes branch coverage, treats warnings as errors, and reports skipped
tests. Dependency consistency and Ruff checks must also pass.

The workflow retains JSON and XML coverage reports as uniquely named matrix-job
artifacts for 14 days, including reports from failed test or coverage runs when
available. It does not upload employee records, credentials, or generated
onboarding reports.

Cross-platform execution of this new gate is pending. Confirm the full CI matrix
before merging.

A separate security-hardening phase remains necessary. Source review during the
testing work identified issues to investigate, including consistent normalized
name validation, email syntax validation in the history lookup, and rejection
of orphaned decision or completion events in approval reporting. Other planned
hardening and deployment-readiness checks remain outside the scope of this
coverage assessment.

Update this document and preserve a new checkpoint after substantive production
code changes. Do not treat the coverage threshold as a substitute for reviewing
authorization, data integrity, error handling, deployment configuration, and
operational recovery.
