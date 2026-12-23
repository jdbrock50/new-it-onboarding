# Application Architecture

This document describes the implemented architecture of Shore IT Onboarding at the production readiness baseline: merge commit `a2f5615` on December 21, 2026. It is intended for developers, technical reviewers, and maintainers.

See the [README](../README.md), [User and Administrator Guide](user-guide.md), and [Security and Privacy Guide](security.md) for operational instructions and security boundaries. The modernization suggestions in this document are not implemented features.

## 1. Architecture at a glance

The application is a local, synchronous Python command-line program. It uses ordinary Python modules, dataclasses, filesystem-backed data formats, and a Google Directory API client. There is no separate web server, database server, message queue, background worker, or scheduled monitoring service.

The main console currently performs presentation, user-input validation, workflow orchestration, and some error handling. Supporting modules separate domain rules, persistence, directory access, and reporting. These are logical responsibilities, not separately deployed services.

```mermaid
flowchart TD
    Operator["Authorized IT operator"] --> Main["main.py: logging and entry point"]
    Main --> Console["console.py: menu and workflow orchestration"]
    Console --> Identity["Employee identity and username resolution"]
    Console --> Tasks["Checklist generation and progress"]
    Console --> Groups["Group recommendations and approval reviews"]
    Console --> AuditReporting["Audit, exports and reporting"]
    Identity --> Directory["google_workspace.py"]
    Directory --> Workspace["Google Workspace Directory API (read-only)"]
    Identity --> History["Onboarding history CSV"]
    Tasks --> Progress["Task progress JSON"]
    Tasks --> Checklist["Generated text checklists"]
    Groups --> Catalog["Local group catalog and policy"]
    Groups --> Audit["Structured audit JSON Lines"]
    AuditReporting --> Audit
    AuditReporting --> Reports["Generated CSV reports"]
    Main --> AppLog["Application log"]
```

The diagram shows major runtime relationships and storage destinations; some connections represent coordinated workflow operations rather than direct imports. The application never provisions users, assigns groups, enrolls devices, or modifies Google Workspace via API.

## 2. Source module inventory

The active source package contains 27 Python files, including its package initializer.

| Module | Primary responsibility |
| --- | --- |
| `src/__init__.py` | Package initializer; currently contains no executable application statements. |
| `src/main.py` | Creates the log directory, configures logging, and starts or exits the console. |
| `src/console.py` | Main menu, input collection, employee workflows, confirmations, task progress, auditing, and group review orchestration. |
| `src/config.py` | Domain and organization-specific onboarding defaults and policy constants. |
| `src/employee.py` | Employee dataclass, full name, proposed identity, combined program information, and new-employee validation. |
| `src/input_validation.py` | Single-line text and length policy, mailbox syntax, exact calendar date parsing, and additional program validation. |
| `src/username.py` | Name normalization, username generation, and collision resolution. |
| `src/google_workspace.py` | Delegated read-only Directory API client, user and group address discovery, and connection diagnostics. |
| `src/history.py` | Validated CSV history snapshots, atomic creation and migration, UUID assignment, reserved usernames, status updates, and history queries. |
| `src/local_storage.py` | Shared non-following file checks, duplicate-key JSON decoding, synchronized temporary-file writes, and replacement for local data stores. |
| `src/backup_recovery.py` | Offline verified snapshots of the three authoritative data stores and isolated recovery staging. |
| `src/onboarding.py` | Onboarding task dataclass and policy-driven task generation. |
| `src/checklist.py` | Record-specific UTF-8 checklist generation with hashed onboarding IDs and link-aware temporary-file replacement. |
| `src/task_progress.py` | Deterministic task IDs, stored completion state, atomic JSON replacement, and progress calculations. |
| `src/progress_dashboard.py` | Reconstructs tasks from history and summarizes saved completion states. |
| `src/overdue_alerts.py` | Date-based classification, prioritization, filtering, and sorting of incomplete work. |
| `src/audit.py` | Structured UTC-timestamped JSON Lines snapshots and byte-preserving logical append by atomic replacement. |
| `src/audit_filters.py` | Case-insensitive email and event-type search, and inclusive date-range filtering. |
| `src/audit_summary.py` | Aggregate statistics from audit events. |
| `src/audit_export.py` | CSV exports of audit events and summaries. |
| `src/group_catalog.py` | Local catalog of known group identifiers, policy classifications, and parent relationships. |
| `src/group_recommendations.py` | Offline recommendation rules based on the employee's title, department, programs, and location. |
| `src/group_approval.py` | Approval review models, recorded decisions, event replay, completion, and reopening. |
| `src/group_approval_reporting.py` | Reconstructed review summaries, aggregate decision reporting, and group approval CSV export. |
| `src/report_inventory.py` | Discovers supported local report files and their metadata with file-type and link checks. |
| `src/reporting_dashboard.py` | Report metadata aggregation, filtering, detail lookup, and recent-report selection. |
| `src/console_reporting_dashboard.py` | Interactive read-only reporting submenu around the reporting services. |

