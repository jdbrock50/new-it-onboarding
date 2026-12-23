# Shore IT Onboarding

A Python command-line application for planning, tracking, and auditing employee IT onboarding at Shore Educational Collaborative. It brings username verification, task checklists, access recommendations, approval reviews, and operational reporting together in one workflow.

**Project version:** `0.1.0` (development version; no tagged release at the December 21, 2026 baseline).

**Important:** Google Workspace integration is read-only. The application prepares and tracks onboarding work; it does not create Google accounts, change group memberships, enroll devices, or grant access.

## What the application does

| Capability | Description |
| --- | --- |
| Employee onboarding | Collect employee, role, program, start-date, supervisor, and device requirements; review the proposed onboarding before creating local records. |
| Username verification | Generate usernames using the configured naming convention and check existing local reservations and Google Workspace user and group addresses, including aliases. |
| IT checklists | Generate device-specific and general onboarding tasks covering accounts, software, network, security, verification, and employee handoff. |
| Progress management | View pending and upcoming onboardings, maintain onboarding status, and persist checklist completion by onboarding ID. |
| Overdue alerts | Identify outstanding onboarding work relative to start dates and review prioritized alerts. |
| Access recommendations | Recommend Google Workspace groups using local policy and program rules; flag access decisions that require manual review. |
| Group approval workflow | Record approval, rejection, deferral, completion, and reopening of recommendation reviews; restore review state from audit events. |
| Audit and reporting | Record structured audit events, view and filter records, export CSV reports, and inspect existing report metadata through a read-only reporting dashboard. |

## Documentation

Start with this README for an overview and quick start. The following guides provide detailed procedures and technical reference material.

| Document | Use it to |
| --- | --- |
| [Installation Guide](docs/installation.md) | Install, upgrade, validate, and configure a local Python environment on Windows or Ubuntu. |
| [Configuration Guide](docs/configuration.md) | Review organization-specific settings and configure authorized, read-only Google Workspace directory access. |
| [User and Administrator Guide](docs/user-guide.md) | Follow the console workflows for creating onboardings, managing tasks, reviewing access recommendations, and exporting reports. |
| [Security and Privacy Guide](docs/security.md) | Understand security controls, credential and employee-data handling, operational limitations, and deployment acceptance checks. |
| [Application Architecture](docs/architecture.md) | Understand module responsibilities, data flows, persistence, workflow boundaries, and the architecture roadmap. |
| [Troubleshooting Guide](docs/troubleshooting.md) | Diagnose setup, directory, data integrity, reporting, Git, testing, and CI issues and follow safe recovery procedures. |
| [Backup and Recovery Guide](docs/backup-recovery.md) | Create and verify authoritative-record snapshots and stage isolated recovery. |
| [Security Hardening Assessment](docs/security-assessment.md) | Review implemented security controls, measured evidence, remaining risks, cross-platform CI and post-merge verification. |
| [Testing and Coverage Assessment](docs/testing-coverage.md) | Review the verified testing baseline, cross-platform CI results, remaining branch paths, and reproduction instructions. |
| [CHANGELOG](CHANGELOG.md) | Track notable development changes, validation checkpoints, and future versioned releases. |

## Requirements

- Python 3.12 or later; Python 3.12 and 3.13 are covered by the CI matrix.
- Windows 11 with PowerShell is the primary local development and operational environment. Ubuntu is also covered by automated tests.
- Git for obtaining the source and synchronizing updates.
- A writable, access-controlled local project directory for onboarding records, checklists, logs, and reports.
- For live directory verification, network access to Google Workspace and an authorized service account with delegated Directory API access.

## Quick start

### 1. Clone the repository

In PowerShell on Windows:

```powershell
git clone https://github.com/jdbrock50/new-it-onboarding.git
cd new-it-onboarding
```

If you already have a clone, use its existing project directory instead.

### 2. Create an isolated Python environment

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip check
```

If PowerShell activation is unavailable, use the virtual environment's interpreter directly, for example:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
```

### 3. Configure the application

Review the current organization-specific settings before using live employee records:

- `src/config.py` defines the domain and onboarding policy defaults, including device-management and standard task requirements.
- `src/google_workspace.py` uses the shared domain, requires an explicitly configured delegated account, and defines the fixed read-only scopes and credentials-file location.
- `src/group_catalog.py` and `src/group_recommendations.py` define the local group catalog, policies, and recommendation rules.

The current Directory API integration expects a service account credentials file at:

```text
credentials/shore-service-account.json
```

Obtain an authorized configuration from the organization's Google Workspace administrator. The application uses these read-only scopes:

```text
https://www.googleapis.com/auth/admin.directory.user.readonly
https://www.googleapis.com/auth/admin.directory.group.readonly
```

The delegated account must be authorized to read both directories. Do not add write scopes to this configuration. Never copy service account credentials from another environment without authorization.

For live directory verification, set the approved delegated account in the current PowerShell session. There is no hardcoded administrator fallback:

```powershell
$env:SHORE_GOOGLE_DELEGATED_ADMIN = Read-Host "Authorized Workspace delegated account"
```

