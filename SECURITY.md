# Security Policy

## Reporting a Vulnerability

Because SEKMET HIS is designed for healthcare environments handling sensitive clinical, diagnostic, and financial data, **please do not report security vulnerabilities via public GitHub issues.**

Instead, please use **GitHub Private Vulnerability Reporting** (Security Advisories) on <https://github.com/karamhelal/SEKMET_HIS> to report suspected security issues confidentially.

Please include:
- A clear description of the vulnerability and affected component(s)
- Steps to reproduce or proof-of-concept details
- Potential clinical, PHI/privacy, or privilege-escalation impact
- Any suggested remediation if known

---

## Evaluation Mode (`DEMO=true`) vs. Production Hardening (`DEMO=false`)

By default (`deploy/golden.env`), SEKMET HIS starts with **`DEMO=true`** to allow rapid post-deployment testing:
- Two managed accounts are provisioned in Keycloak and OpenBao:
  - **`hospital-admin`** (`sekmet-50`) — hospital administration persona (non-technical workflows)
  - **`golden-test`** (`sekmettest`) — technical diagnostic identity
- When `DEMO=true`, the Keycloak sign-in page pre-fills the evaluation login (`sekmet-50`) so evaluators can test the freshly deployed hospital stack immediately.

**Before deploying SEKMET HIS for real patients or hospital operations, you MUST harden the installation:**
1. Set **`DEMO=false`** in your local gitignored `deploy/site.env` (copied from `deploy/site.env.example`).
   - `DEMO=false` **disables Keycloak login autofill** and generates **random 40-character passwords** for `SEKMET_TEST_PASSWORD` and `SEKMET_HOSPITAL_ADMIN_PASSWORD` during fresh OpenBao bootstrap.
2. If you previously booted with `DEMO=true`, rotate all managed passwords in Keycloak and OpenBao before admitting any clinical or financial records.
3. Back up `/opt/srx-his-secrets-state/openbao-recovery.key` and `/opt/srx-his-secrets-state/openbao-static-seal.key` (both root-owned mode `0400`) to an encrypted offline location, and remove the recovery key from the host once safely stored.
4. Provision valid domain TLS certificates under `deploy/tls/sekmet-origin.crt` and `deploy/tls/sekmet-origin.key` (`0600`, root-owned, gitignored).

---

## Security Architecture Notes

- **Secret Management:** Deployment secrets are owned exclusively by OpenBao KV v2 (`deploy/secrets/`) and materialized transiently to `/run/srx-his/secrets/application.env` (mode `0600`). Never commit secret literals, `deploy/site.env`, TLS private keys, or OpenBao seal keys to source control.
- **Production Seal Custody:** The default fresh-install bootstrap uses OpenBao static auto-unseal for single-host self-contained deployments. For enterprise or multi-host hospital environments, operators should evaluate HSM/KMS auto-unseal or Shamir seal custody and hardened host key management.
- **Identity & Privilege Separation:** Preserve the strict separation between technical diagnostic identities (`golden-test`) and hospital administration (`hospital-admin`), and never expose Keycloak `/admin/`, databases, Kafka, Flink, or internal EIP endpoints on public ingress.
- **Anti-Leakage Financial Guards:** All O3 cash collection runs server-side as the matched human `OdooActor` (zero browser-to-Odoo traffic); discounts and refunds enforce maker-checker separation of duties guarded by non-forgeable in-process Python `object()` sentinels.
- **Third-Party Components:** Vulnerabilities originating strictly in upstream projects (OpenMRS, Odoo, SENAITE, Orthanc, Superset, Keycloak, OpenBao) should also be reported through their respective upstream security channels.
