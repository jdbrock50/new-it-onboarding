# Installation Guide

This guide covers installing Shore IT Onboarding from its source repository, preparing an existing installation for updates, and verifying the application before entering real employee data.

For the application overview and supported features, see the [README](../README.md). The installation process does not create Google Workspace accounts or modify directory data.

## 1. System requirements

| Requirement | Recommendation |
| --- | --- |
| Operating system | Windows 11 for the primary operational environment; Ubuntu is also tested in CI. |
| Python | Python 3.12 or 3.13 recommended. The project declares Python 3.12 or later, and the automated CI matrix covers 3.12 and 3.13. |
| Shell | PowerShell on Windows; a standard shell on Ubuntu for development and automated testing. |
| Version control | Git with authorized access to the project repository. |
| Storage | A local, writable project directory with access restricted to authorized operators. |
| Network | Access to the source repository and Python package index for installation; authorized Google Workspace API access for live directory verification. |

Google Workspace credentials are not necessary to install the application, launch and exit the console, or run the standard automated test suite. They are required for verified live directory lookups.

At the December 21, 2026 testing baseline, the project metadata version is `0.1.0` and no release tag exists. These instructions use the source repository instead of a packaged or signed release installer.

## 2. Fresh installation on Windows

### 2.1 Verify Python and Git

Open PowerShell and run:

```powershell
python --version
git --version
```

Confirm that Python is an appropriate version. If multiple versions are installed, use the intended interpreter when creating the virtual environment. For example, if the Windows Python launcher is installed and Python 3.13 is available, `py -3.13 -m venv .venv` is an alternative to the virtual environment command below.

### 2.2 Obtain the source

Change to your chosen development directory. Clone the repository into a new folder:

```powershell
git clone https://github.com/jdbrock50/new-it-onboarding.git
Set-Location new-it-onboarding
git switch main
git status
```

Do not clone over an existing installation. If the repository is already present, use the update procedure in section 5.

### 2.3 Create a virtual environment

From the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1

python --version
python -c "import sys; print(sys.executable)"
```

The interpreter should be located inside the project's `.venv\Scripts` directory. Keep this environment separate from the system-wide Python installation.

If activation is unavailable due to the workstation's PowerShell policy, do not weaken that policy just to run the project. Use the environment's interpreter directly for subsequent commands:

```powershell
.\.venv\Scripts\python.exe --version
.\.venv\Scripts\python.exe -m pip --version
```

### 2.4 Install runtime dependencies

With the virtual environment activated:

```powershell
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip check
```

When running without activation, replace each `python` invocation with `.\.venv\Scripts\python.exe`.

The expected dependency consistency result is:

```text
No broken requirements found.
```

Runtime dependencies are defined in `requirements.txt`. Install them from the repository's dependency file rather than selecting newer package versions independently.

The usual installation uses the source tree directly; no separate `pip install .` or global command installation is required.

### 2.5 Install development dependencies when needed

Developers and maintainers who will run the test suite or coverage reports should install:

```powershell
python -m pip install -r requirements-dev.txt
python -m pip check
```

The development requirements include runtime dependencies, pytest, coverage tools, and Ruff. Routine application use does not require the development tools.

## 3. Verify a new installation

### 3.1 Test the application entry point

From the repository root with the intended virtual environment active:

```powershell
python -m src.main
```

The application should display its title and a numbered menu with 17 options. Enter `17` to exit.

For an automated startup and shutdown smoke test in PowerShell:

```powershell
"17" | python -m src.main
if ($LASTEXITCODE -ne 0) {
    throw "Application startup or shutdown failed."
}
```

The check does not create an onboarding or perform a live directory lookup. It may create or append to `logs/app.log`, which records application startup and shutdown.

Use `python -m src.main` from the repository root, not `python src\main.py`. The module form uses the intended package imports, and the current working directory determines where relative application data and logs are stored.

### 3.2 Run development validation (optional)

If the development dependencies are installed:

```powershell
python -m pip check
python -m ruff check .
python -m pytest -q -ra
```

To reproduce the combined coverage gate used in CI:

```powershell
python -m pytest -q -ra -W error --cov=src --cov-branch --cov-fail-under=99 --cov-report=term-missing
```

At the merged December 21, 2026 baseline (`a2f5615`), local validation reported 893 passing tests, 2 symbolic-link-related skips, 225 passing subtests, and 99.88% combined coverage. Exact counts and timings may differ for subsequent revisions and environments.

See the [Testing and Coverage Assessment](testing-coverage.md) for detailed historical measurements and coverage commands.

## 4. Configure authorized Google Workspace access

The application's Directory API integration is read-only. Arrange an authorized service account, domain-wide delegation for the required read-only user and group scopes, and an appropriately permitted delegated administrator account through your organization's Google Workspace administrator.

The current integration expects its credential file at:

```text
credentials/shore-service-account.json
```

Organization-specific settings reside in `src/config.py`, `src/google_workspace.py`, and the group policy modules. The delegated account must now be supplied explicitly in the process environment. There is no hardcoded administrator fallback. A `.env.example` template exists, but copying it to `.env` does not load the delegated account automatically.

After the authorized configuration is in place, enter the approved same-domain delegated mailbox, then validate the key and subject locally:

```powershell
$env:SHORE_GOOGLE_DELEGATED_ADMIN = Read-Host "Authorized Workspace delegated account"
python -m src.google_workspace --validate-config
```

Do not enter a password, private key or token. This local validation does not contact Google or establish live authorization. In the same session, only when the live read-only test is authorized, run:

```powershell
python -m src.google_workspace
```

Check for a successful directory connection and aggregate user, group, and combined reserved-address counts. Do not treat an unverified or partial lookup as proof of username availability.

Do not put service account JSON, employee records, or live report output into Git. Restrict access to local credentials, data, logs, and reports using the organization's approved storage and workstation procedures.

For the read-only scope list and current configuration modules, see the [README](../README.md#3-configure-the-application).

## 5. Update an existing installation

### 5.1 Prepare and back up local records

Before updating a live installation:

1. Exit the application and make sure no other operator is writing to its data files.
2. Identify and record the current Git revision and Python version.
3. Use the [Backup and Recovery Guide](backup-recovery.md) to snapshot and verify the three authoritative data files on approved encrypted storage outside the repository. Separately preserve checklists, reports and logs required for operational or audit retention through approved procedures.
4. Preserve authorized local configuration and credentials through the approved secrets and recovery process. Do not copy credentials into ordinary backups or share them with a development environment.
5. Verify the backup and review any release or migration instructions associated with the target revision.

Do not use Git as a backup for live onboarding records. Generated data is intentionally ignored by version control. The CSV history reader includes schema migration support; making a verified backup before an update protects historical records if recovery is needed.

### 5.2 Synchronize the source

For an installation intentionally tracking the repository's `main` branch:

```powershell
git status
git branch --show-current
git log -1 --oneline

