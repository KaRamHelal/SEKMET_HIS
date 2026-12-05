# Provenance — `imaging/orthanc-wasm-builder`

Imported once from upstream and committed as first-party code. **There is no
ongoing relationship with the source repository**: no remote, no submodule, no
sync. Local edits are expected and will never be reconciled upstream.

| | |
|---|---|
| Upstream | `jodogne/OrthancDocker` |
| Source URL | https://github.com/jodogne/OrthancDocker.git |
| Commit | `f55c8f8cf51bee99f13211891ee6dccecfacfd0c` |
| Pinned as | pinned-sha:f55c8f8cf51b |
| Declared version | 3.1.49 |
| Pin rule | C-override |
| Upstream licence | AGPL-3.0 |
| Imported | 2026-08-25 |

Pin rules are defined in `tools/pin-spec.txt`; the authoritative record for
every component is `import-manifest.csv` at the repository root.

## Local divergence (HIS-0032 D10, D17)

Upstream files that no SEKMET build consumes are purged rather than kept as
dormant duplicates. Only `wasm-builder/Dockerfile` and `download-emscripten.sh` build the Stone WebAssembly toolchain image. The rest of the OrthancDocker import (`base/`, `orthanc/`, `orthanc-big/`, `orthanc-debug/`, `orthanc-plugins/`, `orthanc-plugins-big/`, `orthanc-python/`, `orthanc-tests/` and `wasm-builder/UploadDocker.sh`) was a second, unused Orthanc image recipe and is removed.
