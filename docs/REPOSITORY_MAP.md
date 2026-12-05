# SEKMET HIS — Repository Structure Map

SEKMET HIS is a **100% source-built Hospital Information System monorepo** organized into three explicit tiers so contributors, hospital IT teams, and auditors can immediately distinguish **original SEKMET engineering** from **modernized upstream foundations** and **retained non-assembled directories**.

---

## Tier 1 — Original SEKMET Engineering (Built for Real Hospital Operations)

These directories contain original SEKMET code, custom modules, financial/IAM contracts, build orchestration, and verification tooling (licensed under **GNU AGPL-3.0-or-later**, except `platform/openmrs-module-sekmet-authority/` under **MPL-2.0 with Healthcare Disclaimer**):

| Directory / Path | Purpose & Original Engineering |
|---|---|
| `erp/srx-addons/srx_hospital_finance/` | **Hospital Revenue Cycle & Cash-Clinic ERP Addon (Odoo 17):** 3 concurrent POS cash desks, server-only pricing, upfront patient deposits (`srx.patient.deposit`), maker-checker discounts & refunds (part of **10 non-forgeable Python `object()` sentinels** across the hospital finance & claims addons guarding discounts, refunds, cash payments, package totals, requisitions, location mappings, and occupancy lines), runtime-editable Hospital Tariff (`NO_UPDATE` seeds), care packages, elapsed-time UTC-second bed charging (`srx.bed.occupancy`), completed-procedure doctor fee accruals, FEFO clinical dispensing & delivered-quantity invoicing, shortage self-healing retry queue. |
| `erp/srx-addons/srx_hospital_claims/` | **Offline-Capable Internal Insurance Claims Engine (Odoo 17):** 9-state claim lifecycle, eligibility & pre-authorization checks, FHIR R4 `Claim`/`CommunicationRequest` snapshots, and race-free Gregorian annual-limit locks (`FOR UPDATE NOWAIT`). |
| `erp/srx-addons/srx_l10n_eg_ereceipt/` | **Fiscal eReceipt Preparation Addon (Odoo 17):** Savepoint-protected deterministic UUIDv5 + SHA-256 canonical JSON preparation for paid POS orders (external submission disabled by default). |
| `platform/sekmet-authority-portal/` | **Stateless Hospital IT & Staff Authority Portal:** Server-rendered bilingual (EN/AR RTL) staff provisioning, role assignment across 40 hospital jobs / 24 departments, access-model templates, and app launcher (Keycloak remains sole durable identity store). |
| `platform/openmrs-module-sekmet-authority/` | **OpenMRS Authority Projection Module (MPL-2.0 HD):** Projects Keycloak-governed hospital roles and department/workplace attributes cleanly into OpenMRS native security without shadow tables. |
| `platform/sekmet-keycloak-audit/` | **Keycloak 26 Cryptographic Delegated-Audit SPI:** Java 17 JPA event provider signing `X-Sekmet-Delegation` actor attribution across portal-driven Keycloak Admin API mutations. |
| `contracts/` | **Executable Architecture & Domain Contracts:** `sekmet-iam/` (40 hospital jobs, 24 bilingual departments, matrix & projections), `hospital-finance.yaml` & `hospital-finance-inventory.json`, `deployment-secrets.yaml` (OpenBao KV v2 schema), `fhir-clinical-exchange-capability.json`, `arabic-localization-coverage.yaml`, `ozone-protected-boundaries.yaml`. |
| `deploy/` *(excluding upstream `env-substitution` & `restic-compose-backup`)* | **Reproducible Release Lifecycle & Build Engine:** `srx-compose.sh` (detached Git worktree snapshots, exact `inputDigest` unit reuse, selective Compose reuse, automated convergence), `build/` (parallel BuildKit bake & Maven/O3/Orthanc Dockerfiles), `compose/` (service overlays), `secrets/` & `secrets-control.sh` (OpenBao static auto-unseal & fresh-host bootstrap), `branding/` (unified bilingual portal, `/legal_sources`, `i18n.js`), `golden.env` & `site.env.example`. |
| `tools/` | **Build Acceleration, Verification & Static CI (51 Gates):** `maven-cache-lineage.py` (dependency-aware selective `-pl` reactor), `srx-gc.sh` (exact-graph BuildKit GC), `application-component-graph.py` (component lock & dependency graph verifier), `openbao-secrets.py`, `run-static-ci.py`, `check-browser-branding.py`, `check-arabic-localization.py`, `check-hospital-finance-contract.py`, `sekmet-iam.py` / `test-sekmet-iam.py`, `check-seed-data.py`, and runtime verifiers. |
| `analytics/superset-sso/` | **Apache Superset 4 SSO, Arabic/RTL & Security Patch Series:** 7-patch OIDC role projection, Ant Design RTL `ConfigProvider`, and automated datasource reconciliation. |

