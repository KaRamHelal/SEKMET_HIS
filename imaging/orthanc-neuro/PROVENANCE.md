# Provenance — `imaging/orthanc-neuro`

Imported once from upstream and committed as first-party code. **There is no
ongoing relationship with the source repository**: no remote, no submodule, no
sync. Local edits are expected and will never be reconciled upstream.

| | |
|---|---|
| Upstream | `orthanc-mirrors/orthanc-neuro` |
| Source URL | https://github.com/orthanc-mirrors/orthanc-neuro.git |
| Commit | `10dd63ac633f3a02a606c3de4ef9257ecbc8eea3` |
| Pinned as | branch:branches/OrthancNeuro-1.1 |
| Declared version | 1.1 |
| Pin rule | C-override |
| Upstream licence | GPL-3.0 |
| Imported | 2026-08-25 |

Pin rules are defined in `tools/pin-spec.txt`; the authoritative record for
every component is `import-manifest.csv` at the repository root.

## Local divergence (HIS-0032 D10, D17)

Upstream files that no SEKMET build consumes are purged rather than kept as
dormant duplicates. The bundled nifti_clib 3.0.0 branch of `Resources/CMake/NiftiCLib.cmake` fails closed; the plugin links the system niftilib.
