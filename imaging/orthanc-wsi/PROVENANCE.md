# Provenance — `imaging/orthanc-wsi`

Imported once from upstream and committed as first-party code. **There is no
ongoing relationship with the source repository**: no remote, no submodule, no
sync. Local edits are expected and will never be reconciled upstream.

| | |
|---|---|
| Upstream | `orthanc-mirrors/orthanc-wsi` |
| Source URL | https://github.com/orthanc-mirrors/orthanc-wsi.git |
| Commit | `0f6e1a37cf877decfe59b34c6497268bbe0495da` |
| Pinned as | pinned-sha:0f6e1a37cf87 |
| Declared version | 4.0 |
| Pin rule | C-override |
| Upstream licence | AGPL-3.0 |
| Imported | 2026-09-07 |

Pin rules are defined in `tools/pin-spec.txt`; the authoritative record for
every component is `import-manifest.csv` at the repository root.

## Local divergence (HIS-0032 D10, D17)

Upstream files that no SEKMET build consumes are purged rather than kept as
dormant duplicates. The bundled OpenJPEG 2.4.0 branch of `Resources/CMake/OpenJpegConfiguration.cmake` fails closed (the plugin and tools link the system OpenJPEG), `Resources/CMake/openjpeg-2.1.patch`, `Resources/Graveyard/` and `.github/` are removed.
