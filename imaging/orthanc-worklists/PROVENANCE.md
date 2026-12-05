# Provenance — `imaging/orthanc-worklists`

Imported once from upstream and committed as first-party code. **There is no
ongoing relationship with the source repository**: no remote, no submodule, no
sync. Local edits are expected and will never be reconciled upstream.

| | |
|---|---|
| Upstream | `orthanc-server/orthanc-worklists` |
| Source URL | https://github.com/orthanc-server/orthanc-worklists.git |
| Commit | `631eba1590e20959ebc2ea82d696373e0e72af09` |
| Pinned as | tag:0.9.2 |
| Declared version | 0.9.2 |
| Pin rule | C-override |
| Upstream licence | AGPL-3.0 |
| Imported | 2026-09-13 |

Pin rules are defined in `tools/pin-spec.txt`; the authoritative record for
every component is `import-manifest.csv` at the repository root.

## Local divergence (HIS-0032 D10, D17)

Upstream files that no SEKMET build consumes are purged rather than kept as
dormant duplicates. `.github/` is removed.
