## Summary
- Describe what this PR changes and why.

## Component / Tier
- [ ] Tier 1 — Original SEKMET Engineering (`erp/srx-addons/`, `platform/sekmet-authority-portal`, `platform/openmrs-module-sekmet-authority`, `platform/sekmet-keycloak-audit`, `analytics/superset-sso`, `contracts/`, `deploy/`, `tools/`)
- [ ] Tier 2 — Modernized Upstream Foundation (preserving upstream copyright & license headers)
- [ ] Documentation / Localization

## Verification Checklist
- [ ] `python3 tools/run-static-ci.py` passes (all static checks green)
- [ ] If any component POM/manifest/dependency changed, regenerated `deploy/application-component-lock.json` via `python3 tools/application-component-graph.py update-lock`
- [ ] No real credentials, TLS keys, patient PHI, or `deploy/site.env` files committed
- [ ] Upstream license files and copyright notices remain intact
