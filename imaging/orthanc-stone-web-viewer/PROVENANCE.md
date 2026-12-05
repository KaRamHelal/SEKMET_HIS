# Provenance — `imaging/orthanc-stone-web-viewer`

Imported once from upstream and committed as first-party code. **There is no
ongoing relationship with the source repository**: no remote, no submodule, no
sync. Local edits are expected and will never be reconciled upstream.

| | |
|---|---|
| Upstream | `orthanc-mirrors/orthanc-stone` |
| Source URL | https://github.com/orthanc-mirrors/orthanc-stone.git |
| Commit | `e27c6103f9c09c980b89109f8acc982cb9137327` |
| Pinned as | pinned-sha:e27c6103f9c0 |
| Declared version | 3.0+e27c6103f9c0 |
| Pin rule | C-override |
| Upstream licence | AGPL-3.0 |
| Imported | 2026-09-07 |

Pin rules are defined in `tools/pin-spec.txt`; the authoritative record for
every component is `import-manifest.csv` at the repository root.

## Local divergence (HIS-0032 D10, D17)

Upstream files that no SEKMET build consumes are purged rather than kept as
dormant duplicates. The sample applications (`Applications/Samples/`, a second WebAssembly build path) and every `Graveyard/` directory are removed. `RenderingPlugin/` stays: the Stone Web Viewer plugin build includes its SDK wrapper.
