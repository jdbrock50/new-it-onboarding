# Testing and Coverage Assessment

- **Project:** Shore IT Onboarding
- **Assessment date:** December 21, 2026
- **Original assessment branch:** `feature/production-readiness` (merged)
- **Coverage checkpoint:** `a26d660d7c4feced1ac3c9ae72e77603529f9860`
- **CI coverage enforcement:** `260b87e`
- **Validated pull request head:** `e658ad4`
- **Merged main checkpoint:** `a2f5615`
- **Assessment status:** Local regression, four CI matrix jobs, and local post-merge validation passed.

## Purpose and scope

This document records the testing milestone completed during production readiness.
It describes the measured coverage, the scope of the regression suite, the remaining
defensive branch paths, and how to reproduce and retain the results. It also
records the initial Windows CI failure, the successful correction, and the
post-merge verification. These are historical checkpoints, not a continuously
updated statement about the current repository or deployment.

The initial baseline was collected on December 18, 2026, after the obsolete tracked
console module was removed. Both the original baseline and final measurement cover
the same 24 Python source files, including the empty package initializer, and the
same 2,494 executable statements and 764 branch opportunities.

## Measured results

| Metric | December 18 baseline | December 21 coverage checkpoint |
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

The final coverage-checkpoint suite completed locally in 6.84 seconds.
Dependency consistency and Ruff lint validation both passed. The subsequent
enforced local run used warnings as errors and passed the 99% combined
coverage gate.

The local post-merge run on `main` at `a2f5615` independently reproduced
the same test counts and coverage totals: 893 passed, two skipped, 225 passing
subtests, zero missed statements, four missed branch opportunities, and 99.88%
combined coverage. That run completed in 7.27 seconds and passed the 99% gate.
A statement-to-branch coverage comparison is meaningful here because the
same source set and coverage denominator were measured. Execution time
will vary by machine and runner.

### Environment

The final measurement was reported by pytest on Windows with:

- Python 3.13.15
- pytest 9.2.0
- pytest-cov 7.1.0
- coverage 7.18.0, configured for statement and branch measurement
- The project's pinned development and runtime requirements

The local measurements in the table are distinct from CI matrix results.
The successful cross-platform validation is documented in the following
section. Exact per-job test counts, coverage percentages, and execution times
are not reproduced here because the corresponding job logs are not included
in this tracked assessment.

## Cross-platform CI and merge validation

