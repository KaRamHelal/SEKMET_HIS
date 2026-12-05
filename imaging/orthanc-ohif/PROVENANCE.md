# Provenance — `imaging/orthanc-ohif`

Imported once from upstream and committed as first-party code. **There is no
ongoing relationship with the source repository**: no remote, no submodule, no
sync. Local edits are expected and will never be reconciled upstream.

| | |
|---|---|
| Upstream | `orthanc-mirrors/orthanc-ohif` |
| Source URL | https://github.com/orthanc-mirrors/orthanc-ohif.git |
| Commit | `94f24c3ceec8583d9cfcd13ca8baa07054262ede` |
| Pinned as | tag:1.8 |
| Declared version | 1.8 |
| Pin rule | C-override |
| Upstream licence | GPL-3.0 |
| Imported | 2026-09-07 |

Pin rules are defined in `tools/pin-spec.txt`; the authoritative record for
every component is `import-manifest.csv` at the repository root.

## Local divergence (HIS-0032 D10, D17)

Upstream files that no SEKMET build consumes are purged rather than kept as
dormant duplicates. Upstream's Docker distribution recipe (`Resources/CreateOHIFDist*`) is removed; the SEKMET Orthanc image builds OHIF itself.