### Component dependency direction

The console is the application composition and coordination point. It imports domain rules, persistence helpers, and reporting operations. Supporting modules generally do not depend on the console.

```mermaid
flowchart LR
    Main["main"] --> Console["console"]
    Console --> Employee["employee"]
    Console --> History["history"]
    Console --> Workspace["google_workspace"]
    Console --> Tasks["onboarding / checklist"]
    Console --> Progress["task_progress"]
    Console --> Dash["progress_dashboard / overdue_alerts"]
    Console --> Approvals["group_approval"]
    Console --> Audit["audit / audit_filters / audit_summary / audit_export"]
    Console --> Reviews["group_approval_reporting"]
    Console --> ReportUI["console_reporting_dashboard"]
    Employee --> Username["username"]
    Employee --> Config["config"]
    History --> Employee
    History --> Config
    Tasks --> Employee
    Tasks --> Config
    Progress --> Tasks
    Dash --> Employee
    Dash --> Progress
    Dash --> Tasks
    Approvals --> Rec["group_recommendations"]
    Console --> Rec
    Approvals --> Catalog["group_catalog"]
    Rec --> Catalog
    Rec --> Employee
    Approvals --> Audit
    Reviews --> Approvals
    Reviews --> Audit
    ReportUI --> Reporting["reporting_dashboard"]
    ReportUI --> Inventory["report_inventory"]
    Reporting --> Inventory
```

The grouped nodes simplify the graph and omit some internal imports. For example, `checklist.py` consumes employee and task objects, while `onboarding.py` imports policy configuration. The catalog and recommendation engine are distinct from live directory verification; they do not obtain or update live group membership.

## 3. Core models and identity

| Model or identifier | Role |
| --- | --- |
| `Employee` | Dataclass representing employee data, proposed identity, and device/program requirements. |
| `OnboardingTask` | Dataclass holding a task category, description, required flag, and completion flag. |
| `onboarding_id` | UUID identifying an onboarding history record; used to distinguish repeat onboardings and employee namesakes. |
| Task ID | Deterministic hash-derived identifier based on the task category and description. |
| Resolved username | Candidate local part chosen after checking existing reservations. It is not the onboarding record's primary key. |
| `GroupDefinition` | Immutable local group metadata, policy, and configured parent relationships. |
| `GroupRecommendation` / `GroupRecommendationResult` | Catalog-backed recommendation items and their accompanying review notes. |
| `GroupApproval` / `GroupApprovalReview` | Actionable local group decisions and the review associated with a specific onboarding ID. |
| `GroupReviewSummary` / `GroupApprovalReport` | Immutable reconstructed review summary and aggregate reporting model. |
| `ReportFile` / `ReportSummary` | Local report metadata and aggregated inventory statistics. |

Username generation normalizes name input to ASCII alphanumeric components, choosing the first available base username, middle-initial alternative, or numeric suffix. Candidate length is bounded to 64 characters, shortening the name portion when necessary. Identity resolution uses the configured domain and normalized reserved addresses, including two reserved Workspace usernames. History reservations remain relevant even when the associated onboarding is cancelled. New employee data is validated before directory lookup and again at the history creation boundary; existing history reconstruction and row-reading behavior remain separate.

The history module supplies UUIDs when creating new records. Creation prepares legacy columns and missing IDs in memory, rejects ambiguous existing IDs, and publishes the migrated snapshot and new record in one replacement. A separate explicit schema-upgrade helper retains the legacy duplicate-ID repair behavior; use it only during controlled maintenance after backing up dependent records. The console's history and task operations rely on those IDs being present and unique. A history row's displayed index is only a selection in the current list.