[Pull request #21](https://github.com/jdbrock50/new-it-onboarding/pull/21)
merged the production-readiness changes into `main` on December 21, 2026.

| CI matrix combination | Result at corrected pull request head |
| --- | --- |
| Ubuntu / Python 3.12 | Passed |
| Ubuntu / Python 3.13 | Passed |
| Windows / Python 3.12 | Passed |
| Windows / Python 3.13 | Passed |

All four jobs passed the dependency, lint, test, and minimum combined
coverage checks after the Windows correction. Artifact availability was
confirmed during the pull request review. The successful
[CI workflow run](https://github.com/jdbrock50/new-it-onboarding/actions/runs/50832860024)
is the historical record associated with that review. Coverage artifacts have
limited retention, so they may no longer be downloadable when this document
is read.

### Windows CI compatibility correction

The initial pull request run exposed an environment-dependent assertion in
`tests/test_main.py`: Windows temporary paths representing the same log file
could use different short and expanded directory names. String or lexical path
comparison therefore rejected equivalent file identities. The failure was in
the test assertion, not the application's logging functionality or its
coverage threshold.

Commit `e658ad4` changed the relevant tests to compare the identity of the
existing log file using `Path.samefile()`. The ten targeted entry-point tests
passed with 100% statement and branch coverage of `src/main.py`. The full
local suite then passed with 99.88% combined coverage before the correction was
pushed. All four CI matrix jobs subsequently passed. The correction changed
only `tests/test_main.py`; it did not alter production logging code or lower
the coverage requirement.

### Checkpoint history

| Checkpoint | Evidence |
| --- | --- |
| December 18 baseline | 697 passing tests and 81.71% combined coverage |
| `a26d660` | 100% statement coverage and 99.88% combined coverage; checkpoint reports preserved |
| `90d886b` | Initial tracked coverage assessment |
| `260b87e` | CI gate set to 99% combined coverage; XML and JSON artifacts configured |
| `e658ad4` | Windows test compatibility fix; successful four-job CI review |
| `a2f5615` | PR #21 merged; local post-merge regression and coverage gate passed |

The local `main` branch was synchronized to `origin/main` after merging,
and the fully merged feature branch was removed. The assessment is complete
for this tested revision; the same checks must be repeated for future
production code or dependency changes.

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
complete. On systems where symbolic links are available, the corresponding
tests should execute. Check the relevant CI job summaries to determine which
tests were skipped or executed; the successful CI status alone does not establish
that every environment-specific test ran.

## Reproducing the assessment

Run from the repository root with the project's virtual environment active.
Install development requirements if needed, then validate the environment and
run the full suite:

```powershell
python -m pip install -r requirements-dev.txt
python -m pip check
python -m ruff check .
python -c "from pathlib import Path; Path('output').mkdir(exist_ok=True)"
python -m coverage erase
python -m pytest -q -ra -W error --cov=src --cov-branch --cov-fail-under=99 --cov-report=term-missing --cov-report=html --cov-report=xml:output/coverage.xml --cov-report=json:output/coverage.json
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
from Git. Both historical checkpoints were preserved and their copied reports
were verified when the checkpoints were created. They are local evidence, not
files distributed by cloning this repository. Preserve any future checkpoint
in a separately named directory; never replace the historical files with a
new test run.

This document is the tracked summary of the checkpoint; do not add generated
coverage reports, local employee data, or credentials to the repository.

## Coverage enforcement and follow-up

The [CI workflow](../.github/workflows/ci.yml) enforces a **99.00% minimum
combined coverage threshold** in each Windows and Ubuntu job for Python 3.12
and 3.13. The pytest command includes branch coverage, treats warnings as
errors, and reports skipped tests. Dependency consistency and Ruff checks
must also pass. The workflow runs on pull requests targeting `main`, pushes
to `main`, and manual dispatch.

The threshold measures covered executable statements and branch opportunities
together across the configured source set. It is not a separate 99% threshold
for each metric, and it is not a minimum for each module. A passing aggregate
score may still conceal untested behavior in individual modules. Review
missing lines, missing branch arcs, test assertions, and regression risk in
addition to the aggregate score.

The workflow retains JSON and XML coverage reports as uniquely named matrix-job
artifacts for 14 days, including reports from failed test or coverage runs when
available. It does not upload employee records, credentials, or generated
onboarding reports.

The gate passed in all four CI jobs before PR #21 was merged, and in the local
post-merge validation. Review all matrix jobs for future pull requests, not
only the aggregate workflow result or an individual runner. Keep the gate
enabled; investigate failures rather than reducing the threshold or omitting
relevant source files.

The production-readiness assessment identified security-hardening issues for
subsequent work, including normalized name validation, email syntax validation
and rejection of orphaned approval events. The later implementation checkpoint
is recorded below and in the [Security Hardening Assessment](security-assessment.md);
remaining operational approval and risk-review requirements are not resolved
merely because the coverage gate passes.

Update this document and preserve a new checkpoint after substantive production
code changes. Do not treat the coverage threshold as a substitute for reviewing
authorization, data integrity, error handling, deployment configuration, and
operational recovery.

## Security hardening checkpoint — December 23, 2026

The implementation checkpoint `0693a71f2a6ba6481d8f9fcd4d97f59b8fc8c3b3`
on `feature/security-hardening` was locally validated with the same 99%
combined coverage gate and warnings-as-errors policy. Historical measurements
above remain unchanged.

| Metric | December 21 production readiness | Security hardening checkpoint |
| --- | ---: | ---: |
| Passing tests | 893 | 1,040 |
| Skipped tests (local) | 2 | 9 |
| Passing subtests (reported separately) | 225 | 540 |
| Source files measured | 24 | 27 |
| Executable statements | 2,494 | 3,119 |
| Missed statements | 0 | 0 |
| Statement coverage | 100.00% | 100.00% |
| Branch opportunities | 764 | 916 |
| Missed branches | 4 | 1 |
| Branch coverage | 99.48% | 99.89% |
| Combined coverage | 99.88% | 99.98% |

The source set and denominator grew across the milestones; the figures are
separate checkpoint measurements, not a same-denominator experiment. Local
dependency and Ruff checks passed, and the final comprehensive regression
finished in 11.18 seconds on Windows with Python 3.13.15.

The hardening work introduced dedicated input validation, shared local
storage safeguards and backup/recovery modules and strengthened the employee,
console, history, audit, checklist, Google Workspace and approval workflows.
The group approval and task progress modules no longer report uncovered
branches. The sole surviving uncovered opportunity is the duplicate
recommendation guard in `src/group_recommendations.py:80->exit` discussed
above. Preserve the defensive guard and reassess it when rule mappings change.

The nine local skips cover file/directory symbolic-link scenarios in the
backup/recovery, checklist, local persistence, report inventory and Workspace
credential test suites. These skips remain visible; do not treat local or
future CI success as proof that every platform-specific test ran.

After the regression, offline Workspace configuration validation and the
fictional recovery exercise were reported successful. The latter used CLI
creation, verification, isolated staging, byte-for-byte comparisons and an
intentional tamper rejection. Live directory authorization and production
recovery were not verified. See the [Security Hardening Assessment](security-assessment.md)
for the security and operational boundaries.

Preserve the checkpoint JSON and XML separately from the historical reports,
for example under `output/coverage-security-0693a71/`. Do not stage generated
coverage reports. The reports for `0693a71` were preserved in that directory,
verified against the source files using SHA-256, and confirmed excluded from
Git. Both prior historical checkpoints remained present.

[PR #23](https://github.com/jdbrock50/new-it-onboarding/pull/23) passed
all four matrix jobs at head `2a10870`, and the
[PR checks view](https://github.com/jdbrock50/new-it-onboarding/pull/23/checks)
reported four available coverage artifacts. Individual artifact contents and
per-job skip counts were not independently inspected. The PR merged on
December 23, 2026 into `main` at `3343859278ab2c6e31c33ae82e5793f5a6ceca14`.

The post-merge local regression independently reproduced 1,040 passing
tests, 9 symbolic-link-related skips, 540 passing subtests, no missing
statements, one missing branch, and 99.98% combined coverage, in 12.95
seconds. Dependency and Ruff checks also passed. The branch was synchronized
and its merged feature references removed. These recorded results close the
security hardening development milestone, not a production security audit
or deployment authorization.

## Related documentation

- [Installation Guide](installation.md)
- [Configuration Guide](configuration.md)
- [Security and Privacy Guide](security.md)
- [Security Hardening Assessment](security-assessment.md)
- [Application Architecture](architecture.md)
- [Troubleshooting Guide](troubleshooting.md)

Successful automated testing establishes a regression and coverage checkpoint,
not authorization for deployment or proof of live Google Workspace integration,
security certification, or compliance.
