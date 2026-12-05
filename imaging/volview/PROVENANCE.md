# Provenance — `imaging/volview`

Imported once from upstream and committed as first-party code. **There is no
ongoing relationship with the source repository**: no remote, no submodule, no
sync. Local edits are expected and will never be reconciled upstream.

| | |
|---|---|
| Upstream | `Kitware/VolView` |
| Source URL | https://github.com/Kitware/VolView.git |
| Commit | `6c6cead61efea4fcc2305af3284304e6ae84ce26` |
| Pinned as | tag:v4.5.1 |
| Declared version | 4.5.1 |
| Pin rule | C-override |
| Upstream licence | Apache-2.0 |
| Imported | 2026-09-07 |

Pin rules are defined in `tools/pin-spec.txt`; the authoritative record for
every component is `import-manifest.csv` at the repository root.

## Authenticated and offline behavior

VolView 4.4.0 natively reads the `token` launch parameter, sends it as the
bearer header on archive and DICOMweb requests, and removes it from browser
history.

The production bundle retains upstream VolView's single `vtk.js` manual chunk
boundary. Splitting that mutually-coupled runtime by VTK source directory is
not supported upstream and caused initialization-order failure in the browser.
The Material Design icon font is pinned and bundled from `@mdi/font`; Google
Fonts and mutable jsDelivr assets are not runtime dependencies.
