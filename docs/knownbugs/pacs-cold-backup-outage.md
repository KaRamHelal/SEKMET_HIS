# PACS-KB-001 — PACS is unavailable during the coherent Orthanc backup

- **Status:** Open
- **Affected surface:** SEKMET Radiology, Orthanc REST/DICOMweb and
  `eip-openmrs-orthanc`
- **Cadence:** once daily at 04:00 in the configured `TIMEZONE` (default `TIMEZONE=Africa/Cairo`)
- **Owner:** the existing Restic Compose backup path

## Impact

The backup deliberately stops the Orthanc polling EIP and then Orthanc. During
that window, users can see a failed or stalled PACS page, viewer request,
upload or download. Direct Orthanc availability has been observed to disappear
for roughly 25–40 seconds. The EIP takes longer to become ready because its JVM
starts after Orthanc resumes; the runtime verifier allows at most 150 seconds
for this bounded recovery. No DICOM or database state is intentionally lost.

## Cause

This is SEKMET backup behavior, not the behavior of the imported upstream backup
tool. SEKMET added ordered service quiescence so the Orthanc SQLite index, DICOM
objects, EIP home and database dumps are captured within one coherent Restic
snapshot. The owner stops `eip-openmrs-orthanc` before `orthanc` and restarts
Orthanc before the EIP, but it currently keeps them stopped across the complete
snapshot operation.

## Current mitigation

The operation is scheduled for one low-traffic window at 04:00 in the
configured `TIMEZONE` (default `TIMEZONE=Africa/Cairo`) instead of every five
minutes. A shared lifecycle lock prevents it from overlapping a
release activation or convergence. Runtime verification tolerates only the
measured restart interval; persistent unavailability still fails closed.

## Resolution criteria

Close this record only after the existing backup owner provides both:

1. a coherent, restorable Orthanc index/object/EIP snapshot; and
2. supported PACS availability throughout the backup, or a materially shorter
   and explicitly accepted atomic pause.

The correction must include successful restore evidence and must not introduce
a second scheduler, backup path, data owner or EIP route.

## Evidence and source owners

- Active cadence and backup volumes: `deploy/compose/docker-compose-d20.yml`.
- Quiescence implementation: `deploy/restic-compose-backup/src/`.
- Service ordering and retained volumes:
  `ozone/ozone-docker-compose/docker-compose-orthanc.yml` and
  `docker-compose-eip-openmrs-orthanc.yml`.
- Lifecycle exclusion and readback: `deploy/srx-compose.sh` and
  `tools/verify-d20-runtime.sh`.
- Recovery procedure:
  `docs/operations/persistent-state-seeding-and-recovery.md`.