A task ID is derived from a SHA-256 digest of serialized task category and description, truncated to 24 hexadecimal characters. Progress is stored by onboarding ID and task ID. Changing task text or categories can therefore affect how existing completion states map to regenerated tasks.

## 4. Onboarding creation and username verification

The main console coordinates the creation sequence.

```mermaid
flowchart TD
    A["Collect employee details"] --> B["Load locally reserved usernames"]
    B --> U["Try read-only user directory lookup"]
    U --> G["Try read-only group directory lookup"]
    G --> R["Resolve candidate using successful lookups and local reservations"]
    R --> V["Write verification audit event"]
    V --> VOK{"Audit write successful?"}
    VOK -->|No| Stop["Stop and review the error"]
    VOK -->|Yes| Summary["Display onboarding and recommendation summary"]
    Summary --> Q{"Both directories verified?"}
    Q -->|Yes| F{"Final creation confirmed?"}
    Q -->|No| O{"Explicit unverified-email override?"}
    O -->|No| Cancel["Audit cancellation and stop"]
    O -->|Yes| Reason["Record approver name, reason and override event"]
    Reason --> F
    F -->|No| Cancel
    F -->|Yes| Auth["Assign onboarding ID and persist authorization event"]
    Auth --> AOK{"Audit write successful?"}
    AOK -->|No| Stop
    AOK -->|Yes| Task["Generate tasks and write checklist for that ID"]
    Task --> Hist["Save onboarding history with UUID"]
    Hist --> Done["Append onboarding-created event"]
    Done --> DOK{"Final audit append successful?"}
    DOK -->|Yes| Success["Report local creation success"]
    DOK -->|No| Partial["Warn that local records may already exist"]
```

The simplified success and handled-failure flow omits some exception branches. Required audit failures can also interrupt cancellation and override recording. Checklist creation and history persistence are separate filesystem operations that may raise errors.

### Directory API adapter

The adapter imports the shared domain and obtains an explicitly authorized same-domain delegated subject from the process environment. It validates a bounded, link-checked service-account JSON snapshot, restricts the token endpoint and supported universe, and passes only selected fields to the Google authentication library with the exact read-only scopes. Offline configuration validation stops after credential construction; live requests separately build a Directory API service. User and group lookups share response-shape and page-token validation, including repeated-token detection, and handle aliases in addition to primary addresses.

The two lookup functions return normalized local-part sets. A failed or malformed page raises rather than returning a partial set as a successful result. The console independently handles expected authentication, transport, API and configuration lookup errors, keeps any separately successful directory results, and marks the overall verification incomplete. Other unhandled exceptions can interrupt the workflow.

The configured scopes, key file, and delegated subject are reviewed in the [Configuration Guide](configuration.md). No account or group membership write method is part of this workflow.

### Transaction boundaries

The create path assigns a permanent onboarding UUID before audit authorization, then generates tasks and a checklist, persists the history row with that UUID, and records a correlated success event. If task generation, checklist writing, or history persistence fails after authorization, the console attempts a correlated `onboarding_creation_failed` event identifying the failed stage and prints the ID for reconciliation. If the success audit fails, the existing data is preserved and the operator is warned. These operations are not a single transaction; inspect persisted state before retrying.

## 5. Local persistence design

| Store | Format | Purpose and write behavior |
| --- | --- | --- |
| `data/onboarding_history.csv` | CSV | Employee information, onboarding IDs, timestamps, and status. New records, status updates and schema migration publish a complete CSV through a synchronized same-directory temporary file followed by replacement. |
| `data/onboarding_audit.jsonl` | JSON Lines | Structured events with UTC timestamps, event type, employee email, and event details. Each logical append validates the previous JSONL snapshot, preserves its bytes, adds the new line, and synchronizes and replaces the entire file. |
| `data/task_progress.json` | JSON | Per-onboarding task completion state and latest update timestamps. Validates all nested saved task states before reading or writing, then synchronizes and replaces a complete JSON snapshot. |
| `output/` | UTF-8 text checklist files; local coverage artifacts | Human-readable checklists regenerated from the employee model and saved task state. The filename is derived from the SHA-256 digest of the trimmed onboarding ID; regeneration uses the same ID. Initial creation refuses an already-existing record-specific checklist; regeneration may replace it. Legacy name-based files remain unchanged. |
| `reports/` | Timestamped CSV files | Audit-event, audit-summary, and group-approval report exports. The group approval exporter uses exclusive file creation. |
| `logs/app.log` | Text log | Startup, shutdown, and application logging using Python logging handlers. |
| `credentials/` | Service account JSON file | Locally configured authentication material, excluded from normal version control. |

