# Provenance — `imaging/orthanc-authorization`

Imported once from upstream and committed as first-party code. **There is no
ongoing relationship with the source repository**: no remote, no submodule, no
sync. Local edits are expected and will never be reconciled upstream.

| | |
|---|---|
| Upstream | `orthanc-mirrors/orthanc-authorization` |
| Source URL | https://github.com/orthanc-mirrors/orthanc-authorization.git |
| Commit | `121d89eec59144110c112a6848a28caf2b6e7326` |
| Pinned as | tag:0.12.0 |
| Declared version | 0.12.0 |
| Pin rule | C-override |
| Upstream licence | AGPL-3.0 |
| Imported | 2026-09-07 |

Pin rules are defined in `tools/pin-spec.txt`; the authoritative record for
every component is `import-manifest.csv` at the repository root.

## Local divergence (HIS-0032 D10, D17)

Upstream files that no SEKMET build consumes are purged rather than kept as
dormant duplicates. Upstream CI scripts (`scripts/ciBuildDockerImage.sh`, `scripts/ciPushToAws.sh`) and `.github/` are removed.