---

## Tier 2 — Modernized Upstream Foundations (Explicit Attribution)

Every upstream component below retains its original copyright, authorship, and license (see [`NOTICE`](../NOTICE), [`THIRD_PARTY_LICENSES.md`](../THIRD_PARTY_LICENSES.md), and [`import-manifest.csv`](../import-manifest.csv)). SEKMET compiles all of them from source and adds targeted clinical, localization, Java 17, and performance patches:

| Directory | Upstream Project(s) & License | Key SEKMET Modernization & Integration Work |
|---|---|---|
| `platform/` | **OpenMRS Core 2.8.8 & 35 OMODs** (`MPL-2.0-with-HD`; `bedmanagement`: `AGPL-3.0`) | 30-round Java 17 & Core 2.8.8 qualification (280 failing classes → 0 unexpected failures); XStream 1.4.21/ByteBuddy & Liquibase 4.32 fixes; `openmrs-module-erp` O3 Cashier Desk (`OdooActor`); `openmrs-module-initializer` native `bedtypes`/`beds` CSV loaders; `openmrs-module-fhir2` STAT urgency & `DeclaredRevIncludesInterceptor`; `openmrs-module-appointments` conflict locking & provider schedules. |
| `frontend-o3/` | **OpenMRS 3 (O3) Micro-Frontends** (`MPL-2.0-with-HD`) | Yarn 4.10.3 + Turbo 2.9.14 5-way parallel builds & parallel tarball packing; production import-map memoization (`18 → 1` fetch, `-52.6%` startup latency); O3 Cashier Desk & Bedside MAR workflows; 1,939 newly authored Arabic MSA translations + RTL polish; retired 4 dead legacy OWAs. |
| `erp/` | **Odoo 17 Community** (`LGPL-3.0`) + **7 OCA Repos & Addons** (`AGPL-3.0`) | Repinned Odoo 17.0 **3,180 commits** forward to upstream with clean 7-line `post_startup_hook` patch; batched `odoo-initializer` SQL `IN` chunking (`1,000`-pair chunks for 26,420 drugs); 1,772 Arabic fixes (incl. 432 ETA codes). |
| `lab/` | **SENAITE LIMS & Plone** (`GPL-2.0`) | Send-out custody & `ExternalReportRestoreGuard` (post-dispatch PDF upload enforcement); `ShowPrices` disabled so Odoo is sole tariff owner; `is_rtl()` Arabic RTL layout; OIDC auth via `ftw.oidcauth`. |
| `imaging/` | **Orthanc 1.13 PACS + 11 Plugins + OHIF 3.13.10 + VolView 4.5.1 + Stone WASM + Online3DViewer 0.18.0** (`GPL-3.0` / `AGPL-3.0` / `MIT` / `Apache-2.0`) | Unified Debian 13 (`trixie`) + `emsdk 6.0.10` build; shared `OrthancFramework` ABI producer (`1,838 → 149` Ninja actions, `99.90%` Stone ccache); purged >147k lines of legacy static-stack code & 14 dormant repos; Keycloak `orthanc-auth-service` integration. *(Viewers are investigational/non-diagnostic.)* |
| `integration/` | **Ozone EIP, Apache Camel Routes & `fhir-odoo`** (`MPL-2.0`; `odoo-java-client`: `Apache-2.0`) | Source-closed `openmrs-eip` & `odoo-java-client`; FEFO pharmacy & supply dispensing CDC routes; `fhir-odoo` N+1 fix (`355 → 1` RPC) & rate-limited `POST _search` facades; `eip-openmrs-orthanc` bidirectional Worklist + `/changes` cursor loop. |
| `analytics/` | **Apache Superset 4.0.1, Ozone Analytics Flink/Kafka/Debezium** (`Apache-2.0`; `debezium-timestamp-converter`: `GPL-2.0`) | Hardened Debezium (excluding Odoo `base_import_` tables that caused 8.3 MB Kafka crashes); 1-year Kafka retention; PHI-minimized imaging/clinical streaming facts. |
| `ozone/` | **Ozone HIS Distro, Compose & Demo Data** (`MPL-2.0`; `keycloak-user-migration-helper`: `ISC`) | 10 bilingual outpatient clinics, 100 inpatient beds + 6 nursery cots + 6-station Hemodialysis, 175 localized OpenMRS Locations, 26,420 offline packaged Egyptian drugs, 14-digit National ID & 365-district Address Hierarchy template, 80-service Hospital Tariff, Keycloak 26 themes & realm config, origin gzip nginx config. |
| `reporting/` | **OpenMRS Reporting Modules** (`MPL-2.0-with-HD`) | Repinned & verified on OpenMRS Core 2.8.8 / Java 17 (`reportingui`, `commonreports`, `reportingcompatibility`, `patientsummary`). |
| `security/openbao/` | **OpenBao 2.6.1** (`MPL-2.0`) | Source-built single-binary secret authority for static auto-unseal and AppRole materialization. |
| `testing/` | **Ozone E2E/IT & SEKMET Static Contract Gates** (`MPL-2.0` / `AGPL-3.0-or-later`) | `test-catalog.yaml` & 51 static verification gates; Playwright diagnostics; Orthanc & build-snapshot preflights. |

