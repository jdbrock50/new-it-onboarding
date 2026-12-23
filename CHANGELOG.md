# Changelog

All notable changes to Shore IT Onboarding are documented here. Entries describe
user-visible functionality, reliability improvements, maintenance work, and
documentation changes rather than reproducing every Git commit.

The project metadata currently specifies version `0.1.0`. No release tag had
been created when the December 21, 2026 documentation effort began. The entries
below therefore describe unreleased development work, not a published release.
Earlier functionality is summarized as a development baseline because its
individual introduction dates have not been reconstructed.

## [Unreleased]

### Added

- Added an offline, versioned backup and recovery utility for the three authoritative local data stores. It verifies exact inventory, sizes and SHA-256 digests, creates new destinations exclusively, and stages recovery without replacing live records. Credentials, derived artifacts and unrelated files are excluded; encryption and retention remain operational responsibilities.

- Comprehensive project documentation covering installation and upgrades,
  configuration, Google Workspace read-only authentication, console operation,
  security and privacy, application architecture, and troubleshooting.
- A tracked testing and coverage assessment with the original measurement,
  final per-module results, remaining branch paths, reproduction commands,
  and the cross-platform CI and merge validation record.
- Development dependencies for statement and branch coverage measurement:
  `pytest-cov` and `coverage`, with pinned versions in
  `requirements-dev.txt`.
- Automated regression tests for the application's entry point, employee
  input validation, history and status management, username resolution,
  Google Workspace integration, checklist generation, task progress,
  group policy and approval integrity, audit reporting, dashboard reliability,
  and all main menu navigation routes.
- A minimum 99% combined statement and branch coverage gate for each
  Windows and Ubuntu CI matrix job using Python 3.12 and 3.13.
- XML and JSON coverage report artifacts with a 14-day CI retention period.

### Changed

- Replaced the placeholder README with an application overview, setup and
  launch instructions, menu reference, operational boundaries, and development
  validation commands.
- Configured coverage measurement in `pyproject.toml` for the active
  `src` package, including branch coverage and relative source paths.
- Extended the existing CI test step to enforce combined coverage, treat
  warnings as errors, and report skips. Dependency consistency and Ruff linting
  remain part of the workflow.
- Replaced the application entry-point placeholder test with meaningful startup,
  logging, shutdown, and failure-path tests.
- Documented the distinction between local approval records and externally
  authorized provisioning actions, as well as the limitations of local storage
  and audit records.

### Fixed

- Removed the hardcoded delegated Workspace user. Live credential initialization now requires an explicitly supplied same-domain `SHORE_GOOGLE_DELEGATED_ADMIN` process setting; identity generation, directory lookup and group catalog share one domain constant.
- Added bounded, link-aware service-account JSON validation, duplicate-key rejection, approved token endpoint and universe checks, and allowlisted credential fields passed to Google Auth with unchanged read-only scopes. Added an offline configuration diagnostic and redacted expected credential, API, authentication and transport errors.
- Rejected malformed directory response structures and repeated pagination tokens so incomplete queries cannot be reported as successful verification.


- Added synchronized, link-aware atomic replacements for CSV history, task progress JSON and the logically append-only audit JSONL log. Creation publishes legacy schema preparation and the new row together; malformed snapshots and ambiguous existing IDs block creation.
- Added whole-snapshot task progress validation, duplicate-key JSON rejection, preservation of existing audit bytes, and correlated creation failure outcomes. Per-file replacement does not provide a multi-store transaction or concurrency control.
- Synchronized checklist temporary files before replacement and expanded failure-injection tests to verify original-file preservation and cleanup.


- Hardened local group approval creation and audit replay with validated mailbox identifiers, bounded single-line attribution and reasons, strict counts, creation-snapshot group metadata, and rejection of orphaned or unsupported lifecycle events.
- Required a current, previously audited review snapshot for decision, completion, and reopening writes. Reports now validate one audit snapshot; ambiguous onboarding IDs and missing restored employee identities block the console review workflow.

- Enforced the local onboarding lifecycle, including deliberate reopening and reactivation, and blocked completion until current required checklist tasks are saved complete. Status changes require operator-entered administrator attribution and a reason, a unique permanent onboarding ID and unchanged selection, and audit authorization before history replacement.
- Added correlated status and task change outcomes, explicit partial-success warnings, and guards against checklist writes on terminal or ambiguous records. Status history rewrites use a synchronized temporary CSV with replacement; the local data stores are still not a single transaction.

- Added pre-directory and new-history-write validation for employee input, including single-line text controls, bounded field lengths, conventional personal email syntax, exact start-date format, additional programs, and supported devices. Existing history rows are not retroactively rewritten.
- Fixed username generation for unusable name components and overlong candidates; preserved the base, middle-initial, and numeric collision ordering within the primary 64-character limit while skipping reserved Workspace usernames.

- Hardened checklist filenames using a SHA-256 digest of the permanent onboarding ID so distinct records, including repeat onboardings, receive separate files. Checklist regeneration reuses the selected record's path and preserves older name-based files.
- Added link-aware checks and temporary-file replacement to checklist writing, with regression tests for unsafe destinations, file preservation on failures, and identity continuity across creation and task updates.

