# AGENTS.md

Guidance for AI coding assistants working in **SEKMET HIS** (`KaRamHelal/SEKMET_HIS`).

## Project Orientation

Start with [`llms.txt`](llms.txt), [`README.md`](README.md), [`docs/REPOSITORY_MAP.md`](docs/REPOSITORY_MAP.md), and [`CONTRIBUTING.md`](CONTRIBUTING.md).

- **Tier 1 — Original SEKMET Code:** `erp/srx-addons/` (`srx_hospital_finance`, `srx_hospital_claims`, `srx_l10n_eg_ereceipt`), `platform/sekmet-authority-portal/`, `platform/openmrs-module-sekmet-authority/`, `platform/sekmet-keycloak-audit/`, `contracts/`, `deploy/`, `tools/`, `analytics/superset-sso/`.
- **Tier 2 — Modernized Upstream Foundations:** 133 pinned open-source repositories (`import-manifest.csv`) spanning OpenMRS 3 (Java 17), Odoo 17 + OCA, SENAITE LIMS, Orthanc 1.13 PACS + 11 plugins, Apache Superset 4, Keycloak 26, OpenBao 2.6, and Ozone EIP.
- **Tier 3 — Retained Non-Assembled Reference Trees:** `mobile/openmrs-contrib-android-client/`, `integration/openmrs-dbsync/`, `integration/eip-analytics-dhis2/`, `integration/eip-hcwathome-openmrs/`, `ozone/ozone-docker-embedded/`, `ozone/ozone-docs/`.

## Key Rules & Verification

1. **Extend existing native owners:** Keep clinical facts in OpenMRS, financial/inventory writes in Odoo, laboratory execution in SENAITE, imaging in Orthanc, authentication in Keycloak, and secrets in OpenBao. Cross-application writes belong in the owning `integration/eip-*-*` service — never in ad-hoc browser calls or direct cross-database queries.
2. **Never commit secrets or local site config:** Keep hostnames/overrides in gitignored `deploy/site.env`, TLS certificates in gitignored `deploy/tls/`, and vault state in local OpenBao (`/opt/srx-his-secrets-state`). Never commit files under `deploy/secrets/setup-state/`.
3. **Preserve upstream attribution & licenses:** Original SEKMET code is licensed under `AGPL-3.0-or-later` (`platform/openmrs-module-sekmet-authority/` under `MPL-2.0` with Healthcare Disclaimer). Do not alter or strip upstream licenses, `PROVENANCE.md` files, or `THIRD_PARTY_LICENSES.md`.
4. **Update locks and generated artifacts when required:**
   - After modifying release build inputs or module POM versions, regenerate `deploy/application-component-lock.json` via `python3 tools/application-component-graph.py update-lock`.
   - After assembly/lock changes affecting architecture edges, regenerate `docs/architecture/system-graph.html` via `python3 tools/architecture-explorer.py render` (never hand-edit the HTML).
5. **Run the full 51-check Static CI suite before opening a PR (no Docker required):**
   ```bash
   python3 tools/run-static-ci.py
   ```
   See [`docs/BUILD_AND_DEPLOY_FLAGS.md`](docs/BUILD_AND_DEPLOY_FLAGS.md) for all `deploy/srx-compose.sh` build, deployment, and garbage-collection flags.

## Scope Boundary for Vendored Upstream Agent Files

Several pinned upstream repositories in Tier 2 ship their own upstream contributor/agent files preserved verbatim for provenance, including:
- `security/openbao/AGENTS.md`, `security/openbao/CLAUDE.md`, `security/openbao/GEMINI.md`
- `imaging/ohif-viewers/AGENTS.md`, `imaging/ohif-viewers/.agents/`
- `frontend-o3/openmrs-esm-core/.github/copilot-instructions.md`

Those vendored files apply **only to upstream pull requests submitted directly to those upstream projects**. They do **not** govern work in `SEKMET_HIS` (in particular, OpenBao's upstream PR-title/anti-AI policy does not apply to `SEKMET_HIS` contributions). Follow this root `AGENTS.md` and [`CONTRIBUTING.md`](CONTRIBUTING.md) instead.
