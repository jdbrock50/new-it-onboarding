# Troubleshooting Guide

This guide helps authorized operators diagnose common installation, directory access, data persistence, reporting, Git, and automated testing problems in Shore IT Onboarding.

Start with the least invasive checks. Protect credentials and employee information, preserve existing local records, and stop when a state-changing operation may have partially succeeded. Do not bypass authorization, ignore failing tests, or delete operational files simply to clear an error.

See the [Installation Guide](installation.md), [Configuration Guide](configuration.md), [User and Administrator Guide](user-guide.md), and [Security and Privacy Guide](security.md) for background and operating boundaries.

## 1. Initial diagnostic checklist

Before troubleshooting:

1. Confirm which project copy and Python environment you are using.
2. Confirm the intended Git branch and revision; a feature branch may differ from the operational baseline.
3. Identify the failing option, approximate time, and exact error message. Keep employee identifiers and organization-sensitive information private.
4. Determine whether the action was read-only, generated a local artifact, or attempted a local write.
5. If the action might have changed records, preserve them and inspect its actual outcome before retrying.

From the intended repository root, these PowerShell commands gather basic environment information without opening operational data or credential contents:

```powershell
Get-Location
git status --short
git branch --show-current
git log -1 --oneline
python --version
python -c "import sys; print(sys.executable)"
python -m pip --version
python -m pip check
```

The working directory and interpreter path may include a personal or internal workstation name. Redact them before sharing diagnostic output outside an approved support channel.

## 2. Python and installation problems

| Symptom | Checks and resolution |
| --- | --- |
| Python command not found | Verify Python is installed and accessible. Python 3.12 and 3.13 are the tested versions. |
| Unexpected interpreter | Check `sys.executable`. Activate the intended virtual environment or invoke its Python directly. |
| PowerShell activation blocked | Use the virtual environment's interpreter directly rather than changing workplace security policy. |
| `ModuleNotFoundError: No module named 'src'` | Run `python -m src.main` from the repository root, not `python src\main.py`. |
| Google client module missing | Install the revision's runtime requirements into the intended environment. |
| pytest, Ruff, or coverage plugin missing | Install the revision's development requirements into the intended environment. |
| Dependency consistency errors | Review the installed environment and requirements files, synchronize the intended dependencies, and rerun `pip check`. Do not make unreviewed package substitutions. |

### Correct the environment

