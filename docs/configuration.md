# Configuration Guide

This guide describes the configuration used by the current Shore IT Onboarding source tree. It is intended for authorized administrators and maintainers.

Start with the [Installation Guide](installation.md) and [application overview](../README.md). The configuration described here prepares local onboarding workflows and read-only directory verification. It does not enable automated account creation, group membership changes, or device enrollment.

## 1. Configuration model

The current implementation uses Python module constants, a local file path and an explicitly supplied delegated subject in the process environment. It does not provide a configuration wizard, a tenant selection interface, or a centralized configuration database.

| Configuration area | Source |
| --- | --- |
| General domain and onboarding defaults | `src/config.py` |
| Directory API credential path, validation, scopes and delegated-subject setting | `src/google_workspace.py`; `SHORE_GOOGLE_DELEGATED_ADMIN` process environment variable |
| Group domain, catalog, policy classification, and known parent relationships | `src/group_catalog.py` |
| Employee-to-group recommendation rules | `src/group_recommendations.py` |
| Console device and status selections | `src/console.py` |
| Checklist generation | `src/onboarding.py`, `src/checklist.py` |
| Local history, audit, progress, and report storage | `src/history.py`, `src/audit.py`, `src/task_progress.py`, `src/report_inventory.py` |
| Application logging | `src/main.py` |
| Dependency and testing configuration | `requirements.txt`, `requirements-dev.txt`, `pyproject.toml` |

An `.env.example` template is present. The directory integration uses the shared domain from `src/config.py`, a fixed project-relative credentials path, and the required `SHORE_GOOGLE_DELEGATED_ADMIN` process environment variable for the delegated subject. The template is not loaded automatically. Environment variables do not override the domain, credential path, token endpoint or scopes.

The values specific to a live organization, delegated-account identity, group catalog contents, and network details are intentionally not reproduced here. Review the authorized local configuration through your organization's change-management process.

## 2. Domain and identity settings

Review these identifiers before performing live directory lookups:

| Module | Identifier | Purpose |
| --- | --- | --- |
| `src/config.py` | `GOOGLE_DOMAIN` | Domain used by employee identity generation, console output, and history-related logic. |
| `src/google_workspace.py` | `GOOGLE_DOMAIN` | Domain passed to the Directory API list requests and used to filter returned addresses. |
| Process environment | `SHORE_GOOGLE_DELEGATED_ADMIN` | Explicitly approved Workspace mailbox for delegated calls; no hardcoded fallback. |
| `src/group_catalog.py` | `DOMAIN` | Domain appended to group identifiers in the local policy catalog. |

The directory adapter and group catalog import the domain from `src/config.py`. Changing that domain still requires authorized review of the organization-specific group catalog, assignment policies, and local data; this is not a multi-tenant configuration mechanism.

The username convention, implemented in `src/username.py`, normalizes names to ASCII alphanumeric characters and lower case, then tries:

1. First initial plus last name.
2. First initial plus middle initial plus last name, when a middle initial is available.
3. First initial plus last name with an increasing numeric suffix.

For example, the fictional employee Avery Morgan Lee might receive `alee`, `amlee`, or `alee1` depending on existing reservations. This is only an illustration of naming; it is not a real employee record.

The application's collision checks combine local history reservations, directory addresses found during the lookup, and the reserved usernames `abuse` and `postmaster`. Generated primary username candidates are limited to 64 ASCII alphanumeric characters. When necessary, the normalized name portion is shortened to retain the full numeric suffix. Review the [Google Workspace name guidelines](https://knowledge.workspace.google.com/admin/users/name-guidelines-for-users-and-groups). The checks are not a transactional reservation in Google Workspace and cannot guarantee future availability. The application does not provide an alternate manual username entry workflow for names that cannot be represented by its existing normalization convention.

## 3. Google Workspace read-only authentication

### 3.1 Authorization prerequisites

The integration uses a service account JSON key, server-to-server OAuth credentials, and domain-wide delegation. A designated Workspace user is specified as the delegated subject. A Google Cloud project containing the service account must have the Admin SDK API enabled; an authorized Workspace super administrator must approve the relevant scopes.

Request authorization through the organization's security and Workspace administration process. Google recommends narrower scopes and avoiding user-managed service account keys where practical. The current code specifically loads a JSON key file and does not implement a keyless authentication provider. If organizational policy prohibits such keys, stop and arrange an approved alternative implementation rather than bypassing policy.

