# Security Hardening Assessment

- **Project:** Shore IT Onboarding
- **Assessment date:** December 23, 2026
- **Development branch:** `feature/security-hardening` (merged)
- **Starting revision:** `9fcfbea`
- **Validated implementation checkpoint:** `0693a71f2a6ba6481d8f9fcd4d97f59b8fc8c3b3`
- **Validated PR head:** `2a10870f6b6de3b0ed78da9ce203971e4c8dec88`
- **Merged main checkpoint:** `3343859278ab2c6e31c33ae82e5793f5a6ceca14`
- **Assessment status:** Local security regression, fictional backup/recovery exercise, four CI matrix jobs and local post-merge validation passed. Production deployment remains subject to separate approval.

## 1. Scope and assurance boundary

This assessment records the implemented security controls and observed local
results from the security hardening work. It is a development checkpoint,
not an independent penetration test, external security audit, compliance
certification or production deployment approval. The application remains a
single-operator, file-based onboarding and reporting utility. Google
Workspace directory requests remain read-only; actual account creation,
license allocation, device enrolment and group assignment are performed
through separately authorized administrative tools.

The production-readiness merge at `a2f5615` provides a historical testing
reference. The security branch started at `9fcfbea`, after documentation and
dependency updates. Its implementation changes and the historical testing
baseline have different source sets. The assessment does not imply that
historical CI results apply automatically to this branch.

## 2. Implementation checkpoints

| Checkpoint | Control area | Locally passing tests | Local skips | Passing subtests | Combined coverage |
| --- | --- | ---: | ---: | ---: | ---: |
| `a2f5615` | Historical production-readiness reference | 893 | 2 | 225 | 99.88% |
| `01ab5bf` | Checklist filename and persistence security | 906 | 4 | 234 | 99.88% |
| `dc0f902` | Employee input and username identity | 927 | 4 | 311 | 99.88% |
| `a74c1e5` | Status transitions and correlated audit outcomes | 948 | 4 | 353 | 99.89% |
| `6654e58` | Group approval audit replay and stale reviews | 963 | 4 | 403 | 99.94% |
| `465a087` | Local persistence and creation outcomes | 990 | 6 | 447 | 99.97% |
| `9150487` | Workspace credential validation and explicit delegated identity | 1,015 | 7 | 514 | 99.97% |
| `0693a71` | Verified backups and isolated recovery staging | 1,040 | 9 | 540 | 99.98% |

Each implementation checkpoint was committed after the corresponding
reported local regression passed. Subtests are reported separately from
collected passing tests. The final local security regression measured
3,119 executable statements, all covered, and 916 branch opportunities,
915 covered. Its reported runtime was 11.18 seconds on Windows with
Python 3.13.15. Dependency validation, Ruff validation, warnings-as-errors,
and the configured 99% combined coverage gate passed.

The combined score includes the one remaining defensive path in
`src/group_recommendations.py:80->exit`. Current rule identifiers are
distinct; the duplicate guard is useful if future recommendation rules
overlap. It was intentionally retained without a coverage exclusion or
artificial change to production behavior. This source review is not a
formal proof of reachability; reassess it when rule mappings change.

## 3. Security control review

| Area | Implemented safeguards | Residual boundary |
| --- | --- | --- |
| Checklist file handling | Permanent-ID-derived hashed filenames, nonordinary destination rejection, initial overwrite refusal and synchronized temporary-file replacement. | Trusted directory ancestry and a single writer are required; not race-free or a multi-file transaction. |
| Employee identity | Bounded single-line input, mailbox syntax and calendar-date validation, supported device choices, reserved-name checks and validated new history identity. | Input validation does not establish legal identity, authority or email ownership; existing records are not retroactively corrected. |
| Status and audit | Validated lifecycle transitions, stable selection and stale-state checks, required task completion, attribution and reason, authorization and correlated outcomes. | Typed attribution is not authenticated operator identity. A successful state write can precede an outcome-audit failure. |
| Group approval | Validated audit replay, recorded creation metadata, event and lifecycle integrity, revision checks before review writes, reporting from validated snapshots. | Local approvals are advisory and do not prove actual access or membership; audit history is not cryptographically tamper-proof. |
| Local persistence | Strict CSV and JSON validation, link-aware checks, atomic per-file replacement, full task-state validation, preserved audit bytes and creation failure correlation. | No multi-store transaction, concurrency lock, ACL preservation guarantee or parent-directory synchronization. |
| Directory credentials | Explicit same-domain delegated subject, bounded service-account JSON read, approved OAuth endpoint and universe, validated allowlisted fields, read-only scopes, sanitized expected errors and directory response validation. | User-managed signing keys and authorized subject privileges require separate governance; no proof of key provenance or live connectivity. |
| Backup and recovery | Fixed three-store inventory, bounded file reads, manifest and SHA-256 verification, exclusive destinations, no direct live restore, verified staged copy. | Plaintext snapshots require approved encrypted storage; unkeyed digests do not prove authenticity or business-level consistency. |

For detailed controls, consult the [Security and Privacy Guide](security.md)
and [Application Architecture](architecture.md). The corresponding tests use
fictional data and mocked directory responses rather than live provisioning.

## 4. Additional local validation evidence

### Offline directory configuration

At `9150487`, the local diagnostic
`python -m src.google_workspace --validate-config` was reported successful
using the authorized local configuration. Credential storage Git exclusion was
also checked. The diagnostic parsed the configured credential and prepared its
delegated identity without querying the Directory API.

The account name and credential contents are deliberately omitted from this
public assessment. Live Directory API authorization and connectivity were not
tested in this assessment. A successful local parse is not evidence that an
account is currently authorized or that its permissions are least privilege.

### Fictional backup and recovery exercise

