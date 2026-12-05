# Provenance — `erp/odoo-docker`

Imported once from upstream and committed as first-party code. **There is no
ongoing relationship with the source repository**: no remote, no submodule, no
sync. Local edits are expected and will never be reconciled upstream.

| | |
|---|---|
| Upstream | `mekomsolutions/odoo-docker` |
| Source URL | https://github.com/mekomsolutions/odoo-docker.git |
| Commit | `126da6819f3776b7c22c190b0fe3be717f1b0949` |
| Pinned as | tag:17-1.0.0 |
| Declared version | 17-1.0.0 |
| Pin rule | R3 |
| Upstream licence | NOASSERTION |
| Imported | 2026-08-19 |

Pin rules are defined in `tools/pin-spec.txt`; the authoritative record for
every component is `import-manifest.csv` at the repository root.

> **Licence not auto-detected.** GitHub reported no SPDX identifier for this
> repository. That usually means the licence sits in file headers or a README
> rather than a detectable `LICENSE` file — not that the code is unlicensed.
> Confirm before distributing this system to third parties.

## SRX divergence

- `resources/entrypoint.sh` passes `-i` only for addons the database has not
  installed yet (HIS-0020 D222). Upstream passes every listed addon on every
  start, which re-initializes installed modules and reloads their `noupdate`
  data.