For a fresh environment from the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip check
```

If the environment already exists, do not recreate it automatically in response to an unrelated error. First verify the interpreter and synchronize its dependencies. For development validation, install `requirements-dev.txt`, which includes the runtime requirements.

If PowerShell activation is unavailable:

```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m src.main
```

Follow the [existing installation update procedure](installation.md#5-update-an-existing-installation) if a Python version change or environment rebuild is necessary.

### Verify startup without onboarding

With the intended environment active:

```powershell
"17" | python -m src.main
if ($LASTEXITCODE -ne 0) {
    throw "Console startup or shutdown failed."
}
```

The smoke test opens the menu and exits normally. It is not a directory connection test and may write startup or shutdown entries to the application log.

If logging initialization fails, verify that `logs/` is a writable directory and that `logs/app.log` can be opened by the authorized operator. Check whether an existing application process or file viewer is holding the file. Do not delete the operational log or grant broad permissions simply to make the program start.

## 3. Google Workspace directory verification

### 3.1 Check credentials and configuration

Do not display the JSON key contents in a terminal or send them to another person. Confirm only the expected file presence and ignore rule from the project root:

```powershell
Test-Path -LiteralPath .\credentials\shore-service-account.json -PathType Leaf
git check-ignore -v -- credentials/shore-service-account.json
```

Supply the approved delegated mailbox in the current PowerShell session and run the offline diagnostic first:

```powershell
$env:SHORE_GOOGLE_DELEGATED_ADMIN = Read-Host "Authorized Workspace delegated account"
python -m src.google_workspace --validate-config
```

Do not enter a password, token or credential JSON. This checks local configuration and key parsing only. When live read-only access is authorized, run the connection diagnostic:

```powershell
python -m src.google_workspace
Write-Host "Exit code: $LASTEXITCODE"
```

A successful live run indicates read-only access to both directories and prints the domain and aggregate address counts. The delegated and service-account identities and raw errors are not printed; treat any live output as environment-specific.

If the connection fails, verify the service account, enabled Admin SDK API, authorized numeric client ID, configured delegated subject, and exact two read-only scopes described in the [Configuration Guide](configuration.md#3-google-workspace-read-only-authentication). Never add write scopes to troubleshoot read access.

### 3.2 Credential and API failures

The following are possible causes, not conclusive diagnoses based solely on an error code.

| Symptom | Suggested action |
| --- | --- |
| Service-account credentials file not found | Verify the expected file path and approved secret-delivery process. |
| Credential configuration error or malformed file | Verify the explicit same-domain delegated mailbox, expected ordinary credential file, and approved key type/endpoint. Have the authorized administrator verify or replace the key securely; do not manually alter credential metadata or bypass file checks. |
| OAuth `unauthorized_client` or `access_denied` | Check domain-wide delegation scope authorization and that the numeric client ID and delegated subject are correct. |
| OAuth `invalid_grant` or authentication refresh error | Verify subject identity, key validity, authorization, and system time through authorized administrators. |
| HTTP 401 | Investigate authentication validity without logging tokens or private keys. |
| HTTP 403 | Check the API authorization, delegated user's directory permissions, and whether the specific error indicates a quota limitation. |
| HTTP 429 or quota-related HTTP 403 | Stop repeated manual retries. Allow the rate limit to clear and consult Google quota/backoff guidance. |
| HTTP 500/503 or transport failure | Check service availability and approved network connectivity, then retry later with controlled frequency. Persistent errors require escalation. |
| Successful request but unexpected counts | Verify the intended domain, scope and delegated privileges. Counts include aliases and are unique local parts, not a count of employees or distinct directory objects. |

Google's official references: [service-account OAuth errors](https://developers.google.com/identity/protocols/oauth2/service-account#jwt-error-codes) and [Directory API limits and quotas](https://developers.google.com/workspace/admin/directory/v1/limits).

Google notes that new delegation can take up to 24 hours to propagate in some cases. The current application's listing functions do not implement an explicit backoff/retry strategy for their paginated requests. Avoid retry loops that would amplify API throttling.

The diagnostic catches expected configuration, file, authentication, transport and HTTP failures without displaying raw credential or response details. Malformed response structures and repeated pagination tokens also fail verification. Unexpected exceptions remain possible. Any failed or partially failed verification is not proof of username availability.

### 3.3 Incomplete verification or username collision

If one directory lookup fails in a handled error path, the console can still produce a candidate using local reservations and the successful lookup. The candidate remains unverified.

Prefer declining the unverified-email override, addressing the directory problem, and retrying. An authorized exception requires the approver's name and reason; it does not make the address verified or create an account.

If a collision is detected with an otherwise working connection, review the proposed alternative. The application checks local history reservations and directory primary addresses and aliases. A cancelled history record can still contribute a local reservation. Do not delete a history record simply to reuse a name.

## 4. Onboarding history and identity

### Employee input rejected

Check the first and last names, required text fields, personal email syntax, and exact YYYY-MM-DD start date for the new employee. Remove control or hidden formatting characters introduced by copy and paste. If the employee's legitimate name cannot produce an ASCII username under the current naming convention or their email requires unsupported syntax, request the approved manual identity workflow without changing the employee's actual details. A rejection at the new-employee validation gate occurs before directory lookup and does not create a checklist or history row. Existing records are not silently repaired or rewritten by these validations.

### No onboarding records found

Confirm that you are in the intended repository directory and that the local history file exists:

```powershell
Get-Location
Test-Path -LiteralPath .\data\onboarding_history.csv -PathType Leaf
Test-Path -LiteralPath .\data\task_progress.json -PathType Leaf
Test-Path -LiteralPath .\data\onboarding_audit.jsonl -PathType Leaf
```

An empty new deployment can legitimately have no records. An empty list in an existing deployment may instead indicate an incorrect working directory, missing data, or an incomplete restore. Do not create replacement records until you identify which case applies.

### Missing or duplicate onboarding ID

Creation prepares known legacy columns and missing IDs before a single atomic CSV replacement; ambiguous existing IDs or malformed/unknown columns now block creation. The explicit legacy migration helper retains duplicate-ID repair for controlled maintenance, not as a standalone console command. The checklist and group review features require a valid onboarding ID. Preserve a verified backup and have a maintainer assess legacy columns, missing IDs, and duplicate IDs before running a controlled migration.

Do not manually invent a new onboarding ID to bypass a failed review restoration. The original identity may be referenced by audit events and progress files; changing it independently can break those associations.

### Incorrect employee information or status

Verify the employee from the displayed record and approved onboarding request before confirming changes. A menu row number is not an enduring identity.

Use option 5 for permitted status changes. Completed records must first reopen to In Progress, and Cancelled records must reactivate to Pending before task editing. Completion requires all saved required tasks to be complete. Enter the administrator name and reason when prompted. A stale, missing, ambiguous or malformed record must be reviewed and selected again after the underlying issue is resolved. Do not bypass the gate by editing the status CSV. The application does not offer a complete employee-profile editing or record deletion menu. Do not improvise a manual CSV modification on live files; ask a maintainer to plan a controlled correction with a verified backup and consistency checks.

### Creation stopped after writing files

A creation authorization event can exist without an onboarding-created event. When possible, a failed creation records `onboarding_creation_failed` with the failed stage. The console displays the permanent onboarding ID for reconciliation; a checklist or history record may already exist. An outcome audit failure does not roll back previous file operations.

1. Stop repeating the creation action.
2. Preserve the affected history, audit, checklist, and progress files.
3. Use the onboarding ID to determine whether the authorization, checklist, history row, and success or failure outcome exist for the intended employee.
4. Reconcile the recorded state with an authorized maintainer before retrying or repairing anything.

Do not discard audit events to make a subsequent retry appear successful.

### Local persistence rejected or replacement failed

History, progress, and audit reads reject detected links and nonordinary storage files. Their writers synchronize a temporary snapshot before replacement; a failed replacement does not truncate the previous destination. Windows file locks, insufficient space, permissions and malformed input can still prevent writes. Use a trusted local directory, close other applications that hold the files open, verify permissions and available space, preserve the originals and any remaining temporary files, and escalate unresolved errors. Do not bypass the link checks or delete temporary files while an operation is still running.

## 5. Task progress and dashboards

| Symptom | Suggested action |
| --- | --- |
| Task does not toggle | Verify the selected record and task number and respond to its confirmation. |
| No onboarding ID | Stop and arrange a supported legacy history review rather than creating another identity. |
| Audit authorization could not be written | Stop the attempted change; inspect audit directory and file access. |
| Authorization recorded but progress was not saved | Verify the current saved state after reopening the checklist. Investigate progress-file permissions or data errors and retry only after reconciliation. |
| Progress saved but text checklist failed to update | The saved progress state may be correct even if the text is stale. Resolve the output problem and verify the persisted task state; a successful subsequent authorized save regenerates the text. Reopening alone does not rewrite it. |
| Apparent progress loss after a task policy change | Compare current task categories/descriptions with the previous policy. Task IDs depend on this text. Preserve data and plan a compatible migration. |
| Checklist has a long hashed filename or an older name-based file still exists | New files use a digest of the onboarding ID and the console displays their paths. Legacy files are preserved; confirm the ID in history and use an authorized task save to regenerate the selected onboarding. |
| Checklist destination or output directory rejected | Confirm the configured directory is an ordinary operator-controlled directory and the record's destination is not a link, reparse point, directory, or multiply hard-linked file. Preserve and inspect suspicious entries through approved recovery procedures rather than removing them blindly. |
| Completed status but incomplete task list | This can arise from older records, a later policy change, or external edits. Review the actual task state and use the supported reopen workflow. |
| Alert appears unexpectedly or is missing | Review date, checklist completion, Cancelled status, filters, and local/UTC date differences. |

The progress dashboard can display individual error rows for missing IDs or invalid record content instead of reporting progress for those rows. Do not interpret an unavailable calculation as completion.

The overdue-alert view uses the local calendar date, while the upcoming-hires history function defaults to the UTC date. For date-boundary issues, inspect both without changing the workstation clock:

```powershell
Get-Date
[DateTime]::UtcNow
```

The overdue alert builder normally includes upcoming incomplete work within seven days. Program and location filters require exact matches ignoring case and surrounding whitespace, while priority can filter the visible alerts.

## 6. Audit logging and group reviews

### Audit access or malformed audit history

The audit module validates the existing JSON Lines snapshot and adds events by atomic file replacement. It refuses to extend invalid JSON, duplicate object keys or nonobject events. A damaged audit file can block any workflow that requires an audit write. Preserve the original file, stop further writes, and have a maintainer reconcile the data from trusted backups. Group approval restoration relies on the event sequence being consistent.

If audit-backed writes fail or the audit cannot be read:

- Stop the affected write or review workflow rather than repeatedly confirming the same operation.
- Check that the intended data directory and audit file exist when expected and that access is authorized.
- Close any other application session writing the records.
- Preserve a protected copy of the original history, audit, and progress files.
- Have the maintainer inspect parsing and record consistency in a controlled copy; do not edit audit lines or replace them with fabricated events.

The audit authorization of an operation is not independent evidence that its subsequent storage changes or actual administrative actions succeeded.

### Group approval review cannot be restored or completed

| Symptom | Suggested action |
| --- | --- |
| No existing review | For a valid employee with no existing review, use the explicit start-review confirmation in option 13. |
| No onboarding ID | Investigate history schema and identity before proceeding. |
| Onboarding ID or employee email mismatch | Stop; verify identity and associated audit records. Do not disclose or reuse another employee's decisions. |
| Unable to restore review or generate a group report | Preserve audit data. Check for orphaned events, unsupported group lifecycle event types, invalid attribution or mailbox identifiers, inconsistent group metadata, counts, or transitions. Do not create a duplicate review or edit audit evidence to bypass validation. |
| Group review has changed | Reopen option 13 and confirm the current decisions and review status. An earlier in-memory selection may no longer match the stored review. |
| Administrator name or change reason is required | Provide the actual authorized operator's name and required reason; do not use placeholders for live actions. |
| Repeat decision rejected | The saved group already holds that decision. No duplicate decision is needed. |
| Completion not offered | Review membership decisions. Deferred or Not Reviewed groups remain unresolved; an empty review is also ineligible. |
| Completed review blocks edits | Explicitly reopen it with administrator name and reason, then revisit the review to make a justified change. |

Local group decisions do not prove that memberships were granted, removed, or verified in Google Workspace. When diagnosing a mismatch with actual access, inspect the separate authorized system and review the approved access decision.

## 7. Reports and export issues

| Symptom | Suggested action |
| --- | --- |
| No audit events found / no CSV created | Verify the expected history of audit events. Missing input can legitimately mean no report is created. |
| No matching audit events | Clear unwanted filters or verify the case-insensitive exact event type, partial email search, and inclusive date bounds. |
| Invalid audit search | Use YYYY-MM-DD and ensure start does not follow end. Blank individual audit date bounds are allowed. |
| Group approval report fails | Verify audit readability and group review consistency before retrying. |
| CSV export cannot write | Check the intended reports directory and approved access; inspect if a file already exists before retrying. |
| Report not found in dashboard | Check the export's displayed path, supported filename pattern, expected local directory, and whether it is a regular directly contained file. |
| Report date filter excludes a file | Report dates are parsed from the timestamp in the filename and evaluated in UTC. Both report date bounds are required. |

Exported report filenames are normally timestamped and start with `audit_events_`, `audit_summary_`, or `audit_group_approval_`. The reporting dashboard excludes unsupported names, nested files, symbolic links, and Windows reparse points, and rejects a linked reports directory. Do not bypass these checks by altering the storage references.

The dashboard displays metadata, not spreadsheet contents. Inspect authorized exports using the organization's approved data-handling procedure; protect employee information and do not enable unexpected spreadsheet active content. See [report and file-handling safeguards](security.md#8-report-and-file-handling-safeguards).

## 8. Windows and Git warnings

The following issues were observed during the original production readiness work on Windows. A warning alone does not establish its cause or mean a Git operation succeeded.

### 8.1 Directory cleanup prompt

During a branch switch, deletion, or remote-reference pruning, Git may report a directory deletion failure and ask whether to retry.

Possible contributing factors are a directory still in use or remaining contents. If a retry does not resolve it, respond N and let the operation return control. Then verify the actual branch/reference result and working tree. Do not repeatedly retry an operation without investigating the cause.

```powershell
git status
git branch -a
git branch -vv
git log -1 --oneline
```

In the documented PR #21 cleanup, the removed feature references no longer appeared and the working tree was clean despite directory-removal warnings. An empty leftover directory did not require manual changes to Git metadata.

If the expected removal or switch did not occur, close relevant file viewers or other sessions safely and investigate the blocked directory. Do not manually delete .git directories, run broad cleanup commands, or force branch deletion as a first response.

### 8.2 LF/CRLF warning

The message that LF will be replaced by CRLF on the next Git operation is a line-ending notification. Confirm actual content and whitespace quality using:

```powershell
git diff --check
git diff --stat
git status --short
```

When changes are staged, use `git diff --cached --check` as well. Do not rewrite all files solely to suppress a benign notification.

If `git diff --check` reports trailing whitespace, fix the intended changes before staging or committing. Markdown hard breaks made with trailing spaces can also trigger this check; prefer a list, paragraph break, or another intentional Markdown structure.

### 8.3 Documentation ZIP extracted without changes

If an expected replacement is not reflected in the working tree, verify the archive exists, the current directory and branch are correct, and the intended file appears in Git's diff. A repeated file with identical contents may produce no diff; an old unchanged file is not a successful update.

When applying a versioned project update archive, inspect its contents first and overwrite only the intended project files. Do not extract an unfamiliar archive over credentials, local data, or existing uncommitted work.

## 9. Automated tests and coverage

### 9.1 Repeat the documented validation

In an isolated development environment with the development dependencies installed:

```powershell
python -m pip check
python -m ruff check .
python -m pytest -q -ra -W error --cov=src --cov-branch --cov-fail-under=99 --cov-report=term-missing
```

The merged production readiness baseline had 2,494 statements, 764 measured branch opportunities, no uncovered statements, and four missing branch paths. The combined result was 99.88%. The CI threshold is 99% combined statement and branch coverage. Test failures fail CI even if the threshold is reached.

A targeted single-module test run is not a full-application coverage comparison. Regenerate coverage for the complete source tree before comparing it with the preserved baseline. Keep original baseline and checkpoint artifacts separate from active reports.

### 9.2 Coverage JSON parsing in PowerShell

During baseline analysis, plain `ConvertFrom-Json` failed because the coverage JSON contained an empty-string object key. In PowerShell 6.0 and later the `-AsHashtable` option handles these keys. Use PowerShell 7 or a Python JSON reader rather than removing data from the report.

For example, after generating a complete JSON coverage report:

```powershell
$coverage = Get-Content -LiteralPath .\output\coverage.json -Raw |
    ConvertFrom-Json -AsHashtable -ErrorAction Stop