Operational paths are normally relative to the working directory. The Directory API key path is computed from the source tree's project root. The current design does not provide a single centralized storage-root configuration option.

The following is an illustrative task-progress structure with fictional identifiers only. The stored boolean reflects the recorded local task status, not a live remote provisioning result.

```json
{
  "00000000-0000-4000-8000-000000000001": {
    "tasks": {
      "0123456789abcdef01234567": {
        "completed": true,
        "updated_at": "2030-01-01T12:00:00+00:00"
      }
    }
  }
}
```

History, task progress and audit use the shared local storage helper to reject detected links, reparse points, nonregular destinations, and multiply hard-linked files. A complete temporary snapshot is flushed, synchronized and closed before replacement; the separate checklist writer also synchronizes its temporary file. Malformed CSV structure, duplicate JSON keys and invalid nested completion states block relevant reads and writes instead of being silently discarded. Audit append reads and copies the full existing log, so its cost grows with the log; this design is for modest, single-operator local files. No parent-directory synchronization, preservation of custom file ACLs, concurrency lock, or multi-store transaction is guaranteed. The configured storage roots and their ancestors must remain trusted. See the [Security and Privacy Guide](security.md) for operational safeguards and recovery considerations.

The separate `backup_recovery.py` command-line module copies only the three named authoritative stores into an exclusively created external directory, writes a versioned manifest with size and SHA-256 metadata last, and verifies the exact inventory and bytes. Recovery stages a verified snapshot in a new directory, preserving its manifest; it does not replace live files. This is an offline operation with bounded in-memory reads, not a transactional storage engine, cryptographically authenticated backup or encrypted repository. See the [Backup and Recovery Guide](backup-recovery.md).

## 6. Task generation and dashboards

The task generator creates account, device, network, printing, software, security, review, final-verification, and handoff tasks from current policy and employee device requirements. It uses the resolved email if supplied. Device-specific management instructions come from the configured mapping.

The console and progress dashboard reconstruct employee information from history, generate tasks, and apply completion states. The dashboard is a read-only calculation, not a stored materialized report. Its current employee reconstruction is a separate mapping from the console and does not populate department or additional programs. Those fields currently do not determine the task list, but future changes to the task generator should account for the duplicated reconstruction logic.

```mermaid
flowchart TD
    H["Onboarding history CSV"] --> E["Reconstruct Employee"]
    C["Current task policy"] --> T["Generate onboarding tasks"]
    E --> T
    T --> P["Apply progress by onboarding ID and task ID"]
    S["Task progress JSON"] --> P
    P --> D["Progress dashboard counts"]
    D --> A["Overdue alert calculation"]
    Date["Start date and reference date"] --> A
    A --> Filter["Filter, prioritize and sort alerts"]
    P --> UI["Checklist manager"]
    UI --> Approve["Confirm change and persist audit authorization"]
    Approve --> Save["Save task completion state"]
    Save --> S
    Save --> Text["Regenerate text checklist"]
```

In the actual alert workflow, program and location filters are applied to history records before task reconstruction, while priority filtering and sorting occur after classification. The diagram compresses the read-only dashboard and the explicit checklist write workflow to show their shared data dependencies.

Status and task completion are separate persisted fields, with an enforced lifecycle. Pending can move to In Progress or Cancelled; In Progress can move to Completed or Cancelled; Completed can reopen to In Progress; Cancelled can reactivate to Pending. No other transition is supported. Tasks cannot be changed through the checklist menu on a terminal record.

The status backend independently verifies the selected ID and unchanged snapshot against the current CSV schema, validates the transition and attribution, and checks persisted progress against current required tasks before completion. It records authorization, replaces history, and records the correlated outcome. Task toggles likewise record authorization and an outcome. Failure to append an outcome after a state write is explicitly reported; this is not a cross-file transaction. Updating a task does not automatically mark status Completed, and the completion gate does not independently validate group-review completion or live provisioning.

The overdue-alert function uses the local date and a default seven-day upcoming window. It excludes cancelled records and completed or empty checklists; invalid rows are surfaced as errors. The separate upcoming-hires history query uses the UTC date. This difference should be reviewed in future date-handling changes.

