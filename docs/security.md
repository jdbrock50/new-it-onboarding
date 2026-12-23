# Security and Privacy Guide

This document describes security controls, operating responsibilities, and known limitations of the Shore IT Onboarding application. It is intended for authorized IT administrators, security reviewers, and maintainers.

The current application is a local, file-based console tool with read-only Google Workspace directory integration. It handles employee information and uses an authorized delegated service account. It must be operated within the organization's approved access, data-handling, incident-response, and retention procedures.

This guide is an implementation assessment, not a penetration test, formal security certification, legal compliance opinion, or approval to deploy in every environment. The local and CI coverage results do not establish the absence of vulnerabilities.

## 1. Security boundary and responsibilities

| Boundary | Current behavior |
| --- | --- |
| Google Workspace | Reads directory addresses and aliases; does not create, delete, suspend, or modify accounts or group memberships. |
| Device and application provisioning | Generates local tasks; does not execute device-management commands or grant access. |
| Group approvals | Records local decisions and review states. Membership changes must be performed separately by an authorized administrator. |
| Application access | Relies on the workstation's user account and filesystem permissions. The console does not implement its own login, role-based access control, or multi-user authorization system. |
| Local records | Stores structured history, audit and progress files, text checklists, reports, and application logs. |
| Reporting | Generates local CSV output and provides a separate metadata-only report inventory. |
| Administrative identity | Captures administrator names and, where required, reasons for selected actions. These typed names are accountability fields, not cryptographically authenticated identities or proof of authorization. |

Use one authorized operator at a time. Do not expose the project directory through a public share, permit untrusted users to write to its storage, or turn the console into a shared service without an additional security assessment.

## 2. Google Workspace authentication and least privilege

The current integration constructs delegated service-account credentials in `src/google_workspace.py`. The application requests only these scopes:

```text
https://www.googleapis.com/auth/admin.directory.user.readonly
https://www.googleapis.com/auth/admin.directory.group.readonly
```

The code requests primary email addresses and aliases via paginated user and group list calls and filters results to the configured domain. It does not fetch passwords or create new accounts.

The Directory API scope definitions are broader than the individual fields the program requests. In particular, the group read-only scope also permits reading group membership information, even though the application's address-verification code does not list members. Response field selection reduces the data received by this program; it does not restrict a credential's authorized use in another program.

Arrange authorization through the organization's Cloud and Workspace administrators. Use a dedicated integration account with only the needed delegation scopes and an appropriately limited delegated Workspace subject. Do not grant write scopes or unrelated service permissions to resolve an authorization failure.

Domain-wide delegation authorizes a service account client for specified scopes across the domain. The same-domain delegated subject explicitly configured in the process environment is not the only subject a stolen key could potentially be used to impersonate. Read-only access reduces mutation risk, but an exposed key can still allow unauthorized disclosure of directory information.

