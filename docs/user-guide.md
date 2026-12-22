# User and Administrator Guide

This handbook explains how authorized IT staff use the Shore IT Onboarding console to plan, track, review, and report employee IT onboarding.

The application keeps local onboarding records and uses Google Workspace for read-only address verification. All actual account creation, group assignment, device enrollment, and other provisioning must be carried out using the appropriate authorized administrative systems. A recorded approval or completed checklist item is not a remote change or proof of a remote change.

## 1. Before starting

For live directory verification, the approved same-domain delegated account must be supplied through the `SHORE_GOOGLE_DELEGATED_ADMIN` process environment setting before launching the application. See the [Configuration Guide](configuration.md#4-validate-directory-configuration) for offline configuration validation and the separate authorized live diagnostic. A missing or invalid account/key is not successful verification.

- Follow the [Installation Guide](installation.md) to prepare the application.
- Review the [Configuration Guide](configuration.md) and verify the read-only Directory API connection before using live employee data.
- Use an authorized workstation with access to the intended local data files.
- Confirm the employee's identity, start date, required equipment, and access requirements from the approved onboarding request.
- Protect real employee data and use only approved channels for transferring reports or initial sign-in instructions.

Activate the intended virtual environment, navigate to the repository root, and launch:

```powershell
python -m src.main
```

Use one console operator at a time. Do not run a second session while another operator is modifying the same local files.

## 2. Main menu reference

| Option | Action | Effect |
| ---: | --- | --- |
| 1 | Create New Onboarding | Creates local history and checklist files after required confirmations; writes audit events. |
| 2 | View Pending Onboardings | Displays history rows marked Pending or In Progress. |
| 3 | View Upcoming Hires | Displays non-cancelled employees with a start date of today or later. |
| 4 | View Onboarding History | Displays all stored onboarding history. |
| 5 | Update Onboarding Status | Updates a local history record's overall status. |
| 6 | View Audit Log | Displays recent matching audit events. |
| 7 | View Audit Summary | Displays aggregate local audit statistics. |
| 8 | Export Audit Events to CSV | Writes a filtered or complete audit event CSV. |
| 9 | Export Audit Summary to CSV | Writes aggregate audit statistics to CSV. |
| 10 | Manage Onboarding Checklist | Updates local task completion and regenerates the text checklist on a successful save. |
| 11 | View Onboarding Progress Dashboard | Displays checklist and overall onboarding status summaries. |
| 12 | View Overdue Onboarding Alerts | Displays incomplete-work alerts based on employee start dates. |
| 13 | Review Google Workspace Group Recommendations | Displays recommendations and permits explicitly confirmed local approval operations. |
| 14 | View Group Approval Reporting Dashboard | Displays reconstructed local group review summaries. |
| 15 | Export Group Approval Report to CSV | Writes local group review summaries to a CSV. |
| 16 | Reporting Dashboard | Opens the read-only inventory of generated reports. |
| 17 | Exit | Returns control to the shell. |

After actions 1 through 15, press Enter when prompted to return to the main menu. The reporting dashboard has its own return option. When selecting employee records, enter the displayed record number or C where offered to cancel the selection.

## 3. Create a new onboarding (option 1)

### 3.1 Enter employee details

The console prompts for the following details in order:

| Prompt | Input |
| --- | --- |
| First name | Required. |
| Middle name | Optional; press Enter to omit. |
| Last name | Required. |
| Position | Required; use the approved job title. |
| Department | Required. |
| Primary program | Required; enter None if not applicable. |
| Additional programs | Optional; separate multiple values with commas. |
| Location | Required. |
| Supervisor | Required. |
| Personal email | Required; verify the address against the approved request. |
| Start date | Required; use YYYY-MM-DD. |
| Device needs | Choose the appropriate numbered options. |

The console checks required fields, single-line text, and the exact YYYY-MM-DD calendar date format. Ordinary text fields allow up to 256 characters; additional programs allow up to 32 items, each up to 256 characters, within a 2,048-character prompt. Control characters, hidden formatting characters, and line separators are rejected. Names and program labels retain their Unicode spelling.

Personal email must have conventional unquoted mailbox syntax with an ASCII local part and a valid domain (internationalized domain labels are supported). This is a local syntax check, not a test of ownership, deliverability, or consent. If an authorized address requires unsupported syntax, use the approved manual workflow. Do not substitute an inaccurate address or name simply to pass validation.

### 3.2 Select device requirements

| Selection | Device |
| ---: | --- |
| 1 | Chromebook |
| 2 | Windows Laptop |
| 3 | MacBook |
| 4 | iPhone |
| 5 | iPad |
| 6 | Android |
| 7 | None |

Enter comma-separated numbers to choose multiple devices. For instance, `2,4` selects a Windows laptop and an iPhone. Select `7` alone when no device is required. The console rejects unsupported selections and the combination of None with an actual device, and removes duplicate device selections.

Device-specific tasks are generated from the configured policy. Staff must perform the actual provisioning separately.

### 3.3 Review the proposed username

The application checks local onboarding history and both Workspace directories, including aliases, then applies the configured naming convention. It tries first initial plus last name, then includes the middle initial if available, then tries a numeric suffix. Candidates are limited to 64 ASCII alphanumeric characters, shortening the normalized name portion when needed to retain the suffix. The reserved usernames `abuse` and `postmaster` are skipped.

The first and last names must produce a normalized component beginning with a Latin letter under the current naming convention. If a legitimate name cannot be represented, stop and request the approved identity exception process rather than altering the employee's legal name. Middle names without a usable normalized component are preserved in display information but do not contribute an initial.

Review the verification status and proposed email in the summary. A reported collision is handled by generating an alternate proposal, not by changing an existing Google account.

A successful directory lookup is a point-in-time check. Before provisioning a real account, confirm that the address remains available in the authorized administrative interface.

### 3.4 Handle incomplete verification

If a handled directory lookup fails, the console warns that the address is not fully verified. Successful lookup results and local reservations can still contribute to the proposed name, but they cannot establish availability across the entire directory.

The recommended response is to decline the unverified-email override, resolve directory access, and retry.

When an authorized administrator explicitly approves an exception:

1. Confirm the unverified-email warning only after reviewing the collision risk.
2. Supply the approving administrator's name.
3. Supply the reason for the exception.
4. Review the final summary and confirmation separately.

An override is recorded in the audit log. It does not authorize access or create the Google Workspace user. Declining or cancelling can also leave audit events even though no checklist or history record is created.

### 3.5 Review recommendations and confirm

The summary shows the proposed employee identity, devices, and catalog-backed group recommendations. Treat the recommendations as advisory. Do not grant access until a human review establishes the employee's need.

At the final confirmation, enter Y or Yes to create the local onboarding or decline to cancel. Required audit checkpoints must succeed before record creation is authorized.

On success, the application displays the proposed Shore email, generated text checklist path, and onboarding history path. The new history record starts with status Pending and a unique onboarding ID.

If creation stops after authorization, record the displayed onboarding ID and inspect the checklist, history and correlated audit authorization and outcome before retrying. A checklist can exist without a history row, and a history row can exist without a success audit. New creation refuses to overwrite a checklist already present for its ID. The application preserves those records rather than attempting automatic rollback. Malformed or unsafe local storage blocks relevant operations; contact a maintainer rather than replacing or editing the files yourself.

## 4. View onboarding records (options 2, 3, and 4)

Use option 2 for open work. It includes both Pending and In Progress records.

Option 3 lists hires whose start date is today or later, excluding Cancelled records. Its definition is date-based rather than a list of unfinished work; a future employee marked Completed may still appear. Start-date calculation in the history function uses the UTC calendar date.

Option 4 displays all stored history, including Completed and Cancelled records.

Review the displayed employee, program, position, location, email, start date, equipment, and status when selecting a record. A displayed row number is a selection within the current list, not a permanent employee ID. The onboarding ID is distinct from the username.

## 5. Update overall status (option 5)

1. Select **Update Onboarding Status**.
2. Select the employee's displayed number or enter C to cancel.
3. Verify the selected employee and current status.
4. Choose the desired status from the list below.
5. Confirm the change with Y or Yes, or decline to leave the status unchanged.
6. Enter the administrator name and a meaningful reason when prompted. Both are required. The name is operator-entered attribution, not an authenticated login.

| Selection | Status | Suggested operational meaning |
| ---: | --- | --- |
| 1 | Pending | Work has not yet begun or is awaiting preparation. |
| 2 | In Progress | IT staff are actively completing the onboarding work. |
| 3 | Completed | The authorized operator has confirmed required work is finished. |
| 4 | Cancelled | The onboarding should not continue. |
| 5 | Cancel | Return without changing status. |

The application enforces these transitions:

| Current status | Permitted next status |
| --- | --- |
| Pending | In Progress, Cancelled |
| In Progress | Completed, Cancelled |
| Completed | In Progress (reopen) |
| Cancelled | Pending (reactivate) |

Selecting the existing status or an unlisted transition is rejected. Before marking Completed, the application requires every currently generated required checklist task to have a saved completed state. This is a local task-state check, not live provisioning verification or an independent group-review completion check. Verify group decisions and actual access separately.

Cancellation changes the history status; it does not delete the record, release its reserved local username, retract group decisions, or remove a live account. History-related username reservations may include cancelled records.

The status update checks the selected permanent ID and current record snapshot, requires a saved authorization audit event, replaces the history CSV, then records a correlated successful outcome event. Failure during the history write attempts a correlated failure event. If the outcome audit fails after history is saved, stop and reconcile both stores before retrying. Reopening or reactivating preserves the existing tasks and audit history.

## 6. Manage onboarding checklists (option 10)

1. Select employee history by number or cancel with C.
2. Verify the employee and overall onboarding status. Only Pending and In Progress records can be edited; reopen Completed or reactivate Cancelled records first. Records with ambiguous IDs are rejected.
3. Review the regenerated task list and recorded completion marks.
4. Enter a task number to toggle it between pending and complete.
5. Confirm the requested task change.
6. Repeat for other tasks, or enter C to return.

The console displays `[ ]` for pending tasks and `[X]` for completed tasks. The percentage is based on the generated tasks and stored task states. Complete a task only after verifying that its real-world work has been performed.

Task states are saved in `data/task_progress.json`, keyed by permanent onboarding ID and deterministic task ID. Generating a new checklist file reflects the saved task states. Toggle operations do not automatically change the overall onboarding status.

A required audit authorization event precedes any saved task state change. A correlated outcome event follows the saved change, or a failure event is attempted if the progress write fails. If the outcome audit fails after progress is saved, the console does not regenerate the text checklist and tells you to reconcile local records before retrying. Authorization alone does not prove a successful save or real-world task completion.

If the text checklist cannot be rewritten after a progress save, the saved JSON task state remains authoritative for checklist progress. Resolve the write problem and verify the displayed tasks when reopening the menu; a successful subsequent approved task save regenerates the checklist. Opening the menu alone does not automatically rewrite the file.

New checklists use the permanent onboarding ID instead of employee names. Their filename is `onboarding_<sha256>.txt`, where the digest is calculated from the trimmed ID encoded as UTF-8. Each distinct onboarding ID has its own filename, and subsequent successful task saves regenerate that record's checklist at the same path. The console displays the generated or updated path. The employee name and other checklist details remain inside the file, so continue to protect its contents.

Older name-based checklist files are not renamed, deleted, or overwritten by this change. A successful task save for an older onboarding with a valid ID creates its new record-specific checklist. Preserve earlier files according to the approved records-retention procedure, and verify the onboarding ID against history before acting on a legacy checklist.

## 7. Monitor progress and overdue work (options 11 and 12)

### 7.1 Onboarding Progress Dashboard

Option 11 shows each employee's overall status, saved checklist completion count, and percentage. The summary counts total onboardings, completed and incomplete checklists, records with errors, and overall status totals.

A record with an unavailable progress calculation is not a completed checklist. Investigate the identified record before using its results for operational decisions.

A completed checklist does not automatically set the overall status to Completed. A new transition to Completed requires all currently required tasks to be recorded complete. Older records or later policy changes may still produce discrepancies; use this dashboard to reconcile them.

### 7.2 Overdue Onboarding Alerts

Option 12 displays incomplete checklist work for non-cancelled records based on the local calendar date. At the current default, upcoming alerts cover seven days.

| Alert priority | Timing |
| --- | --- |
| Critical | Seven or more days past the start date. |
| High | One to six days past the start date. |
| Medium | Start date is today. |
| Low | Upcoming start date within the seven-day window. |

The console accepts optional program, location, and priority filters. Program and location matching are case-insensitive exact matches after trimming whitespace. Leave fields blank for an unfiltered view. Priority accepts Critical, High, Medium, Low, or All.

Alerts are sorted by priority, start date, employee, and onboarding ID. Fully completed or empty checklists and Cancelled records are excluded from active alerts. A record with status Completed but an incomplete checklist can still produce an alert; reconcile the data rather than ignoring it.

Alert summaries reflect the current filters, and records requiring review are displayed separately when detected. This is an interactive view, not a scheduled notification or email service.

## 8. Google Workspace group review workflow (option 13)

The application keeps local review decisions in audit records. It does not query live group membership as part of recommendation generation or change any membership. Even an automatic-policy recommendation is only a suggestion.

### 8.1 Start a review

1. Select option 13 and the intended employee.
2. Review the recommendations, inherited relationships, and manual-review notes.
3. If no local review exists, enter the single letter Y when offered to create one.
4. Enter the authorized administrator's name.

The application records a new review with status In Progress and the actionable groups requiring decisions. Inherited and excluded suggestions are not direct approval items. A review can be empty when no actionable recommendations exist; an empty review is not eligible for completion. The console does not offer a way to add groups to an existing review. Refer such cases to the appropriate manual access review process rather than trying to replace or duplicate the saved review.

Starting a review returns to the main workflow. Select option 13 again for the same employee to restore the local review and record decisions.

### 8.2 Record a decision

1. Open option 13 for the employee again.
2. Review the restored local review status and group decisions.
3. Confirm that you want to select a group.
4. Choose the displayed group number, or C to cancel.
5. Choose Approve, Reject, or Defer. Option 4 or C cancels the decision selection.
6. Review the preview, which has not yet changed anything.
7. Confirm saving the local decision.
8. Supply the administrator name.

| Decision | Interpretation |
| --- | --- |
| Approved | Local authorization decision supporting the requested group access. |
| Rejected | Local decision not to grant the requested access. |
| Deferred | The decision remains unresolved pending further review. |
| Not Reviewed | Initial state for groups without a saved decision; not a selectable new decision. |

Changing a previous decision requires a reason. Saving the same decision again is rejected by the approval service. Administrator names, group names, reasons and notes accepted by the approval service must be bounded single-line text (at most 1,024 characters). A stale review cannot be saved; reopen option 13 and recheck the current decisions before confirming a new action.

The confirmation records an audit-backed local decision only. Perform any actual access assignment through the appropriate authorized system after verifying current group eligibility.

Reopen option 13 to select another group. If the onboarding ID is ambiguous, the restored employee identity is missing, or identity information does not match the selected employee, the console blocks the decision view; investigate rather than attempting to create a duplicate review. Invalid or orphaned group lifecycle events anywhere in the audit history block restoration and group reporting until reviewed.

### 8.3 Complete a review

A nonempty review is eligible for completion only when every actionable group has a final decision of Approved or Rejected. Deferred and Not Reviewed items remain unresolved.

When prompted to complete the local review:

1. Verify all final decisions.
2. Confirm completion.
3. Enter the administrator's name.

Completion records an audit event and changes the review status to Completed. It does not update overall onboarding status or apply any membership changes.

### 8.4 Reopen or revise a completed review

Open option 13 and the completed review. A completed review must be reopened before a decision can be changed. When the console asks about reopening:

1. Explicitly confirm reopening.
2. Enter the administrator's name.
3. Enter a reason for reopening.

The review becomes In Progress and retains previous decisions. Open the review again to select and revise a decision with its change reason. Complete the review again after all necessary decisions are final.

If a save, restore, completion, or reopening fails, verify the audit history before retrying. Do not manually edit audit events or create a replacement history record to bypass the error.

## 9. Audit and group review reporting (options 6-9, 14, and 15)

| Option | Information |
| ---: | --- |
| 6 | Matching audit events, showing up to the 20 most recent matches. |
| 7 | Audit event counts, distinct employee emails, verification outcomes, administrator override counts, and onboarding outcomes. |
| 8 | Timestamped CSV containing all matching audit events. |
| 9 | Timestamped CSV containing aggregate audit statistics. |
| 14 | Group review totals, status counts, reopened reviews, group decision counts, unresolved items, and individual review summaries. |
| 15 | Timestamped CSV containing locally reconstructed group review summaries. |

Options 6 and 8 accept an optional case-insensitive partial email match, case-insensitive exact event-type match, and inclusive UTC start and end dates in YYYY-MM-DD format. Either date may be left blank. Leave all fields blank to work with the entire audit log. The audit viewer still shows only up to 20 most recent matches, whereas the event export includes all matching records.

Reports are based on recorded audit events, not independent proof of live access or a complete inventory of all administrator activity. Only selected actions have explicit audit events. For example, group review creation, decisions and revisions, completion, reopening, task-progress changes, and overall status updates are audit-backed operations.

Reports generated through options 8, 9, and 15 are placed under `reports/` with timestamped filenames. If the underlying records are absent or no events match an event filter, a report may not be created. Review the displayed result and file path rather than assuming export success.

Treat reports as sensitive records and share only the minimum necessary information through approved channels.

## 10. Reporting Dashboard (option 16)

The report inventory dashboard is read-only. It discovers recognized CSV reports and displays metadata; it does not open their contents, generate replacements, edit, or delete reports.

| Submenu selection | Action |
| ---: | --- |
| 1 | View Report Summary |
| 2 | List All Reports |
| 3 | Filter Reports by Type |
| 4 | Filter Reports by Date Range |
| 5 | View Report Details |
| 6 | View Most Recent Reports |
| 7 | Return to Main Menu |

Filter by type using the offered choices: Audit Events, Audit Summary, or Group Approval. The date filter requires inclusive start and end dates evaluated in UTC. Option 5 displays metadata for the selected report, not its contents. Option 6 accepts a positive report count or Enter for the default of 10.

Filename patterns recognized by the dashboard are:

```text
audit_events_<timestamp>.csv
audit_summary_<timestamp>.csv
audit_group_approval_<timestamp>.csv
```

Generated timestamps have the format YYYYMMDD_HHMMSS_microseconds. Keep reports in the intended report directory and avoid renaming the files arbitrarily if their discovery is required.

Use an approved local viewer if authorized to inspect a report's contents. Close the reporting dashboard with its option 7, then exit the main console with option 17 when finished.

## 11. Worked example: fictional employee

The following example illustrates the workflow, not actual Shore employee or group data. Do not create practice records in a live production data directory or use production credentials for training. Use an isolated, approved training copy with fictional data and a mock or approved test directory. The interactive console does not provide a separate dry-run switch. The automated test suite is the preferred way to exercise behavior without a live directory.

| Field | Fictional example |
| --- | --- |
| First name | Avery |
| Middle name | Morgan |
| Last name | Lee |
| Position | Classroom Assistant |
| Department | Example Department |
| Primary program | Example Learning Program |
| Additional programs | Leave blank |
| Location | Example Campus |
| Supervisor | Jordan Example |
| Personal email | avery.lee@example.com |
| Start date | 2030-01-15 (illustrative; select an appropriate training date) |
| Devices | 2,4 (Windows laptop and iPhone) |

Expected workflow:

1. Open option 1 and enter the details. Examine the proposed username: the base would be `alee`; if crowded, the next available candidate could be `amlee` or a numbered alternative.
2. In an authorized training environment, verify the directory or mock result, review group suggestions, and confirm only if local training records are intended.
3. Use option 4 to confirm the local record and option 5 to mark it In Progress.
4. Use option 10 to inspect and record fictional task completion. Never mark a real task complete before verifying its execution.
5. Use option 13 for an actionable training group review, if the test catalog yields recommendations. Resolve decisions, complete the review when eligible, and inspect its summary through option 14.
6. Review options 11 and 12, interpreting the example start date relative to the training date.
7. Once all fictional provisioning steps and review requirements have been reconciled, use option 5 to mark the training record Completed.
8. Export an approved training report through options 8, 9, or 15 and locate it through option 16.

Exact generated groups, checklist counts, and filenames depend on the configured catalog, policy, and training data.

## 12. Daily administrator routine and recovery

**Daily review**

- Inspect pending work, upcoming hires, and overdue alerts (options 2, 3, and 12).
- Verify outstanding device, account, and security tasks in the checklist manager (option 10).
- Review unresolved access decisions (options 13 and 14).
- Reconcile completed tasks with overall onboarding statuses (options 5 and 11).
- Export necessary audit or group review reports to approved storage, when required.

**When an operation fails**

| Situation | Recommended action |
| --- | --- |
| No onboarding records found | Verify that you launched within the intended project directory and that the expected history exists. |
| Missing onboarding ID | Do not invent or manually replace an ID. Preserve the data and have a maintainer review supported history migration before changing it. |
| Directory verification incomplete | Decline the override when possible; verify credentials and scope authorization before retrying. |
| Audit update or review restoration fails | Stop the affected workflow and preserve the audit history; inspect before retrying. |
| Partial history/checklist creation warning | Check saved files and audit events for the same employee before repeating creation. |
| Task state saved but checklist not rewritten | Fix the output issue and verify persisted progress before a subsequent approved checklist save. |
| Report missing from the inventory | Verify export success, expected directory, and filename. |
| Incorrect employee selected | Cancel before confirmation; if a change has already been made, use the appropriate supported correction workflow. |

Do not delete the history, audit, or progress files to clear an error. Preserve a verified backup and escalate unexpected failures to the maintainer.

## 13. End-of-onboarding checklist

Before setting an employee's overall status to Completed, verify:

- [ ] Employee identity and actual assigned address are confirmed.
- [ ] Required account and device provisioning was completed in authorized tools.
- [ ] Applicable access reviews have final decisions and actual approved memberships have been verified separately.
- [ ] Required software, network, security, and handoff work is complete.
- [ ] Task completion accurately reflects performed work.
- [ ] Any exception, deferred work, or audit inconsistency has been resolved or recorded according to organizational procedures.
- [ ] Necessary records and reports are retained securely.

This checklist is an operational recommendation; the status update enforces saved required-task completion, not every operational condition listed above. The operator remains responsible for verifying the actual provisioning work.
