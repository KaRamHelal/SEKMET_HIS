# Provenance — `imaging/orthanc-volview`

Imported once from upstream and committed as first-party code. **There is no
ongoing relationship with the source repository**: no remote, no submodule, no
sync. Local edits are expected and will never be reconciled upstream.

| | |
|---|---|
| Upstream | `orthanc-mirrors/orthanc-volview` |
| Source URL | https://github.com/orthanc-mirrors/orthanc-volview.git |
| Commit | `4a952f17f6012cfb7a8d46469f8fa56143d81ddf` |
| Pinned as | tag:1.3 |
| Declared version | 1.3 |
| Pin rule | C-override |
| Upstream licence | GPL-3.0 |
| Imported | 2026-09-07 |

Pin rules are defined in `tools/pin-spec.txt`; the authoritative record for
every component is `import-manifest.csv` at the repository root.

## Local divergence (HIS-0032 D10, D17)

Upstream files that no SEKMET build consumes are purged rather than kept as
dormant duplicates. Upstream's Docker distribution recipe (`Resources/CreateVolViewDist*`) is removed; the SEKMET Orthanc image builds VolView itself.
