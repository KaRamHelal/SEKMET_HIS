# Provenance — `frontend-o3/openmrs-esm-core`

Imported once from upstream and committed as first-party code. **There is no
ongoing relationship with the source repository**: no remote, no submodule, no
sync. Local edits are expected and will never be reconciled upstream.

| | |
|---|---|
| Upstream | `openmrs/openmrs-esm-core` |
| Source URL | https://github.com/openmrs/openmrs-esm-core.git |
| Commit | `401e227eaf324ce8d2eb6332a411a6b8e5f86067` |
| Pinned as | tag:v10.0.0 |
| Declared version | 10.0.0 |
| Pin rule | R1 |
| Upstream licence | NOASSERTION |
| Imported | 2026-08-19 |

Pin rules are defined in `tools/pin-spec.txt`; the authoritative record for
every component is `import-manifest.csv` at the repository root.

> **Licence not auto-detected.** GitHub reported no SPDX identifier for this
> repository. That usually means the licence sits in file headers or a README
> rather than a detectable `LICENSE` file — not that the code is unlicensed.
> Confirm before distributing this system to third parties.

## SRX divergence

- `packages/shell/esm-app-shell/src/optionaldeps.ts` checks optional backend
  module versions with the framework's `isVersionSatisfied`, which normalizes
  SRX four-part module versions (for example bedmanagement `7.2.0.0.1`).
  Upstream passes the raw version to `semver.satisfies`, which rejects them,
  so optional features such as the ward app's `bedmanagement-module` never
  turn on (HIS-0020, analyst finding O3-OPTIONAL-DEP-SEMVER-001).
  `optionaldeps.test.ts` guards it.