## 7. Group recommendation and approval architecture

Recommendation rules evaluate employee information against the local group catalog. The catalog uses five policy classifications: automatic, IT approval, manual review, inherited, and excluded. Unknown groups default to manual review for policy lookup; unknown or excluded recommendations are not supplied as automatic access grants.

The resulting eligible recommendations become local approval records. Inherited and excluded groups are not direct actionable review entries. The creation event captures a snapshot of group identities and policy information, so an existing review's decision list is reconstructed from its recorded history rather than recomputed from a changed catalog.

```mermaid
stateDiagram-v2
    [*] --> InProgress: Create audited local review
    InProgress --> InProgress: Save or revise local group decision
    InProgress --> Completed: Nonempty review with all final decisions and confirmation
    Completed --> InProgress: Authorized reopen with reason
```

Each actionable group begins as Not Reviewed. Approve, Reject, or Defer can be recorded; changes to existing decisions require a reason, and a repeat of the same decision is rejected. A Deferred or Not Reviewed item is unresolved and prevents review completion. A completed review must reopen before decisions change.

### Event-backed review lifecycle

```mermaid
flowchart LR
    Catalog["Local group catalog"] --> Recs["Recommendation engine"]
    Employee["Employee model"] --> Recs
    Recs --> Create["Create local review snapshot"]
    Create --> Audit["Audit JSON Lines"]
    Audit --> Restore["Validate and replay review events"]
    Restore --> Review["Current local review state"]
    Review --> Decision["Explicit decision, completion or reopening"]
    Decision --> Audit
    Review --> Summary["Review summary and CSV export"]
```

The review service uses the permanent onboarding ID and normalized employee email, validates attribution and actionable recommendation metadata, and appends events before updating the in-memory decision model. Creation, decision, completion, and reopening events are replayed in stored order. The validator rejects orphaned or unsupported lifecycle events, noncanonical identifiers, incorrect group metadata, invalid counts, and inconsistent transitions. The console also rejects ambiguous history IDs and missing or mismatched restored employee identities before displaying decisions.

Each restored review includes a revision derived from its event count and the number of reopenings. Before a mutation, the service restores the persisted review and compares the selected snapshot, including revision and group state. Drafts created with the in-memory constructor must first be started through the audited creation service. Reporting derives all review summaries and reopening counts from a single validated snapshot. There is no new persisted event schema and no concurrent writer lock.

Example audit event types include `group_review_created`, `group_decision_recorded`, `group_decision_changed`, `group_review_completed`, and `group_review_reopened`.

This is an event-backed local review subsystem, not an immutable distributed event store nor an access-enforcement engine. The rest of the application also uses mutable CSV and JSON state. Audit file protection and reconciliation remain operational responsibilities.

## 8. Audit and reporting architecture

The reporting functions have separate responsibilities:

- `audit_filters.py` filters loaded audit events by email, type, and inclusive dates.
- `audit_summary.py` aggregates recorded event counts and verification and onboarding outcomes.
- `audit_export.py` writes audit-event and summary CSV reports.
- `group_approval_reporting.py` uses the review reconstruction service to produce local review summaries and aggregate counts.
- `report_inventory.py` discovers report metadata without opening contents.
- `reporting_dashboard.py` provides metadata summary, filtering, detail and recent-report functions.
- `console_reporting_dashboard.py` presents the interactive read-only metadata submenu.

```mermaid
flowchart TD
    Audit["Structured audit events"] --> Filter["Audit filters and summary"]
    Audit --> Replay["Restore local group reviews"]
    Filter --> Screen["Console audit views"]
    Filter --> Export["Audit CSV exporters"]
    Replay --> GroupReport["Group review summaries"]
    GroupReport --> Screen
    GroupReport --> GroupExport["Group approval CSV exporter"]
    Export --> ReportDir["Reports directory"]
    GroupExport --> ReportDir
    ReportDir --> Inventory["Discover recognized regular files"]
    Inventory --> Metadata["Metadata aggregation and filters"]
    Metadata --> Dashboard["Read-only reporting submenu"]
```

Metadata discovery requires recognized filenames and regular files directly inside the reports directory. The directory and entries are checked for symbolic links and Windows reparse points. Detail lookup checks the filename and returns existing metadata rather than opening file contents. Reports are sorted by the generation timestamp encoded in the filename, rather than by the filesystem's last modification time.