- Corrected Windows CI logging tests to compare existing log files by file
  identity rather than lexical path equality. Short and expanded Windows path
  representations can refer to the same file. This was a test-only correction;
  production logging behavior was not changed.

### Removed

- Removed the obsolete `src/console_group_approval_reporting.py` module.
  The active group approval reporting workflows remain available through the
  current console and reporting modules.

### Development validation

The production-readiness milestone was merged through
[PR #21](https://github.com/jdbrock50/new-it-onboarding/pull/21) on December
21, 2026. It was validated locally and in all four CI matrix combinations.

| Metric | December 18 baseline | December 21 verified checkpoint |
| --- | ---: | ---: |
| Passing tests | 697 | 893 |
| Skipped tests (local) | 2 | 2 |
| Passing subtests (reported separately) | Not reported | 225 |
| Statement coverage | 82.08% | 100.00% |
| Branch coverage | 80.50% | 99.48% |
| Combined statement and branch coverage | 81.71% | 99.88% |

All 2,494 measured statements were covered. Four of the 764 branch
opportunities remained uncovered. The two local test skips were caused by
unavailable symbolic-link support. The corrected PR passed the four CI jobs,
and the local post-merge run reproduced the final coverage result with no
test failures.

- Final coverage checkpoint: `a26d660`.
- Coverage gate and artifact configuration: `260b87e`.
- Windows CI correction and validated PR head: `e658ad4`.
- Production-readiness merge on main: `a2f5615`.

See [Testing and Coverage Assessment](docs/testing-coverage.md) for the full
measurement, historical limitations, and reproduction procedure. These
numbers describe the recorded milestone and are not a live CI status.

The subsequent security-hardening implementation checkpoint `0693a71` was locally validated with 1,040 passing tests, 9 environment-dependent symbolic-link skips, 540 passing subtests, 100% statement coverage, and 99.98% combined coverage. Offline credential configuration and a fictional backup/recovery exercise also passed. [PR #23](https://github.com/jdbrock50/new-it-onboarding/pull/23) passed all four CI matrix jobs at `2a10870` and merged into `main` at `3343859` on December 23, 2026. The four coverage artifacts were available, and post-merge local verification independently reproduced the same test and coverage results. See the [Security Hardening Assessment](docs/security-assessment.md) for remaining risks and evidence boundaries.

### Established development functionality

The following capabilities were already present by the production-readiness
checkpoint. They are recorded here for a future initial release, not as claims
that all of them were introduced by PR #21.

- **Employee onboarding:** interactive employee intake, device selection,
  review and confirmation, local history, and onboarding lifecycle status
  management.
- **Identity:** proposed usernames using configured naming and collision rules,
  local username reservations, and read-only Google Workspace user and group
  address and alias checks.
- **Directory verification:** connection diagnostics, explicit handling of
  incomplete username verification, and recorded administrator overrides.
- **Checklists and tasks:** policy-driven device and general IT checklists,
  persistent task completion, onboarding progress summaries, and prioritized
  overdue alerts.
- **Group recommendations:** local policy catalog, program and role-based
  access recommendations, and manual review requirements.
- **Group approval reviews:** recorded approvals, rejections and deferrals,
  completion and reopening, and reconstruction of local review state from
  audit history.
- **Audit reporting:** structured audit events, filtering, summary statistics,
  and CSV exports of audit data and group approval reports.
- **Reporting dashboard:** discovery, filtering, categorization, and viewing
  of metadata for existing generated reports without changing those reports.
- **Local architecture:** CSV history, JSON task progress, JSON Lines audit
  records, text checklists, CSV reports, and application logging.

Google Workspace operations are read-only. The application does not create
accounts, assign group memberships, enroll devices, or grant permissions.
See the [User and Administrator Guide](docs/user-guide.md) for operator
workflows and [Security and Privacy Guide](docs/security.md) for safeguards
and limitations.

## Maintaining this changelog

- Add significant changes under `Unreleased` in the appropriate category:
  Added, Changed, Deprecated, Removed, Fixed, or Security.
- Separate completed improvements from proposed work. Mention migrations,
  compatibility changes, and known limitations when they affect upgrades
  or operation.
- Document security fixes without publishing secrets, live employee records,
  credentials, or unnecessary internal operational details.
- Before publishing a release, verify the version in `pyproject.toml`,
  record the tested revision, review the relevant CI results, and complete
  the applicable deployment and security acceptance checks.
- When an actual release is approved, move its entries into a dated
  version section, leave a new Unreleased section for later changes, and
  associate the section with the matching Git tag. Use a version and date
  that reflect the actual release.
- Preserve historical entries and their references after releasing new
  versions. Coverage and test results should be linked to the revision
  they describe.

This changelog does not create a Git tag, publish a release, or certify
deployment readiness. Remaining operational and security hardening work
is documented in the [Security and Privacy Guide](docs/security.md)
and [Application Architecture](docs/architecture.md).