if ((git branch --show-current) -ne "main") {
    throw "Review the active branch before updating."
}

if (git status --porcelain) {
    throw "Review local tracked or untracked changes before updating."
}

git pull --ff-only origin main
if ($LASTEXITCODE -ne 0) {
    throw "Source update failed; inspect Git output before proceeding."
}
```

Review the available changes before running the application on live data. Do not discard local configuration changes or force an update to resolve a divergence. If the installation intentionally tracks a validated revision or release rather than `main`, follow its approved update process instead.

### 5.3 Synchronize dependencies

Activate the existing virtual environment and install the runtime requirements from the updated revision:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip check
```

For development environments, install `requirements-dev.txt` instead of separately installing runtime requirements; that file includes the runtime dependency list.

If changing the Python interpreter or rebuilding the environment, close the application first. Preserve the old virtual environment until a replacement has been created, configured, and tested. A virtual environment can be rebuilt from the dependency files; the data and credentials cannot be reconstructed from those files.

### 5.4 Verify the update

- Run the application startup and shutdown check from section 3.
- Run the automated checks and coverage gate if the development dependencies are installed.
- Confirm that the authorized Google Workspace connection still works, when enabled.
- In a controlled operational review, confirm that prior records and task progress are present and that report discovery still works.
- Review the log and any errors before entering new employee data.

Do not attempt an automatic rollback of live data by checking out an older source revision. Code and data compatibility must be assessed separately. If recovery is necessary, use the verified pre-update backup and an approved revision and dependency set.

## 6. Ubuntu development and CI-compatible setup

The CI workflow runs on Ubuntu and Windows with Python 3.12 and 3.13. Ubuntu developers may prepare an isolated environment using a shell from the repository root:

```bash
python3 --version
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt
python -m pip check
python -m ruff check .
python -m pytest -q -ra -W error --cov=src --cov-branch --cov-fail-under=99 --cov-report=term-missing
```

The corresponding non-mutating console smoke test is:

```bash
printf '17\n' | python -m src.main
```

Cross-platform automated test success does not replace a live operational deployment assessment. The primary operational setup documented here is Windows.

## 7. Installation completion checklist

- [ ] Correct repository and intended revision are present locally.
- [ ] Python interpreter is appropriate and isolated in a virtual environment.
- [ ] Runtime dependencies are installed and `pip check` passes.
- [ ] Application launches from the repository root and exits normally.
- [ ] Development validation passes, when required.
- [ ] Local data and credential locations have approved access controls.
- [ ] Google Workspace verification succeeds with authorized configuration, when live directory access is required.
- [ ] A verified backup exists before using an updated installation with live employee records.

Once these checks are satisfied, proceed to application configuration and operational onboarding as documented in the [README](../README.md).