Domain-wide delegation is sensitive: authorization is associated with the service account's client and scopes, not solely with the delegated subject configured in the application. A stolen key could be misused outside this program. The configured subject is therefore not, by itself, a security boundary.

Reference: [Google server-to-server OAuth and domain-wide delegation](https://developers.google.com/identity/protocols/oauth2/service-account#delegatingauthority) and [Google Cloud service account key guidance](https://docs.cloud.google.com/iam/docs/best-practices-for-managing-service-account-keys).

### 3.2 Configure the Google Cloud project

An authorized Cloud administrator should:

1. Select an approved project for this integration.
2. Enable the Admin SDK API in that project.
3. Identify or create a dedicated service account approved for the onboarding tool.
4. Obtain its numeric OAuth client ID for the Workspace administrator.
5. Arrange a JSON key only when the organization's security policy authorizes this authentication method.

Use a dedicated integration identity rather than an unrelated workload's service account. Do not grant broad Google Cloud IAM roles merely to fix a Workspace Directory API permission problem. Cloud project permissions, OAuth scope authorization, and the Workspace user's directory privileges are distinct.

See [Google service account setup](https://developers.google.com/identity/protocols/oauth2/service-account) and [Service account key management](https://docs.cloud.google.com/iam/docs/keys-create-delete).

### 3.3 Required OAuth scopes

The exact scope values in `src/google_workspace.py` are:

```text
https://www.googleapis.com/auth/admin.directory.user.readonly
https://www.googleapis.com/auth/admin.directory.group.readonly
```

| Scope suffix | Purpose |
| --- | --- |
| `admin.directory.user.readonly` | Read user records and user addresses or aliases. |
| `admin.directory.group.readonly` | Read group information and group addresses or aliases. |

The application requests these two scopes and uses only directory list operations. It does not request write access for accounts, groups, Chrome devices, email, or other Workspace services.

The group read-only scope itself has broader group-read capabilities than this application's address-only requests. Avoid treating the small response field list as a limit on what a credential could do outside the application.

For the authoritative scope definitions, see [Google Directory API scopes](https://developers.google.com/workspace/admin/directory/v1/guides/authorizing).

### 3.4 Authorize domain-wide delegation

Only the organization's authorized Workspace super administrator should make this configuration change. The general Admin console procedure is:

1. Open [Google Admin console](https://admin.google.com/) and navigate through **Security > Access and data control > API controls**.
2. Open **Manage Domain Wide Delegation**.
3. Choose **Add new** and enter the approved service account's numeric OAuth client ID, not its email address.
4. Supply only the two read-only scope URIs below, separated by a comma.

```text
https://www.googleapis.com/auth/admin.directory.user.readonly,https://www.googleapis.com/auth/admin.directory.group.readonly
```

5. Review the requested scopes and authorize according to internal approval procedures.
6. Configure the application's delegated subject to an approved Workspace account with the minimum directory-reading privileges needed for both list requests. In the same PowerShell session used to run the application, enter the approved mailbox:

```powershell
$env:SHORE_GOOGLE_DELEGATED_ADMIN = Read-Host "Authorized Workspace delegated account"
```

The process setting is required for real credential initialization and is read at lookup time. It must be a conventional mailbox in the configured Workspace domain; outer spaces and case are normalized. This replaces the former hardcoded delegated user. Do not enter a password, token or JSON key. Repeat the setting in new sessions unless an approved local deployment mechanism supplies it. Missing or invalid settings fail validation rather than selecting a default administrator.

Google documents that delegation changes can take up to 24 hours to propagate in some cases. If authorization has not taken effect, investigate the configuration and allow for propagation rather than granting additional scopes to work around an error.

Reference: [Google domain-wide authorization procedure](https://developers.google.com/identity/protocols/oauth2/service-account#delegatingauthority).

### 3.5 Store the credentials securely

The repository expects its key file at:

```text
credentials/shore-service-account.json
```

The effective path is anchored to the project root in `src/google_workspace.py` using `PROJECT_ROOT` and `CREDENTIALS_FILE`.

The application accepts a regular, singly linked UTF-8 service-account JSON key up to 64 KiB. Detected symbolic links, reparse points and multiply hard-linked files are refused, including a detected linked immediate credential directory. Duplicate object keys, malformed JSON, non-service-account credential types, missing required fields, unsupported key formats, alternate token endpoints and alternate API universes are refused. The allowed token endpoint is `https://oauth2.googleapis.com/token` and the supported universe is `googleapis.com` (the default when omitted). Selected validated fields are passed to the Google authentication library from the same snapshot. Key parsing and signing remain the SDK's responsibility. If a previously issued key does not meet this policy, have the authorized administrator review it; do not edit its token endpoint or bypass the checks.

Local validation does not prove key provenance, revocation status, delegated privileges or domain-wide authorization. The installation and credential directory must be under authorized operator control; these checks do not validate filesystem ACLs or defend against concurrent path substitution.

Do not put private key text into source files, environment templates, tickets, screenshots, logs, or chat messages. Restrict access to the credential directory and obtain the key through an approved secret-delivery procedure. Review authorized keys and rotate or revoke them through the organization's security process. Never weaken organizational key-creation restrictions to satisfy the current application's requirements.

From the project root, verify the expected file exists without displaying any contents:

```powershell
Test-Path -LiteralPath .\credentials\shore-service-account.json -PathType Leaf
git check-ignore -v -- credentials/shore-service-account.json
```

Check that the actual credentials are not already tracked:

```powershell
git ls-files -- credentials/
```

The application key should not appear as a tracked file. If a key is found in source control, stop and follow the organization's credential exposure response procedure; merely deleting or ignoring a file is not sufficient.

## 4. Validate directory configuration

After authorized configuration, activate the project's virtual environment and run the offline credential check:

```powershell
python -m src.google_workspace --validate-config
```

A successful result validates local configuration and SDK key parsing without building a Directory API service or contacting Google. It does not prove live authorization. Only when authorized, run the separate live read-only diagnostic:

```powershell
python -m src.google_workspace
```

A successful live run reports the read-only access mode, configured domain, counts of reserved user and group addresses, and the combined number of unique reserved addresses. Neither diagnostic displays the delegated account, service-account identity, key contents, access tokens or raw credential/API error messages. Do not publish diagnostic output containing environment metadata.

Internally, the directory module:

- Builds an Admin SDK Directory API client using delegated credentials.
- Lists users and groups in the configured domain, following all returned pages.
- Requests primary addresses and editable or non-editable aliases.
- Normalizes those addresses and retains only local parts belonging to the configured domain.
- Propagates lookup failures, malformed response structures, invalid pagination tokens and repeated page tokens rather than treating an incomplete page sequence as a verified directory.

The diagnostic handles expected file, configuration, authentication, transport and HTTP errors with an unsuccessful exit code and sanitized feedback. Unexpected programming or library errors can still surface. Do not enable sensitive SDK debug logging; treat any unsuccessful run as unverified.

### Incomplete verification during onboarding

If one or both lookups fail in the console's handled error paths, local reservations and any successful lookup remain available, but the username is marked unverified. Proceeding requires an explicit override and a recorded approver name and reason.

Do not routinely use overrides as a substitute for live verification. Prefer resolving the configuration issue, then retrying onboarding. Successful verification is also a point-in-time check; the actual account must still be created separately by an authorized operator.

## 5. Device management and task policy

The `DEVICE_MANAGEMENT` mapping in `src/config.py` determines the text of device-management tasks. A mapping to `Manual` produces manual configuration tasks. A named platform produces enrollment or configuration instructions for that platform. A missing or `None` mapping produces a manual-review task.

The application itself does not connect to device-management systems or issue enrollment commands.

Review the complete mapping against the organization's current policies. Do not assume every offered device has a configured management platform.

Supported console selections are Chromebook, Windows laptop, MacBook, iPhone, iPad, Android, and None. The console maintains its own numbered `DEVICE_OPTIONS` mapping. If supported devices change, reconcile it with the configuration module's device list, the management mapping, and task generation tests.

Other onboarding policy constants include:

| Setting | Role |
| --- | --- |
| `STAFF_WIFI_SSID` | Inserts the configured network name into a checklist task. |
| `STANDARD_SOFTWARE` | Creates a software configuration task for each listed application. |
| `SECURITY_REQUIREMENTS` | Adds the configured security checklist tasks. |
| `NEEDS_REVIEW` | Declares review-related flags in the configuration module. Current task generation defines the group, SIS, and telephone review tasks directly; changing these flags alone does not toggle those tasks. |

Additional checklist text, including printing, verification, and handoff requirements, is defined directly in `src/onboarding.py`. The software and security tasks describe work for staff; marking a task complete is not an API-backed attestation that the work was performed.

Changing category names or task descriptions can alter deterministic task IDs used for saved progress. Assess the effect on existing onboarding records and validate migration or recovery before deploying task-policy changes.

## 6. Google Workspace group policies

The group recommendation engine is offline and uses a reviewed catalog in `src/group_catalog.py`. The catalog maps known group identifiers to names, policies, and documented parent relationships. The actual group membership state is not queried by this engine.

The policy types in the current implementation are:

| Policy | Meaning |
| --- | --- |
| `automatic` | Eligible to be suggested by matching local rules. This is not automatic membership assignment. |
| `it_approval` | Requires an IT approval decision. |
| `manual_review` | Requires human review; the conservative default for unknown or unclassified groups. |
| `inherited` | Describes a known parent relationship for explanation; not a direct membership instruction. |
| `excluded` | Excluded from recommendation by the catalog policy. |

Recommendation rules in `src/group_recommendations.py` use employee department, job title, location, and primary or additional programs. Rule matching is not proof that a user needs access, and unknown or excluded groups are not automatically suggested.

Maintain the catalog and its parent relationships through an approved review process. Confirm program mappings, role eligibility, current group addresses, and the meaning of nested groups. Do not publish sensitive group inventories or grant access just because a recommendation is marked automatic.

Group reviews are maintained locally through the approval workflow and reconstructed from stored audit events. Historical reviews should retain their original meaning even when the catalog changes. Do not edit audit records to retrofit a new policy.

## 7. Local paths and date handling

Except for the credentials path, the default operational storage is relative to the application's working directory. Always launch from the intended repository root.

| File or directory | Defined in |
| --- | --- |
| `data/onboarding_history.csv` | `src/history.py` |
| `data/onboarding_audit.jsonl` | `src/audit.py` |
| `data/task_progress.json` | `src/task_progress.py` |
| `output/` | `src/checklist.py` |
| `reports/` | Console report export and `src/report_inventory.py` |
| `logs/app.log` | `src/main.py` |

There is no supported single global data-directory setting in this revision. Some functions accept a path for testing or reporting; changing a single constant is not a complete relocation strategy. If operational storage must move, plan a consistent configuration change, protect the records, and test it without live data first.

Start dates are calendar dates. The current implementation uses UTC timestamps for audit and history events, while overdue alerts use the local system date by default. The upcoming-hires history function uses the UTC date by default. Check date-sensitive dashboard behavior around midnight if these definitions differ in the operator's time zone.

The default overdue alert window in the alert builder is seven days. Incomplete work is classified Critical at seven or more days overdue, High for one to six days overdue, Medium on the start date, and Low for upcoming work within the selected window. These are current source-defined defaults, not a central configuration file.

## 8. Configuration change validation

Before applying a policy or configuration change:

1. Identify the relevant source modules and review the proposed change with the policy owner.
2. Verify backups of local data. Avoid live onboarding records for development testing.
3. Use a dedicated feature branch; do not commit private operational values.
4. Run the targeted tests appropriate to the change, then the entire regression and coverage suite.
5. Perform authorized read-only directory diagnostics only when the intended live integration has changed.
6. Review potential effects on existing usernames, group reviews, and task progress.

With development dependencies installed, the following checks are available:

```powershell
python -m pytest -q tests/test_google_workspace.py tests/test_google_workspace_security.py
python -m pytest -q tests/test_group_recommendations.py tests/test_group_policy_reporting_integrity.py
python -m pytest -q tests/test_onboarding.py tests/test_checklist.py
python -m ruff check .
python -m pytest -q -ra -W error --cov=src --cov-branch --cov-fail-under=99 --cov-report=term-missing
```

Tests use isolated fixtures and mocked external access for normal automated validation. The 99% coverage gate does not guarantee that a real organizational configuration is correct.

## 9. Configuration acceptance checklist

- [ ] Domain settings are consistent across identity, directory, and group modules.
- [ ] Dedicated integration identity and credential mechanism are approved.
- [ ] The Admin SDK API is enabled and delegation includes only the required scopes.
- [ ] The delegated subject is explicitly supplied through the process environment and has appropriate directory-reading access.
- [ ] The offline configuration diagnostic passes before any separately authorized live test.
- [ ] The credential file is readable by the authorized operator and excluded from Git.
- [ ] Directory diagnostics verify both users and groups successfully.
- [ ] Device mappings, checklist requirements, and group policy catalog are reviewed.
- [ ] Local records are protected and backups are verified.
- [ ] Tests and linting pass following any code-based configuration change.

Configuration documentation describes the implementation as of the production readiness baseline. It does not certify the current settings of any live Google Workspace tenant.