After the final full regression, the actual backup CLI was exercised using a
new isolated directory with three fictional record files and a nonfunctional
credential fixture.

| Exercise | Observed result |
| --- | --- |
| Create and verify snapshot | Passed; three record files |
| Exclude credential fixture | Passed |
| Stage into a new directory | Passed; no live records replaced |
| Compare original, backup and staged SHA-256 digests | Passed for all three record files |
| Verify deliberately modified separate snapshot | Expected failure; digest mismatch detected |
| Attempt to stage recovery from modified snapshot | Expected failure; destination not created |
| Reverify original backup and staged recovery | Passed |

This demonstrates the byte-integrity and isolated-recovery behavior for the
fictional fixture, not an actual production recovery or a semantic validation
of a live data set. No operational employee data was used in the exercise.
See the [Backup and Recovery Guide](backup-recovery.md) for deployment
prerequisites, separate retention requirements and recovery approval.

## 5. Remaining security and operational work

The following limitations must remain visible when deciding whether and how
to operate or deploy the application.

| Priority | Remaining review or improvement |
| --- | --- |
| High | Obtain organizational approval for the data-handling and deployment model; review public-source disclosure of organization-specific configuration and catalog data. |
| High | Enforce approved filesystem permissions, trusted storage ancestry and encrypted storage; review filesystem security at deployment. |
| High | Review service-account lifecycle, delegated privileges, authorization and live read-only connectivity; evaluate a keyless approach if supported and approved. |
| High | Establish authenticated operator identity and authorization, independent audit provenance and reconciliation of interrupted operations. |
| High | Assess multi-user and concurrent access before supporting it; evaluate a transaction-capable persistent storage design. |
| High | Review remaining application log and report writers for safe destinations, replacement semantics, and disclosure risks. |
| High | Review spreadsheet formula handling across all CSV exports before relying on them in spreadsheet applications. |
| Medium | Run approved dependency vulnerability and secret scanning; review source history and software supply-chain controls. Dependency consistency and lint results are not substitutes. |
| Medium | Perform a reviewed nonproduction recovery exercise with semantically valid representative records, approved retention, separate artifact preservation and evidence of operational reconciliation. |

No independent vulnerability scan, complete secret-history scan, permission
audit, live integration test or penetration test is claimed. A successful
regression, ignored credential directory or checked current Git diff does
not prove the absence of vulnerabilities or historical exposure.

## 6. Cross-platform validation and merge gate

The existing workflow is intended to run on Ubuntu and Windows with Python
3.12 and 3.13, using dependency consistency checks, Ruff, warnings-as-errors
tests and at least 99% combined coverage. The recorded production-readiness
PR #21 matrix passed. The security-hardening [pull request #23](https://github.com/jdbrock50/new-it-onboarding/pull/23) separately passed all four jobs at its validated head, `2a10870`, and the [PR checks view](https://github.com/jdbrock50/new-it-onboarding/pull/23/checks) displayed four available coverage artifacts, two for Ubuntu and two for Windows.

The PR was merged on December 23, 2026 at 14:13:09 UTC into `main`
at `3343859`. The local main branch was fast-forwarded to the merge
commit and the feature-branch head was verified as its ancestor. Dependency
consistency and Ruff checks passed, and a post-merge regression with the
same 99% combined coverage gate reproduced 1,040 passing tests, 9
environment-dependent skips, 540 passing subtests, 3,119 covered
statements, 915 of 916 covered branch opportunities and 99.98% combined
coverage in 12.95 seconds. The merged local and remote feature branch
references were removed, and the working tree was reported clean.

| Acceptance item | Status at this assessment |
| --- | --- |
| Local dependency and Ruff checks | Passed |
| Local comprehensive regression and 99% gate | Passed |
| Local offline credential configuration | Passed |
| Fictional recovery CLI exercise | Passed |
| Windows symbolic-link tests | Nine environmental skips visible |
| PR #23 Ubuntu / Python 3.12 | Passed |
| PR #23 Ubuntu / Python 3.13 | Passed |
| PR #23 Windows / Python 3.12 | Passed |
| PR #23 Windows / Python 3.13 | Passed |
| Coverage artifacts | Four available; individual report contents not independently inspected |
| Merge and local post-merge validation | Passed |
| Production deployment acceptance | Separate approval required |

CI job success and artifact availability were confirmed from the PR checks
view; individual per-job coverage percentages and skip counts are not
asserted because the artifact contents and detailed job logs were not
independently inspected for this assessment. The local checkpoint JSON and
XML reports were copied to `output/coverage-security-0693a71/`, compared
with their source files using SHA-256 and verified as excluded from Git.
Both historical coverage checkpoints were also confirmed present.

Continue reviewing each matrix job, platform-specific skip and coverage
artifact on future changes. Do not reduce the threshold or remove link
tests to obtain a passing result. Known protected paths were checked
against the Git index and ignore rules; this is not a repository-wide
secret or history scan. Keep production deployment and live authorization
acceptance separate from this development closeout.

## 7. Future development boundary

A subsequent ticket intake and application-access phase is planned to
support standardized new-hire requests and an authorized Autotask
integration. That functionality is not included in this security checkpoint.
It needs additional threat modelling, duplicate-ticket safeguards,
requestor/employee identity separation, least-privilege API authorization,
privacy review, and tests using fictional ticket content.

Do not include actual new-hire tickets, employee identities, access tokens
or integration credentials in a public repository or automated test fixture.
Keep the existing read-only directory boundary until a separately approved
provisioning design is implemented and assessed.

## Related documentation

- [Testing and Coverage Assessment](testing-coverage.md)
- [Security and Privacy Guide](security.md)
- [Configuration Guide](configuration.md)
- [Backup and Recovery Guide](backup-recovery.md)
- [Troubleshooting Guide](troubleshooting.md)
