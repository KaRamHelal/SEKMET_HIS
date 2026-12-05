# Contributing to SEKMET HIS

Thank you for your interest in contributing to **SEKMET HIS**!

## Guiding Principles

1. **Preserve Single-Owner Boundaries:** Keep clinical facts in OpenMRS, finance/inventory/HR in Odoo, central lab execution in SENAITE, DICOM/PACS in Orthanc, and analytics projections in Superset. Cross-application data moves exclusively through the existing Ozone EIP services (`eip-odoo-openmrs`, `eip-openmrs-senaite`, `eip-openmrs-orthanc`) or bounded read-only facades.
2. **Native-First Extensions:** Extend existing native owners (OpenMRS Core/O3 extensions, Odoo native models, SENAITE profiles) instead of creating parallel storage, shadow queues, or duplicate services.
3. **Preserve Upstream Attribution & Licenses:** Never remove copyright headers, license files, or upstream attributions. Keep every imported component under its original upstream license.
4. **Never Commit Secrets:** Never commit credentials, TLS private keys, OpenBao seal keys, or vault archives (`deploy/secrets/setup-state/` is gitignored and enforced by `tools/check-deployment-secrets.py`).
5. **Maintain Contracts & Component Locks:**
   - When modifying a source-built OpenMRS module, follow [docs/architecture/srx-openmrs-module-standard.md](docs/architecture/srx-openmrs-module-standard.md) and verify with `python3 tools/verify_pom_versions.py`.
   - When modifying assembled modules, addons, or build inputs, regenerate the component lock and architecture graph:
     ```bash
     python3 tools/application-component-graph.py update-lock
     python3 tools/application-component-graph.py check
     python3 tools/architecture-explorer.py render
     python3 tools/architecture-explorer.py check
     ```

## Running Static Checks Locally

Before opening a Pull Request, run the local static verification suite (no Docker required):

```bash
python3 tools/run-static-ci.py
```

## Pull Request Workflow

1. Fork the repository and create a feature branch from `main`.
2. Make focused, well-documented changes with accompanying unit tests or contract updates.
3. Ensure `python3 tools/run-static-ci.py` passes cleanly.
4. Open a Pull Request describing the motivation, architectural owner, and verification performed.

By contributing original code to SEKMET HIS, you agree that your contributions will be licensed under the repository's applicable license (GNU AGPL-3.0-or-later for original SEKMET code, or the respective upstream license when patching an imported component).