---

## Tier 3 — Retained Non-Assembled Directories

These upstream directories are preserved in the source tree for reference or optional future integration, and are **excluded from the active hospital Docker/Maven release assembly** (enforced by `deploy/application-component-lock.json` and `tools/application-component-graph.py`):

| Directory | Status | Notes |
|---|---|---|
| `mobile/openmrs-contrib-android-client/` | **Not assembled** | Source-pinned upstream OpenMRS Android client retained for offline mobile research; not built by `srx-compose.sh`. |
| `integration/openmrs-dbsync/` | **Not wired** | Upstream Debezium consumer retained for reference only; explicitly blocked from running alongside Ozone EIP to avoid MariaDB binlog server-ID collisions. |
| `integration/eip-analytics-dhis2/` | **Optional / inactive** | Upstream DHIS2 export route; not wired into the default hospital Compose topology. |
| `integration/eip-hcwathome-openmrs/` | **Optional / inactive** | Upstream teleconsultation route; not enabled in default hospital Compose topology. |
| `ozone/ozone-docker-embedded/` | **Reference only** | Upstream embedded Compose reference; production & evaluation deployments use `deploy/srx-compose.sh`. |
| `ozone/ozone-docs/` | **Reference only** | Upstream Ozone documentation snapshot. |

---

*For the full technical breakdown and verified benchmarks, see [`docs/ENGINEERING_HIGHLIGHTS.md`](ENGINEERING_HIGHLIGHTS.md). For the interactive visual system graph of every service, mount, and dependency, open [`docs/architecture/system-graph.html`](architecture/system-graph.html).*