This setting is a mailbox identity, not a password or key. Do not enter credential JSON or private key material. A `.env.example` template is retained in the repository, but it is not loaded automatically by the directory integration. The domain and credential path remain fixed in the source configuration.

The key must be an ordinary, unlinked UTF-8 service-account JSON file, no larger than 64 KiB, using Google's approved OAuth token endpoint and default API universe. The application validates a bounded snapshot and passes selected fields to Google Auth rather than letting the SDK reread an unvalidated file.

### 4. Verify directory access

After authorized credentials and configuration are in place, first validate the local key and subject without a live API request:

```powershell
python -m src.google_workspace --validate-config
```

This does not verify domain-wide delegation, account permissions or key revocation. If that check passes and a live read-only verification is authorized, run:

```powershell
python -m src.google_workspace
```

The diagnostic tests user and group directory access and reports aggregate reserved-address counts rather than individual email addresses. It returns a nonzero exit status when a handled credential, configuration, authentication, transport or API error prevents successful verification. The diagnostic does not print the delegated mailbox, service-account identity, raw credential details or API error bodies.

If access fails, resolve the credential or permission problem before using the application for live employee onboarding.

### 5. Launch the application

Run from the repository root with the virtual environment active:

```powershell
python -m src.main
```

Or use the virtual environment's interpreter without activating it:

```powershell
.\.venv\Scripts\python.exe -m src.main
```

Running from the repository root keeps relative data, logs, and report paths in the intended location. The console is interactive; choose option 17 to exit.

## Using the console

| Option | Action |
| ---: | --- |
| 1 | Create New Onboarding |
| 2 | View Pending Onboardings |
| 3 | View Upcoming Hires |
| 4 | View Onboarding History |
| 5 | Update Onboarding Status |
| 6 | View Audit Log |
| 7 | View Audit Summary |
| 8 | Export Audit Events to CSV |
| 9 | Export Audit Summary to CSV |
| 10 | Manage Onboarding Checklist |
| 11 | View Onboarding Progress Dashboard |
| 12 | View Overdue Onboarding Alerts |
| 13 | Review Google Workspace Group Recommendations |
| 14 | View Group Approval Reporting Dashboard |
| 15 | Export Group Approval Report to CSV |
| 16 | Reporting Dashboard |
| 17 | Exit |

### Typical onboarding workflow

1. Select **Create New Onboarding** and enter employee information and device requirements.
2. Review the proposed username and directory verification result. The naming convention tries the first initial plus last name, then adds the middle initial when available, then tries a numeric suffix.
3. Review the proposed Google Workspace groups and manual-review notes. Recommendations are advisory and are based on the local group catalog, not live assignment of memberships.
4. Confirm the onboarding or cancel it. The application creates a local checklist and history record after confirmation and required audit checkpoints.
5. Complete the actual provisioning work using the appropriate authorized administrative tools outside this application.
6. Use **Manage Onboarding Checklist** to record task progress and **Update Onboarding Status** to maintain the audited lifecycle. Move Pending to In Progress, finish the required tasks before Completed, or cancel active work. Reopening or reactivating requires an explicit status change with the administrator name and reason.
7. Use the progress and overdue dashboards to identify remaining work. Review and document group-access decisions separately before assigning access.
8. Export or review reports as needed for operational follow-up.

When a directory lookup fails, the proposed username is not fully verified. The console warns the operator and requires an explicit override with the approving administrator's name and reason before proceeding. Prefer cancelling and resolving the lookup problem rather than accepting a potential duplicate. An override is not proof of availability, and even a successful lookup represents availability only at the time of the check.

## Local records and generated files

| Path | Contents |
| --- | --- |
| `data/onboarding_history.csv` | Employee onboarding history, identity fields, unique onboarding IDs, status, and timestamps. |
| `data/onboarding_audit.jsonl` | Structured audit events, added by byte-preserving atomic snapshot replacement, including verification, onboarding, status and task change authorization/outcomes, and review decisions. |
| `data/task_progress.json` | Persisted task completion state keyed by onboarding ID and task ID. |
| `output/` | Generated text checklists and locally generated coverage artifacts. |
| `reports/` | Exported audit-event, audit-summary, and group-approval CSV reports. |
| `logs/app.log` | Application logging. |
| `credentials/` | Locally managed authentication material; exclude this directory from version control. |

These files are not sample data. When live records are used, they can contain personally identifiable and organization-sensitive information. Keep them locally protected and back them up according to the organization's approved retention and recovery practices.

The offline backup utility creates hash-verified, bounded snapshots of the three authoritative data files and stages recovery into a new directory without replacing live records. It does not encrypt backups or include credentials, generated reports, checklists, or logs; use approved storage and separate retention procedures. See the [Backup and Recovery Guide](docs/backup-recovery.md).

The reporting dashboard discovers existing supported CSV report files and displays metadata such as category, generated date, and file size. It does not regenerate, edit, or delete existing reports.

## Security and operating boundaries

