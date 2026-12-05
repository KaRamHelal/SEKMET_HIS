# Provenance — `imaging/orthanc-core`

Imported once from upstream and committed as first-party code. **There is no
ongoing relationship with the source repository**: no remote, no submodule, no
sync. Local edits are expected and will never be reconciled upstream.

| | |
|---|---|
| Upstream | `orthanc-mirrors/orthanc` |
| Source URL | https://github.com/orthanc-mirrors/orthanc.git |
| Commit | `b36046cb4d3ec9fbac36a02c6c8959e02da88d27` |
| Pinned as | tag:1.13.0 |
| Declared version | 1.13.0 |
| Pin rule | C-override |
| Upstream licence | GPL-3.0 |
| Imported | 2026-09-07 |

Pin rules are defined in `tools/pin-spec.txt`; the authoritative record for
every component is `import-manifest.csv` at the repository root.

## Local divergence (HIS-0032 D10, D17)

Upstream files that no SEKMET build consumes are purged rather than kept as
dormant duplicates. `OrthancFramework/Resources/Graveyard/` is removed.
