# Provenance — `imaging/orthanc-dicomweb`

Imported once from upstream and committed as first-party code. **There is no
ongoing relationship with the source repository**: no remote, no submodule, no
sync. Local edits are expected and will never be reconciled upstream.

| | |
|---|---|
| Upstream | `orthanc-mirrors/orthanc-dicomweb` |
| Source URL | https://github.com/orthanc-mirrors/orthanc-dicomweb.git |
| Commit | `224313c6c5da2103bbe98fe2955f6dc92e69c14c` |
| Pinned as | tag:1.24 |
| Declared version | 1.24 |
| Pin rule | C-override |
| Upstream licence | AGPL-3.0 |
| Imported | 2026-09-07 |

Pin rules are defined in `tools/pin-spec.txt`; the authoritative record for
every component is `import-manifest.csv` at the repository root.

## Local divergence (HIS-0032 D10, D17)

Upstream files that no SEKMET build consumes are purged rather than kept as
dormant duplicates. The Holy Build Box scripts, `Resources/Graveyard/` and `.github/` are removed.
