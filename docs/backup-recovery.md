# Backup and Recovery Guide

This guide covers the offline authoritative-record snapshot utility. It is a
single-operator recovery aid, not a complete disaster recovery system. Follow
the organization's approved access, encryption, retention, and incident
response procedures before working with live records.

## 1. Scope and prerequisites

The snapshot copies the exact bytes of these files when present:

| Record | Purpose |
| --- | --- |
| `data/onboarding_history.csv` | Employee identities, permanent onboarding IDs, and lifecycle status |
| `data/onboarding_audit.jsonl` | Recorded operations, correlated outcomes, and group approval history |
| `data/task_progress.json` | Saved task completion state |

The snapshot includes a versioned manifest with a UTC creation timestamp,
the fixed inventory, each present file's byte length and SHA-256 digest, and
explicit null entries for absent files. At least one record file must exist.
Empty files are preserved. Each record is limited to 32 MiB and the manifest
to 16 KiB; the reader loads bounded snapshots into memory.

**The utility deliberately excludes all other files**, including credentials,
environment files, application logs, generated checklists, reports, repository
history, configuration, and coverage artifacts. These items may require a
separate approved retention or secrets-recovery process. Some checklists and
reports can be regenerated from recorded state and current policy, but this
does not reproduce every historical artifact.

Before creating a live backup:

- Exit the console and ensure no other process or operator is modifying the
  record files. There is no cross-file lock or transactional snapshot.
- Record the application revision separately; the manifest version describes
  the snapshot format, not the source revision or schema compatibility.
- Use an existing, trusted parent directory on approved encrypted storage.
  Verify its access restrictions, available capacity, and retention policy.
  Keep backups outside the project and source tree.
- Choose a new child directory for each backup. The utility will not replace
  an existing file, link, or directory, even if empty.

## 2. Create and verify a backup

From the intended installation root, activate the environment. Set a path
to an **already approved** storage parent, not a public share or a temporary
directory for live data.

```powershell
$backupParent = Read-Host "Approved encrypted backup parent directory"
$stamp = (Get-Date).ToUniversalTime().ToString("yyyyMMdd-HHmmss")
$snapshot = Join-Path $backupParent "shore-onboarding-$stamp"

python -m src.backup_recovery create --destination $snapshot
if ($LASTEXITCODE -ne 0) {
    throw "Backup creation failed. Inspect the destination securely."
}

python -m src.backup_recovery verify --backup $snapshot
if ($LASTEXITCODE -ne 0) {
    throw "Backup verification failed. Do not use this snapshot."
}
```

The default source is the current working directory; use `--source` only
when intentionally selecting a different installation or fictional fixture.
The source must contain an ordinary `data` directory. Missing individual
record files are recorded as absent, not silently created. Investigate
unexpected absences before accepting a live backup.

The destination layout is:

```text
shore-onboarding-YYYYMMDD-HHMMSS/
    manifest.json
    data/
        onboarding_history.csv     (if present in source)
        onboarding_audit.jsonl     (if present in source)
        task_progress.json         (if present in source)
```

The manifest is written after the record files; the utility then verifies
the stored snapshot. Successful verification confirms the expected format,
exact directory inventory, supported sizes, and matching record digests. A
nonzero exit status means the operation did not complete successfully.

## 3. Stage recovery without overwriting operational data

After an incident, stop writes, preserve the original operational records,
and choose a previously verified snapshot appropriate to the intended
application revision. From the live installation root, select a new isolated
directory outside both the installation and the backup. Do not stage into
the operational `data/` directory.

```powershell
$recoveryParent = Read-Host "Approved encrypted recovery parent directory"
$recovery = Join-Path $recoveryParent ("shore-recovery-" + [guid]::NewGuid().ToString("N"))

python -m src.backup_recovery verify --backup $snapshot
if ($LASTEXITCODE -ne 0) {
    throw "Backup verification failed."
}

python -m src.backup_recovery stage --backup $snapshot --destination $recovery
if ($LASTEXITCODE -ne 0) {
    throw "Recovery staging failed."
}

python -m src.backup_recovery verify --backup $recovery
if ($LASTEXITCODE -ne 0) {
    throw "Recovery verification failed."
}
```

The staged directory contains a byte-for-byte copy of the verified snapshot
and its original manifest. Neither the original backup nor live records are
replaced. Verification occurs before staging, using the same captured bytes
that are subsequently written, and again before reporting success.

An authorized maintainer must inspect the staged set under appropriate
privacy controls. Review missing records, history identities and status,
task state, audit and approval history, application revision, and changes
since the original backup. Preserve evidence of partial operations and
reconcile authorization/outcome events. Promote only an approved coherent
set using the organization's recovery process. The utility intentionally
offers no in-place restore, merge, deletion, or automatic promotion command.
It does not validate the records' business-level content or authorize an
actual recovery.

## 4. Practice with fictional records

Use the automated tests for an initial local recovery exercise:

```powershell
python -m pytest tests/test_backup_recovery_security.py -v
```

The tests build fictional data in disposable directories and exercise the
create, verify, and stage workflows; compare exact bytes; reject tampering,
unexpected files, malformed metadata, existing destinations, unsafe links,
and oversized files; and inject write and synchronization failures.
Platform-specific link tests may be skipped where link creation is not
available. The tests use neither the live record stores nor Google credentials.

Before production adoption, perform a reviewed recovery exercise in a
protected nonproduction environment, including semantic validation of
realistic fictional onboarding history, task state, and audit events.

## 5. Integrity and operational limitations

- Snapshots are plaintext. The utility does not encrypt files, enforce
  organization-specific ACLs, create offsite copies, or schedule retention.
  The private directory mode requested on POSIX is not a substitute for
  approved access controls on Windows or other filesystems.
- Unkeyed SHA-256 digests detect mismatches with the manifest, not a malicious
  replacement of both records and manifest. Maintain trusted custody and
  independent provenance of backups. A snapshot is not a signed or
  tamper-proof audit record.
- File checks reject detected symbolic links, Windows reparse points,
  nonordinary files, and multiply hard-linked record or manifest files.
  Source and snapshot roots and their immediate data directories, as well
  as the destination parent, receive non-following checks. Trust all
  ancestors and prevent concurrent path substitution; the checks are not
  race-free.
- Record copies are synchronized and written into exclusively created
  directories. There is no multi-store transaction, parent-directory
  synchronization, or power-loss durability guarantee. The manifest is
  written last, and incomplete snapshots fail verification when their
  inventory, metadata or bytes do not match. Failed publications attempt
  cleanup of the newly created directory; an interrupted or failed cleanup
  can leave sensitive partial files. Do not use a destination after a
  failed command without investigating it.
- The utility preserves bytes even when their business-level contents are
  malformed, so a backup can preserve incident evidence. It cannot prove
  that a snapshot was captured with no active writers or that historical
  audit outcomes match real provisioning operations.
- Review capacity and retention independently. The utility refuses oversized
  data rather than truncating it; use an approved alternative process if the
  defined bounds are insufficient. It does not verify Google Workspace
  authorization or credential recovery.

See the [Security and Privacy Guide](security.md), [Installation Guide](installation.md),
and [Troubleshooting Guide](troubleshooting.md).