This inventory is not a content analysis system and does not validate all generated data. See the security guide for the limits of file and CSV handling.

## 9. Testing and CI architecture

The repository uses pytest for automated testing, Ruff for linting, and pytest-cov/coverage.py for statement and branch coverage. Runtime requirements and development requirements are separated, with the latter including the former.

The merged GitHub Actions workflow runs on pushes to main, pull requests targeting main, and manual dispatch.

```mermaid
flowchart TD
    Event["GitHub Actions workflow event"] --> Matrix["Ubuntu and Windows x Python 3.12 and 3.13"]
    Matrix --> Setup["Checkout, set up Python, install dependencies"]
    Setup --> Check["pip check and Ruff"]
    Check --> Tests["pytest with warnings as errors and branch coverage"]
    Tests --> Gate{"Tests pass and combined coverage at least 99 percent?"}
    Gate -->|Yes| Pass["Required CI job passes"]
    Gate -->|No| Fail["Required CI job fails"]
    Tests --> Reports["XML and JSON coverage reports"]
    Reports --> Upload["Upload coverage artifacts when available"]
```

The artifact step is configured to run after test execution on success or failure, provided the workflow is not cancelled. Reports are named per matrix environment and retained for 14 days. They are not tracked project files.

The validated local baseline at the merge of pull request #21 comprised 893 passing tests, two local platform-dependent symbolic-link skips, 225 passing subtests, 100% statement coverage, 99.48% branch coverage, and 99.88% combined coverage. The four matrix jobs passed after a Windows path-identity test correction. The 99% gate is combined statement and branch coverage, not separate 99% thresholds for both.

See the [Testing and Coverage Assessment](testing-coverage.md) for checkpoint metrics and reproduction instructions. Automated tests exercise isolated records and mock live directory access; their coverage is not a security guarantee or validation of a particular tenant configuration.

## 10. Architectural limitations and modernization roadmap

| Current architecture | Proposed direction |
| --- | --- |
| Module constants duplicated across identity, directory, and group configuration | Central typed configuration model with validation and approved external settings. |
| Large console module coordinates input, presentation, and persistence | Introduce smaller workflow/controller functions and clearly defined service boundaries. |
| Separate employee reconstruction and record-specific checklist naming | Share validated employee mapping and extend remaining file safeguards to report exports and logs. |
| Mutable CSV history, JSON task progress, and appended audit events | Evaluate transactional persistence, schema migrations, recoverable cross-record updates, and concurrency controls. |
| Recorded administrator names rather than authenticated operator identities | Add verified operator attribution, authorization, and decision accountability. |
| Separate overall status, checklist completion, and group review status | Evaluate additional organization-approved completion criteria and authenticated authorization beyond the implemented local lifecycle. |
| Audit records are local and not tamper-evident | Evaluate protected audit storage, durable outcomes, reconciliation, and retention procedures. |
| Local calendar date and UTC date defaults in different functions | Adopt an explicit time-reference policy and test boundary conditions. |
| Static group recommendation catalog | Establish approved, versioned policy data maintenance with validation and historical review compatibility. |
| Stored service-account key and explicitly configured local subject | Assess an approved keyless authentication redesign and managed secret delivery. |
| Tests primarily execute against isolated local fixtures | Add a dedicated training mode, controlled integration testing, backup/recovery exercises, and deployment acceptance checks. |

These changes should be planned as separate development milestones with explicit migration and compatibility analysis. The security priorities in the [Security and Privacy Guide](security.md) should be considered before broad deployment.

## 11. Maintainer change checklist

- Identify the affected domain component, configuration, storage format, and dependent console operation.
- Preserve existing onboarding IDs and review-event semantics when modifying history or approval logic.
- Assess whether task-identity changes affect recorded completion state.
- Explicitly distinguish validation, authorization, persistence, and actual external provisioning.
- Extend targeted normal-path and failure-path tests, then execute the full regression suite and coverage gate.
- Review new file paths, report output, and audit events for sensitive information.
- Update documentation and record migration or recovery requirements before a release.

The diagrams use Mermaid fenced blocks supported by GitHub Markdown; see [GitHub diagram formatting](https://docs.github.com/en/get-started/writing-on-github/working-with-advanced-formatting/creating-diagrams). The text descriptions remain authoritative if a diagram is unavailable in a local Markdown viewer.
