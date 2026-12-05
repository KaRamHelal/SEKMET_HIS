# Provenance — `imaging/threejs`

Imported once from upstream and committed as first-party code. **There is no
ongoing relationship with the source repository**: no remote, no submodule, no
sync. Local edits are expected and will never be reconciled upstream.

| | |
|---|---|
| Upstream | `mrdoob/three.js` |
| Source URL | https://github.com/mrdoob/three.js.git |
| Commit | `148ef33ecb6d2502ff796d4554abd1549c95d519` |
| Pinned as | tag:r186 |
| Declared version | r186 |
| Pin rule | C-override |
| Upstream licence | MIT |
| Imported | 2026-08-25 |

Pin rules are defined in `tools/pin-spec.txt`; the authoritative record for
every component is `import-manifest.csv` at the repository root.

## Vendored subset (HIS-0032 B9)

Only the inputs of the source build are kept: `package.json`,
`package-lock.json`, `src/`, `utils/build/` (the rollup configuration),
`examples/jsm/controls/OrbitControls.js`, `examples/jsm/loaders/STLLoader.js`,
`LICENSE` and `README.md`. Upstream's prebuilt `build/`, the docs, editor,
manual, remaining examples and tests are not imported; the STL plugin stage
builds `build/three.module.js` and `build/three.core.js` from `src/`.
