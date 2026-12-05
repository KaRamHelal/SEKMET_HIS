# Deployment secret authority

`contracts/deployment-secrets.yaml` is the single inventory and OpenBao KV v2
is the single runtime authority. The contract classifies generated deployment
credentials, stable generated client identifiers and unchanged external
provider credentials. No application, env-substitution helper or seed program
may generate a missing secret independently.

The contract also binds the value lifecycle. `tools/openbao-secrets.py` is the
only assignment owner, `deploy/secrets-control.sh` is its only command gateway,
and `deploy/srx-compose.sh secrets ...` is the canonical lifecycle route.
Secret values persist only in OpenBao and may reach declared consumers
only through the mode-0600 transient materialization. Tracked configuration may
name or interpolate a secret key, but it cannot assign, seed, copy or provide a
fallback value. The static authority checker rejects undeclared readers,
alternate generators and direct executable bypasses of the gateway. Its
contract-declared scan paths contain SEKMET-owned files and explicit deployment-
owned configuration overlays; squash-imported application trees and the three
imported deploy helper repositories are excluded before Git returns filenames
to the checker.

For the two managed identities (`golden-test` and `hospital-admin`), password
generation follows the deployment mode configured in `deploy/site.env`:

- **`DEMO=true` (evaluation default):** OpenBao derives the convenience
  evaluation logins (`SEKMET_TEST_PASSWORD=sekmettest` and
  `SEKMET_HOSPITAL_ADMIN_PASSWORD=sekmet-50`) from each profile's canonical
  username during fresh generation and converges them with KV-v2
  compare-and-set on retained boot.
- **`DEMO=false` (production mode):** OpenBao generates and preserves unique
  40-character random passwords for both `SEKMET_TEST_PASSWORD` and
  `SEKMET_HOSPITAL_ADMIN_PASSWORD`, and login autofill is disabled.

In both modes there is no separate password setter, prompt, fallback or second
application authority: the complete release lifecycle applies both OpenBao
values through the profiles' native account owners.

OpenBao v2.6.1 is squash-imported at exact commit
`ba7ad8861d0578cd4da4f7b9e5a6756d30484f8f` under `security/openbao` and built
from that source. Its `srx-his-secrets` Compose project is separate from the
application project, listens only on host loopback (`127.0.0.1`) and persists
single-node Raft state in a protected volume. Application teardown therefore
cannot remove the secret owner and the secret owner has no dependency on an
application service.

OpenBao uses static auto-unseal on single-host deployments. No private secrets,
seal keys, or vault archives are committed to Git (`tools/check-deployment-secrets.py`
fails closed if any custody or archive files are present under
`deploy/secrets/setup-state/`).

`secrets ensure` is the single secret-lifecycle gateway. Every `build` and
`deploy-release` runs it before loading any environment: on a fresh host, it
generates a fresh 32-byte static seal key (`0400`), initializes OpenBao,
generates every key declared in `contracts/deployment-secrets.yaml` (preserving
fast-test managed profiles when `DEMO=true`, or generating 40-character random
passwords when `DEMO=false`), creates the scoped AppRole custody under
`/opt/srx-his-secrets-state`, revokes the initial root token, materializes mode
`0600` `/run/srx-his/secrets/application.env`, and installs
`srx-his-openbao.service`. On subsequent runs, it verifies OpenBao and runs
`extend-generated` (respecting `DEMO=false`). Organizations that optionally
maintain a private offline capture outside Git can restore/verify it through
`capture-setup-state` and `verify-setup-state`. Verification fails closed when the seal key, the
AppRole login or the document digest differs from the manifest. The container
entrypoint copies the seal key into container-private tmpfs before it drops
privileges, and AppRole tokens remain short lived and are never persisted.

On a fresh host with `DEMO=true` (the default quick-evaluation mode), the two
managed test identities (`sekmet-50` and `sekmettest`) keep their convenience
evaluation logins. A production hospital must set `DEMO=false` in
`deploy/site.env` before first bootstrap (generating 40-character random
passwords and disabling login autofill), rotate all operational credentials,
and migrate the static seal to an external KMS or HSM when institutional policy
requires it.

The guarded live reset removes OpenBao together with the application state, and
the next `build --cold` bootstraps fresh local OpenBao custody (or restores an
optional offline capture if an organization supplies one). Legacy import,
manual seal migration, and in-place secret rotation (`import-legacy`,
`enable-auto-boot`, `rotate`) are retired historical commands that the wrapper
refuses. Adding a new contract key uses `secrets extend-generated`, and offline
backup captures use `secrets capture-setup-state --output <abs-dir-outside-repo>`
under the exclusive lifecycle lock. Retained-state rotation is deliberately not
implemented until its native-owner rollback can be independently proved. Neither
`ensure` nor `capture-setup-state` builds an application, changes a database
schema, alters Hibernate behavior, or invokes demo/patient seeding.

Odoo is not an exception or a post-deployment mutation. The transient document
passes canonical `ODOO_MASTER_PASSWORD` into the existing env-substitution
owner, and Odoo's generated configuration consumes that same canonical name as
`admin_passwd`. Compose passes `ODOO_USER` and `ODOO_PASSWORD` directly to the
source-built `odoo_initializer`, which applies them through Odoo ORM to
`base.user_admin` during startup. The PostgreSQL role, application user, OIDC
and EIP credentials remain distinct members of the same document. No
`MASTER_PASSWORD` alias, fallback credential or standalone Odoo setter exists.

Application absence is distinct from build-state absence. The guarded reset
preserves completed release manifests and distros, source images, build
worktrees, dependency contexts, the project builder and BuildKit cache. Those
artifacts contain no rotated runtime secret values and are verified unchanged
across teardown, allowing the post-rotation candidate to reuse canonical build
outputs and caches rather than repeating a cold source build.

The complete operator procedure, custody rules, failure handling and runtime
evidence boundary are in
[OpenBao deployment-secret operations](../operations/openbao-deployment-secrets.md).