- **Read-only Google Workspace integration:** the application reads user and group directory addresses and aliases; it never provisions accounts, changes memberships, or grants permissions.
- **Human authorization:** group recommendations and recorded approvals are advisory. An authorized administrator must still verify and perform access changes through separate tools.
- **Audit controls:** checkpoints are required in selected workflows. If audit logging fails after a checklist or history file has been written, review the local state manually; local file operations are not a single database transaction.
- **Local data protection:** restrict workstation and file access, protect credentials and employee data, avoid distributing raw reports publicly, and never commit secrets, live records, or generated reports.
- **Scope:** this is a local, file-based console application, not a centralized identity-governance service or a multi-user database. Use one operator at a time unless concurrency controls have been assessed and implemented.
- **Verification:** automated coverage establishes execution of measured code paths, not a guarantee of correctness, security, or compliance. Validate live configuration and policies before deploying.

This project is tailored to an organizational workflow. A different organization would need to review and adapt its domain settings, provisioning policies, group catalog, and recommendation rules rather than simply supplying a new credential.

## Development and automated testing

Install the development dependencies in the active virtual environment:

```powershell
python -m pip install -r requirements-dev.txt
python -m pip check
python -m ruff check .
python -m pytest -q -ra
```

The automated tests cover representative normal and failure paths with isolated test data and mocked directory calls; the standard suite does not require live Google Workspace credentials.

Run the same combined statement and branch coverage threshold used by CI:

```powershell
python -m pytest -q -ra -W error --cov=src --cov-branch --cov-fail-under=99 --cov-report=term-missing
```

For local HTML coverage output:

```powershell
python -m pytest -q --cov=src --cov-branch --cov-report=term-missing --cov-report=html
```

Open `htmlcov/index.html` to inspect source coverage.

### Verified testing checkpoints

The security hardening implementation was validated locally at commit `0693a71`. After [PR #23](https://github.com/jdbrock50/new-it-onboarding/pull/23) was merged on December 23, 2026, the same results were reproduced on `main` at commit `3343859`:

| Metric | Result |
| --- | ---: |
| Passing tests | 1,040 |
| Failed tests | 0 |
| Skipped tests | 9 |
| Passing subtests (reported separately) | 540 |
| Statement coverage | 100.00% |
| Branch coverage | 99.89% |
| Combined statement and branch coverage | 99.98% |
| CI minimum combined coverage | 99.00% |

All 3,119 measured statements and 915 of 916 branch opportunities were covered. The nine local skips involve symbolic links unavailable in the workstation environment. Offline credential configuration and a fictional backup/recovery CLI exercise also passed. These are local development results, not a production deployment approval.

The earlier production-readiness merge (PR #21, `a2f5615`) passed the four required GitHub Actions jobs (Ubuntu and Windows with Python 3.12 and 3.13), with 893 locally passing tests and 99.88% combined coverage. The security-hardening PR #23 also passed all four matrix jobs at head `2a10870`, and all four coverage artifacts were available. CI retains the 99% combined coverage gate and publishes XML and JSON coverage artifacts.

See [Testing and Coverage Assessment](docs/testing-coverage.md) for the historical baseline and reproduction instructions and the [Security Hardening Assessment](docs/security-assessment.md) for controls and remaining limitations.

## Project structure

```text
new-it-onboarding/
  .github/workflows/    Continuous integration configuration
  src/                  Application source modules
  tests/                Automated tests
  docs/                 Project documentation
  credentials/           Local credentials (not committed)
  data/                 Local onboarding and audit data (not committed)
  output/               Generated checklists and coverage files
  reports/              Generated CSV reports
  logs/                 Application logs
  pyproject.toml         Project metadata and tool configuration
  requirements.txt       Runtime dependencies
  requirements-dev.txt   Development and testing dependencies
  README.md              Project overview
  CHANGELOG.md           Notable changes and release history
```

### Application components

| Component | Source |
| --- | --- |
| Entry point and main console | `src/main.py`, `src/console.py` |
| Employee model, input validation, and naming | `src/employee.py`, `src/input_validation.py`, `src/username.py` |
| Directory access | `src/google_workspace.py` |
| Checklist generation and progress | `src/onboarding.py`, `src/checklist.py`, `src/task_progress.py` |
| History and operational dashboards | `src/history.py`, `src/progress_dashboard.py`, `src/overdue_alerts.py` |
| Group rules and approval workflow | `src/group_catalog.py`, `src/group_recommendations.py`, `src/group_approval.py` |
| Local persistence and backup/recovery | `src/local_storage.py`, `src/backup_recovery.py` |
| Audit and export | `src/audit.py`, `src/audit_filters.py`, `src/audit_summary.py`, `src/audit_export.py` |
| Reporting | `src/group_approval_reporting.py`, `src/report_inventory.py`, `src/reporting_dashboard.py`, `src/console_reporting_dashboard.py` |

## Contributing

Use a dedicated feature branch for development. Keep changes focused, run the regression suite and linting, and open a pull request against `main`. All required CI checks should pass before merging.

Use fictional employee records and mocked directory responses in tests. Do not include credentials, internal operational information, or live employee data in commits, issues, or pull requests.

## Author

Joseph Mercado
Technology Support
