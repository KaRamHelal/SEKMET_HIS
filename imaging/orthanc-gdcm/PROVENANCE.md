# Provenance — `imaging/orthanc-gdcm`

Imported once from upstream and committed as first-party code. **There is no
ongoing relationship with the source repository**: no remote, no submodule, no
sync. Local edits are expected and will never be reconciled upstream.

| | |
|---|---|
| Upstream | `orthanc-mirrors/orthanc-gdcm` |
| Source URL | https://github.com/orthanc-mirrors/orthanc-gdcm.git |
| Commit | `b15ff195a779cbe123eba8b4689176adec81ff08` |
| Pinned as | branch:branches/OrthancGdcm-1.8 |
| Declared version | 1.8 |
| Pin rule | C-override |
| Upstream licence | GPL-3.0 |
| Imported | 2026-08-25 |

Pin rules are defined in `tools/pin-spec.txt`; the authoritative record for
every component is `import-manifest.csv` at the repository root.

## Local divergence (HIS-0032 D10, D17)

Upstream files that no SEKMET build consumes are purged rather than kept as
dormant duplicates. The Holy Build Box scripts are removed.