$totals = $coverage['totals']

[PSCustomObject]@{
    Statements         = $totals['num_statements']
    MissingStatements  = $totals['missing_lines']
    Branches           = $totals['num_branches']
    MissingBranches    = $totals['missing_branches']
    CombinedCoverage   = $totals['percent_covered']
}
```

The report can be generated using the full CI-style coverage command documented in the [Testing and Coverage Assessment](testing-coverage.md). Do not compute percentages from a parse failure or from a zero denominator. See [Microsoft Learn: ConvertFrom-Json](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.utility/convertfrom-json).

### 9.3 Windows CI logging path comparison

The first production-readiness pull request run passed the coverage gate but failed five entry point logging tests on a Windows runner. The assertion compared the file handler's short Windows path with an expanded path to the same file.

The correction at commit `e658ad4` compares file identity using `Path.samefile()`, instead of requiring identical path text. This retains the assertion that the intended log file is used. The application source and coverage requirement were unchanged. All four required CI jobs passed following that correction.

To reproduce entry point tests in the intended environment:

```powershell
python -m pytest tests/test_main.py -v --cov=src.main --cov-branch --cov-report=term-missing
```

See [Python pathlib reference](https://docs.python.org/3.13/library/pathlib.html#pathlib.Path.samefile).

### 9.4 Symbolic-link tests skipped locally

The documented Windows workstation reported two skipped report-inventory tests because file or directory symbolic links were unavailable. This is an environment-dependent skip, not general proof that link-related behavior was exercised on that workstation. The automated cross-platform CI runs are important complementary evidence.

Do not change workstation security policy or disable unrelated tests simply to eliminate skips. Record the exact reason and verify the relevant tests in a supported, authorized environment.

### 9.5 CI failed or coverage artifacts are missing

Open the failing matrix job and inspect the specific step, environment, and commit. Distinguish dependency failure, lint failure, test failure, coverage threshold failure, and artifact-upload failure. The threshold may pass despite failing tests.

The workflow uploads XML and JSON coverage reports after a completed test step on success or failure when the workflow is not cancelled. A cancelled workflow, an earlier dependency/lint failure, or an error before report generation may result in missing artifacts. Artifact names identify the OS and Python version. The upload step warns if files are absent; check its output rather than relying on the summary status alone.

Fix the underlying issue in the development branch and rerun the required CI matrix. Do not lower the coverage threshold or merge a pull request past a failing required check.

## 10. Recovery and safe escalation

A status or task authorization event without a corresponding outcome requires reconciliation. Compare the correlation ID, selected onboarding ID, requested state and actual stored state. If the console says state was saved but outcome auditing failed, do not assume rollback or repeat the same action blindly. Stop, preserve the records, and arrange authorized recovery. Read-only review does not automatically regenerate the text checklist.

The application uses separate local files rather than a transactional database. Back up and recover related history, task progress, and audit files as a coherent set where feasible. Checklists and reports can be generated from some underlying state, but existing exports may also be required historical records and must follow retention policy.

For an offline verified copy of the three authoritative records, follow the [Backup and Recovery Guide](backup-recovery.md). The utility refuses existing destinations, invalid manifests, unexpected files, unsafe links, changed digests, and oversized records. Do not repair a failed verification by editing its manifest or deleting unexpected evidence. Preserve the failed copy under approved procedures and investigate before selecting a trusted replacement. Staging never overwrites live data and is not a business-level consistency check.

For any incident involving possible data loss or partial writes:

1. Exit the affected application session and prevent additional writes.
2. Preserve the original files through approved backup and evidence procedures.
3. Identify the last verified consistent state and intended application revision.
4. Ask an authorized maintainer to assess recovery on a protected copy.
5. Restore only an approved set of data from a verified backup, reconciling changes made after that backup.
6. Verify history identities, task progress, audit-backed reviews, and read-only reports before resuming live work.

Do not delete operational data, clear the audit log, use Git to roll back ignored files, or run a history rewrite without an approved recovery plan.

### Collect diagnostics safely

For the maintainer, provide the application revision, Python version, operating system, selected console option, time and timezone, sanitized exception type or message, and whether a confirmation or partial-save warning appeared.

Include CI job links or relevant sanitized log excerpts for development failures. Do not share entire live history or audit exports, authentication JSON, personal email addresses, group inventories, private absolute paths, or sensitive coverage metadata with unauthorized recipients.

If a credential or employee record may have been exposed, notify the organization's security team through its approved incident channel and follow the [incident response procedure](security.md#11-incident-response-and-responsible-reporting) rather than processing the incident through a public issue.

This guide documents known behavior and previously observed issues. Exact root causes must still be confirmed in the affected environment.