See the [Configuration Guide](configuration.md), [Google Directory API scope definitions](https://developers.google.com/workspace/admin/directory/v1/guides/authorizing), and [Google domain-wide delegation guidance](https://developers.google.com/identity/protocols/oauth2/service-account#delegatingauthority).

## 3. Credential protection

The current implementation expects a service account JSON file in the local credentials directory. This is a user-managed key, not a keyless or short-lived identity provider. Google recommends avoiding service account keys when a supported alternative is available. If the organization prohibits key files, the application needs an approved authentication redesign; do not disable organizational restrictions to make the existing implementation work.

Before initialization, the directory integration requires an explicitly configured same-domain delegated mailbox, with no hardcoded fallback. It reads one bounded credential snapshot from the expected project path, rejects detected unsafe links or nonordinary files, rejects ambiguous/invalid JSON and unexpected credential types, and restricts the token endpoint to Google's standard HTTPS OAuth endpoint. Only selected validated fields are handed to the authentication library; arbitrary credential metadata cannot select another endpoint, API universe or scope. The Google Auth SDK validates and parses the private key.

The offline `--validate-config` diagnostic does not contact Google. Live diagnostics and console error paths omit credential contents, delegated and service-account identities, raw OAuth errors and HTTP response bodies. Malformed directory responses and repeated pagination tokens are rejected rather than accepted as complete verification. Unexpected SDK errors or externally enabled debug logging are outside this guarantee.

These controls do not establish key provenance, authenticate the human operator, enforce filesystem ACLs, prevent concurrent path substitution, or confirm live authorization. A user-managed service-account key still requires an approved lifecycle and protected storage. A same-domain address check does not establish privilege; use a dedicated, authorized subject with the least required directory-reading privileges.

### Required handling practices

- Deliver the key using an organization's approved secrets-management process.
- Restrict access to the operating account and approved security administrators.
- Do not paste the key or private key material into source code, environment templates, support tickets, chat, screenshots, or logs.
- Do not duplicate the key into ordinary source backups, downloadable training archives, or shared folders.
- Rotate or retire key material according to the approved credential lifecycle and promptly remove unnecessary delegation.
- Review authorized client scopes, delegated user permissions, and service account keys periodically; configure the approved mailbox in the process environment before using live directory access.
- Use separate approved credentials and fictional records for development or training if a live test integration is required.

Check the expected file's existence without printing its contents:

```powershell
Test-Path -LiteralPath .\credentials\shore-service-account.json -PathType Leaf
git check-ignore -v -- credentials/shore-service-account.json
git ls-files -- credentials/
```

The credential must not be tracked. Ignore rules reduce accidental staging of untracked files, but they do not remove files previously tracked in Git or protect files from other access on the workstation.

For more information, see [Google Cloud service account key best practices](https://docs.cloud.google.com/iam/docs/best-practices-for-managing-service-account-keys) and [key rotation guidance](https://docs.cloud.google.com/iam/docs/key-rotation).

## 4. Employee information and local storage

Treat all live operational content as organization-controlled data. Even a proposed employee email, onboarding ID, timestamp, review decision, or aggregate count may be sensitive in context.

| Record or location | Data that may be present | Required handling |
| --- | --- | --- |
| `data/onboarding_history.csv` | Names, personal and work addresses, role, programs, supervisor, location, dates, devices, status, and onboarding ID. | Restrict read and write access; back up and retain according to policy. |
| `data/onboarding_audit.jsonl` | Employee identifiers, event timestamps, approval names and reasons, group decisions, task descriptions, and file paths. | Restrict writes; preserve original event history and approved backups. |
| `data/task_progress.json` | Onboarding identifiers, task identifiers, task completion state, and most recent update timestamps. | Protect integrity; use the console for state changes. |
| `output/` | Text checklists containing employee identity and task details, and generated test coverage files. | Distinguish operational records from test artifacts; restrict disclosure. |
| `reports/` | CSV audit event, summary, and group approval exports. | Share only with authorized recipients and retain as approved. |
| `logs/app.log` | Application startup and shutdown messages; operational diagnostics may contain environment details. | Restrict access and review before external sharing. |
| `credentials/` | Authentication material used by the read-only directory integration. | Apply stronger secret-handling controls; never commit or distribute casually. |

The data and log paths are ordinarily relative to the application's working directory. Always launch from the intended controlled installation directory.

The current source does not implement application-level encryption of local records, managed database permissions, or automated retention and deletion policies. The organization must provide appropriate filesystem access restrictions, storage encryption, secure backups, and retention for its environment.

Collect only the information needed for the approved onboarding workflow. The current console requires a personal email address; review its necessity with the data owner before broader adoption. Avoid including passwords, access tokens, medical details, or unrelated personal information in approval reasons, task descriptions, or audit notes.

## 5. Username verification and exception handling

New onboarding input is validated before directory queries, audit authorization, or checklist creation. Single-line fields reject controls, invisible formatting characters, line separators, and values exceeding the local limits. Date input requires YYYY-MM-DD, and personal email receives a conventional mailbox syntax check. New direct history writes also validate the employee data and require the resolved email to belong to the configured domain and not use a reserved local part. Existing rows are not retroactively rewritten or validated by these changes.

Username candidates retain the configured ASCII naming order, fit within the primary username's 64-character limit, and avoid the reserved names `abuse` and `postmaster`. See Google's [name guidelines for managed users and groups](https://knowledge.workspace.google.com/admin/users/name-guidelines-for-users-and-groups). An unsupported name or mailbox format requires an approved manual process; these validations do not establish the employee's legal identity, email ownership, authorization, or global account availability. They do not provide complete spreadsheet formula-injection protection for stored or exported records.

The Directory API methods propagate unsuccessful requests rather than returning an apparently complete result from a failed page sequence. The console combines local reservations with the results of successful directory lookups.

When a handled lookup fails, the console indicates incomplete verification. Proceeding with an unverified address requires explicit confirmation and an administrator name and reason. The application's later creation confirmation is separate.

These controls reduce accidental duplicate-address assumptions, but they are not a global transactional reservation:

- A directory may change between verification and actual account creation.
- Directory checks are scoped to the configured domain and returned address fields; they are not a complete assessment of all other domains or account policies.
- Local history can contain old or cancelled reservations.
- A typed approver name does not authenticate the approver.
- Not all authentication or transport exceptions are explicitly handled by the console. Unexpected failures must not be interpreted as successful verification.

Prefer resolving verification errors rather than overriding them. Any authorized override should be independently reviewed before actual account creation.

## 6. Group recommendation and approval safeguards

The local recommendation engine evaluates a reviewed group catalog without live membership changes. Policy classifications are advisory rules: an automatic classification is not automatic access, inherited groups are explanatory rather than direct membership instructions, and unknown or excluded groups must not become implicit access grants.

The approval workflow:

- Establishes a local review associated with a permanent onboarding ID and employee email.
- Reconstructs decisions from audit events and checks selected onboarding identity against the restored review.
- Requires a separate confirmation and administrator name to save a local decision.
- Requires a reason when revising a previously saved decision.
- Prevents decision changes while a review is Completed until an explicitly recorded reopening.
- Permits completion of a nonempty review only when its groups have final Approved or Rejected decisions.

These safeguards support the integrity of local decision records but do not authenticate the human operator, verify current group membership, or enforce remote access removal.

Catalog policy, live directory membership, and actual employee access must be reviewed independently before provisioning. Inherited relationships can change outside the application. Do not use the recommendation catalog as a definitive live entitlement inventory.

## 7. Audit integrity and failure recovery

### Implemented controls

The source writes structured JSON Lines events containing UTC timestamps, event types, employee email identifiers, and event details. The audit writer validates JSONL syntax and object structure, rejects duplicate JSON object keys and nonstandard numeric literals, preserves the previous bytes, and adds one event by synchronized temporary-file replacement. It refuses to append to a damaged snapshot. This is logical append-only behavior, not an append-only filesystem or immutable audit service. Selected workflows require a saved audit authorization or decision event before proceeding.

Creation auditing assigns the permanent onboarding ID before authorization and includes it in the success or attempted failure outcome. A failed checklist or history operation identifies its stage; a failed outcome audit does not imply rollback. Group decisions are written before their corresponding in-memory state is changed. Task-progress and overall status changes have prior audit authorization and correlated outcome events (a failure event is attempted if state persistence fails). Status changes require a nonblank administrator name and reason, match the selected stable identity and unchanged record snapshot, reject malformed history schemas and invalid transitions, and require all current required tasks before completion. Completed and Cancelled records must be reopened or reactivated before checklist edits. Approval restoration checks event structure, identity, and state transitions.

Group review reporting validates and replays a single local audit snapshot rather than editing it. Orphaned decision, completion, and reopening events, malformed identifiers or attribution, invalid counts, and decision metadata mismatches fail closed. Review writes revalidate the persisted state and its derived revision before appending; an in-memory draft cannot create orphaned decisions. The regular audit viewer and export functions read recorded events and summaries without intentionally altering the audit source file.

### Limitations

- Audit records are stored in application-level append-style local files, not a cryptographically tamper-evident or write-once audit service.
- Status audit details contain the typed administrator name, reason, old and new statuses, permanent onboarding ID, and a correlation ID. These are not authenticated identities or proof of organizational authority.
- A status or task authorization alone does not demonstrate persistence. A successful state write can precede an unsuccessful outcome audit, and even a recorded outcome does not independently verify actual provisioning or group review completion. Reconcile the history, task progress, and audit evidence before retrying.
- Checklist creation, history writes, progress updates, and audit appends are not one atomic transaction. An authorized operation may partially succeed.
- Group review restoration validates local event structures, attribution, creation metadata, and transitions, not proof that local files have never been altered. The revision is a derived event count, not a cryptographic signature or a concurrency lock. The application does not query live group membership or authenticate the typed administrator.
- Concurrent writer coordination, central authenticated operator identities, and automatic audit retention are not implemented. Each audit append reads and copies the previous log, requiring additional temporary disk space and work proportional to log size.

If an operation fails after authorization, stop and inspect the affected history, progress, checklist, and audit records before retrying. Do not overwrite or manually edit events to resolve a restoration error. Preserve the original evidence, use the organization's recovery procedure, and document the incident through the approved operational process.

## 8. Report and file-handling safeguards

The current metadata-only reporting dashboard recognizes timestamped CSV filenames directly in its configured reports directory. Its discovery implementation rejects a symbolic-link or Windows reparse-point reports directory, excludes such entries and nonregular files from its inventory, and does not open report contents. Detail lookup validates that the selected filename is a filename rather than a path.

These checks apply to report discovery and metadata lookup; they do not establish that all application file writers, parent directories, or unrelated storage paths have the same link and containment protections. Keep the operational directory controlled by authorized IT staff.

The group approval CSV export uses exclusive creation to avoid replacing an existing report and escapes certain leading formula characters in text cells. This is a targeted mitigation, not proof that every CSV producer or spreadsheet import workflow is protected.

Spreadsheet applications can interpret untrusted CSV fields as formulas, and some transformations can defeat escaping. Treat CSV records as data, inspect and import them safely according to the organization's spreadsheet policy, and do not enable unexpected active content. Validate formula-safety handling across all exported CSV formats before broader deployment. See [OWASP guidance on CSV injection](https://community.owasp.org/attacks/CSV_Injection).

Checklist filenames now use a fixed ASCII prefix and the full SHA-256 digest of the trimmed, nonblank permanent onboarding ID. Employee names, addresses, and raw ID characters do not become filename components. The creation workflow generates the ID once for both checklist and history; task regeneration uses the selected record's existing ID. This avoids ordinary name-based collisions, including repeat onboardings. The hash is not encryption or anonymization: checklist contents still contain employee information. Older name-based files are left in place. New creation refuses a checklist file already present for its ID, while deliberate regeneration can replace the selected record’s checklist.

The writer checks the output directory and destination using non-following metadata lookup, rejects detected symbolic links and Windows reparse points, and rejects existing nonregular or multiply hard-linked destination files. It writes UTF-8 through a uniquely named temporary file in the destination directory, flushes and synchronizes it, closes it, and replaces the destination only after the write succeeds. Failed writes attempt to remove the temporary file and do not truncate an existing checklist.

The history, task progress and audit stores have equivalent link-aware checks on the immediate parent and target, plus synchronized temporary-file replacement. History creation refuses duplicate or malformed columns, irregular rows and ambiguous existing IDs; legacy preparation and the new row are published together. Task progress validates all saved onboarding and task entries, not only the selected record; completion flags must be booleans, and present update timestamps must be offset-aware ISO dates. Existing entries without timestamps remain readable.

Keep the data and output directories and their ancestors controlled by authorized operators. Run only one application writer at a time. These checks are not race-free protection against concurrent directory substitution, do not preserve or manage custom filesystem ACLs, and do not guarantee durability after power loss (parent-directory synchronization is not implemented) or a transaction across checklist, history, progress, and audit records. Restrict permissions on the containing directories and review replacement-file permissions under organizational policy. The report export and application log writers require their own review.

## 9. Secure workstation and operational procedures

Before entering live records, confirm with the organization's security owner that the deployment meets its applicable access and handling requirements.

- Restrict application, credentials, and data access to authorized operators.
- Use managed workstations, approved endpoint protection, and current security updates.
- Keep working directories private and use approved encrypted storage and transfers.
- Do not run the application with unnecessary elevated operating-system permissions.
- Verify identity and task outcomes through the authorized systems before recording completion or group approval.
- Use fictional records in automated testing, documentation, and training.
- Use the [Backup and Recovery Guide](backup-recovery.md) to create a bounded, hash-verified snapshot of history, audit and task state with all writers stopped. Stage recovery only in a new isolated directory. The utility deliberately excludes credentials and all derived artifacts; preserve required historical reports, checklists, logs and secret material through separately authorized procedures.
- Protect backups as sensitive plaintext. The utility neither encrypts nor authenticates the manifest, enforces ACLs, schedules retention, or guarantees multi-store consistency. Independently review provenance and perform an authorized recovery exercise before live adoption.
- Follow the data owner's established retention and disposal schedules. Do not delete files simply to clear an operational error.

The application does not require operating-system administrator privileges for its normal local console and file operations when its storage is properly accessible.

## 10. Source control and CI security

Current ignore rules exclude the local credentials directory and common secret filenames, environment files (with example-file exceptions), employee data formats, logs, generated reports, coverage output, and virtual environments.

Before publishing any branch:

```powershell
git status --short
git diff --cached --name-status
git diff --cached --check
git ls-files -- credentials/ data/ output/ reports/ logs/
```

Review tracked paths for unexpected live artifacts. An intentionally tracked empty-directory placeholder may be acceptable; a secret or live employee record is not. These commands review filenames and basic diff quality, not secret contents or historical commits.

Review the entire source tree and relevant Git history for organizational sensitivity before external distribution. In particular, the current source contains organization-specific settings and a local group catalog. A public repository is not an appropriate place for internal access mappings, staff identifiers, or other details that the organization considers sensitive without authorization. Avoid replicating them in new documentation and consider externalizing or sanitizing configuration before distribution.

The merged CI workflow runs dependency checks, Ruff, and automated tests on Ubuntu and Windows using Python 3.12 and 3.13. The test step enforces a 99% combined statement and branch coverage threshold. The workflow requests read-only repository contents permission and disables checkout credential persistence. Its artifact upload targets only generated coverage XML and JSON reports.

These are engineering controls, not vulnerability scanning or a comprehensive supply-chain assessment. `pip check` verifies dependency consistency, not vulnerability absence. Review dependency updates in isolated pull requests and assess the organization's requirements for vulnerability scanning, dependency provenance, and action version pinning.

The standard test workflow does not need a live Workspace key. Do not introduce production credentials or employee records into CI or coverage artifacts. Restrict and review any additional workflows that need external access.

## 11. Incident response and responsible reporting

If credential exposure or suspected unauthorized access is discovered:

1. Stop the affected application workflow and notify the authorized security and Workspace administrators promptly.
2. Preserve relevant evidence and determine the affected credential, data, and access scope without unnecessarily copying or sharing sensitive content.
3. Have authorized administrators contain the exposure using the organization's incident procedure, including revocation or rotation of compromised credentials and review of delegation and affected access.
4. Review available service, directory, and local audit logs through approved processes.
5. Assess whether records, reports, or external copies require containment and whether notifications are required under organizational policy.
6. Restore operation only after authorization, corrective action, and verification of the intended read-only configuration.

If a credential is committed to Git, deleting it from the latest branch or adding an ignore rule does not remove the credential from previous revisions or external copies. Revoke or rotate the credential first and coordinate any required repository remediation with maintainers.

See [GitHub's guidance on removing sensitive repository data](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository) and [Google Cloud's guidance on key rotation](https://docs.cloud.google.com/iam/docs/key-rotation).

Report suspected vulnerabilities privately through the organization's approved security contact or incident channel. Do not attach credentials, real employee records, exploit demonstrations, or confidential logs to a public issue. A separate public vulnerability-reporting contact and disclosure policy should be established by the repository owner before external release.

## 12. Recommended security hardening roadmap

The [Security Hardening Assessment](security-assessment.md) records the implemented controls through the security checkpoint, local validation, remaining risks and pending cross-platform CI. The following are proposed further improvements, not existing features or a claim that any actual compromise has occurred.

| Priority | Improvement | Rationale |
| --- | --- | --- |
| High | Externalize and review organization-specific configuration and group catalog data. | Reduce unnecessary public disclosure and configuration inconsistency. |
| High | Extend remaining link-aware write protections to report exports and application log paths. | Reduce unintended file access and overwriting in remaining writers. |
| High | Reassess delegated authentication and implement an approved keyless alternative where feasible. | Reduce stored private-key exposure and clarify credential lifecycle. |
| High | Add authenticated operator identity and stronger authorization beyond typed attribution and local status rules. | Improve accountability and separation of duties. |
| High | Extend correlated audit outcomes and reconciliation to remaining workflows; evaluate tamper-evident storage. | Improve recovery and accountability across separate stores. |
| High | Introduce a durable transactional storage model or stronger coordinated local write and recovery controls. | Reduce partial-state incidents and concurrent-update risk. |
| Medium | Centralize configurable storage paths and date handling; define retention and backup integration. | Improve consistent deployment and operational recovery. |
| Medium | Validate formula-injection handling for all CSV exports and add dedicated security regression tests. | Reduce spreadsheet interpretation risk. |
| Medium | Add dependency vulnerability scanning, secret scanning, and verified software supply-chain controls. | Detect risks not covered by linting or unit tests. |
| Medium | Establish a dedicated fictional-data training mode and documented recovery exercises. | Keep experimentation and operational records separate. |

Review and prioritize these items with the organization's security and operational owners before wider deployment or external distribution. High automated test coverage is useful evidence of exercised behavior, but it does not resolve these design and operational limitations.

## 13. Deployment security acceptance checklist

- [ ] The organization's security and data owners have reviewed the use case and deployment boundary.
- [ ] Directory authorization is approved, read-only, and limited to required scopes.
- [ ] Credentials use an approved storage and lifecycle procedure and are excluded from source control.
- [ ] Live employee records and reports are protected at rest, in transfers, and in backups.
- [ ] Operators understand the limits of typed approver identities and local approval records.
- [ ] Local directory, audit, progress, and report procedures have been validated using fictional test data first.
- [ ] File-writing risks and other identified limitations have been assessed and remediated or explicitly accepted for the defined operating context.
- [ ] A backup and recovery exercise has been completed and reviewed.
- [ ] Dependencies, source publication, CI artifacts, and repository history have been reviewed for applicable security risks.
- [ ] A private reporting and incident-response channel is known to operators.

Use this document alongside the [Configuration Guide](configuration.md), [Installation Guide](installation.md), [User and Administrator Guide](user-guide.md), and [Testing and Coverage Assessment](testing-coverage.md).
