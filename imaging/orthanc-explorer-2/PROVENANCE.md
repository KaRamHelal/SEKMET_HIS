# Provenance — `imaging/orthanc-explorer-2`

Imported once from upstream and committed as first-party code. **There is no
ongoing relationship with the source repository**: no remote, no submodule, no
sync. Local edits are expected and will never be reconciled upstream.

| | |
|---|---|
| Upstream | `orthanc-server/orthanc-explorer-2` |
| Source URL | https://github.com/orthanc-server/orthanc-explorer-2.git |
| Commit | `48c5be52eed6a31246a5800a381b0cd227274929` |
| Pinned as | tag:1.15.0 |
| Declared version | 1.15.0 |
| Pin rule | C-override |
| Upstream licence | AGPL-3.0 |
| Imported | 2026-09-07 |

Pin rules are defined in `tools/pin-spec.txt`; the authoritative record for
every component is `import-manifest.csv` at the repository root.

## Local divergence (HIS-0032 D10, D17)

Upstream files that no SEKMET build consumes are purged rather than kept as
dormant duplicates. Upstream's own Docker image, CI workflows, distribution packager (`Resources/CreateDistPackage*`), Docker test harness (`tests/docker/`) and `scripts/run-ui-tests.sh` are removed; the SEKMET Orthanc image builds the frontend itself.
