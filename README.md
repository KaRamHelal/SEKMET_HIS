<p align="center">
  <img src="visual_assets/github-social-preview.png" alt="SEKMET HIS — Open-Source Hospital Information System Built for Developing-Country Hospitals" width="100%" />
</p>

<p align="center">
  <a href="https://github.com/KaRamHelal/SEKMET_HIS/actions/workflows/static-ci.yml"><img src="https://github.com/KaRamHelal/SEKMET_HIS/actions/workflows/static-ci.yml/badge.svg" alt="Static CI" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-AGPL--3.0--or--later-C99018?style=flat-square" alt="License: AGPL-3.0-or-later" /></a>
  <img src="https://img.shields.io/badge/Core-OpenMRS%203%20(Java%2017)%20%2B%20Odoo%2017-071F45?style=flat-square" alt="OpenMRS 3 (Java 17) + Odoo 17" />
  <img src="https://img.shields.io/badge/Diagnostics-SENAITE%20%2B%20Orthanc%201.13-071F45?style=flat-square" alt="SENAITE + Orthanc 1.13" />
  <img src="https://img.shields.io/badge/Bilingual-EN%20%2F%20AR%20RTL-1D4ED8?style=flat-square" alt="Bilingual EN / AR RTL" />
</p>

<p align="center">
  <a href="#why-sekmet-his-original-sekmet-engineering-first">Why SEKMET</a> &middot;
  <a href="#system-architecture">Architecture</a> &middot;
  <a href="#repository-structure-sekmet-engineering-first-upstream-foundations-second">Repo Map</a> &middot;
  <a href="#how-sekmet-his-compares">Comparison</a> &middot;
  <a href="#quick-start-build--deploy-from-source">Quick Start</a> &middot;
  <a href="docs/BUILD_AND_DEPLOY_FLAGS.md">Build &amp; Deploy Flags</a> &middot;
  <a href="#frequently-asked-questions-faq">FAQ</a> &middot;
  <a href="#نظرة-عامة-بالعربية-sekmet-his--نظام-معلومات-مستشفيات-مفتوح-المصدر">العربية</a>
</p>

# SEKMET HIS — Open-Source Hospital Information & Management System (HIS / HMS)

**SEKMET HIS** is a standalone, **self-hosted**, **100% source-built**, bilingual (**English & Arabic RTL**) open-source **Hospital Information System (HIS)** and **Hospital Management System (HMS / HMIS)** uniting **EMR/EHR, Cash-First Outpatient & Inpatient Billing, Pharmacy FEFO Inventory, LIMS, PACS, Analytics, and Role-Based IAM** into one reproducible, zero-license-fee hospital platform.

Built specifically for the operational realities of **50–250 bed general hospitals in developing countries and low- and middle-income settings (MENA, Africa, South Asia, Latin America)**—where walk-in cash clinics, frequent tariff updates, power/WAN disruptions, pharmacy shortages, and zero commercial-PACS budgets are everyday realities—SEKMET HIS stands on modernized, explicitly credited upstream open-source foundations (**OpenMRS Core 2.8.8 / O3**, **Odoo 17 Community**, **SENAITE LIMS**, **Orthanc 1.13 PACS**, **Apache Superset 4**, **Keycloak 26**, **OpenBao 2.6**, and **Ozone EIP**) while delivering months of original hospital, financial, governance, localization, and build-performance engineering.

> **Important Clinical Notice:** SEKMET HIS and its included imaging viewers (OHIF Viewer, VolView, Stone Web Viewer) are distributed **AS IS** as open-source workflow software and are **not FDA/CE-cleared or certified medical devices**. See [Clinical & Medical Device Disclaimer](#clinical--medical-device-disclaimer).

---

## Why SEKMET HIS? (Original SEKMET Engineering First)

Upstream open-source health stacks are extraordinary building blocks, yet deploying them as a live general hospital exposes critical gaps: no walk-in cash desk inside O3, no anti-leakage discount/refund approvals, no multi-department inpatient/hemodialysis/ED operations, no hospital job roles, slow serial builds that fetch mutable binaries, and fragmented Java/Debian toolchains.

SEKMET HIS solves those operational and engineering challenges directly in source code:

### 1. Cash-First Outpatient Clinics & Anti-Leakage Hospital Finance (`erp/srx-addons/srx_hospital_finance/`, `erp/srx-addons/srx_hospital_claims/`, `erp/srx-addons/srx_l10n_eg_ereceipt/`)
- **Walk-In Cash Desk Directly Inside OpenMRS O3:** Checking a patient into any outpatient specialty clinic creates a billable consultation `ServiceRequest` on one hospital-root visit supporting **multiple separately priced clinic services per visit**. Cashiers collect cash across **3 concurrent Odoo POS desks** directly inside O3 (`openmrs-module-erp` → `OdooActor` running `with_user(actor)`—**zero browser-to-Odoo traffic**).
- **Tamper-Proof, Server-Only Pricing:** O3 never supplies a price (`collect-cash` sends only `{commandId, serviceRequestUuid}`). Advisory locks + `unique(command_id)` guarantee idempotent receipts on unstable hospital networks.
- **Upfront Patient Deposits & Maker-Checker Controls:** `srx.patient.deposit` handles cash prepayments backed by native inbound `account.payment` records. `srx.discount.request` and `srx.refund.request` enforce strict separation of duties (`requester != approver`, Finance Officer payout-only); across the hospital finance & claims addons, **10 non-forgeable in-process Python `object()` sentinels** guard discounts, refunds, cash payments, care-package totals, stock requisitions, location mappings, and bed-occupancy lines against remote RPC spoofing.
- **Single Runtime-Editable Hospital Tariff:** 80 seeded hospital services priced via one Odoo `Hospital tariff` (`NO_UPDATE` seeds, zero `list_price` fallback). Finance updates prices live during inflation and O3 reflects them immediately with **zero rebuild**.
- **Atomic FEFO Pharmacy Dispensing & Delivered-Quantity Invoicing:** Debezium CDC watches `medication_dispense` and `medical_supply_dispense`, selects stock by **FEFO** (excluding expired, removal-due, quarantined, and reserved lots), bills strictly for **delivered quantities** (never charging patients for short-dispensed drugs), and auto-retries shortages every 30s once stock arrives.
- **Full Revenue Cycle Without Clearinghouse Lock-In:** Care packages, exact UTC-second elapsed-time bed occupancy charging (`srx.bed.occupancy`), completed-procedure doctor fee accruals, **offline-capable 9-state internal insurance claims** (`srx_hospital_claims` with `FOR UPDATE NOWAIT` annual-limit locks), and deterministic fiscal eReceipt preparation (`srx_l10n_eg_ereceipt`, external transmission off by default).

### 2. Real Multi-Department Hospital Clinical Operations
- **10 Bilingual Outpatient Specialty Clinics:** Internal Medicine, General Surgery, Pediatrics, OB/GYN, Orthopedics, Cardiology, ENT, Ophthalmology, Dermatology, and Dental—unified across OpenMRS Location, Speciality, Appointment Service, Walk-In Queue, and Odoo Tariff.
- **100 Inpatient Beds + 6 Nursery Cots + 6-Station Hemodialysis Unit:** 87 rooms across Medicine (28), Surgery & Orthopedics (28), OB/GYN (20), Pediatrics (16), Adult ICU (8), and Newborn Nursery (6) loaded via **native occupancy-preserving Initializer `bedtypes`/`beds` CSV domains**. Hemodialysis (`HD-S01`–`HD-S06`) is modeled as `Appointment Location`s so inpatients keep their ward bed during dialysis.
- **Zero-New-OMOD Bedside MAR:** 24-hour Medication Administration Record timeline, 1-click 5-Rights modal, coded non-administration reasons, and live `Due Soon`/`Overdue` ward bed-card badges built purely on native OpenMRS `Encounter` + order-linked `Obs`.
- **Care-First 24/7 Emergency Department & End-to-End STAT Urgency:** Walk-in & unidentified ("unknown") patient arrival never blocked on prepayment; fixed 3-level acuity sorting; 7 native dispositions; and `ServiceRequest.priority=stat` propagated end-to-end into SENAITE (`Priority=1`) and Orthanc Worklists (`STAT`).
- **Off-Site Send-Outs, Downtime Resilience & Low-Bandwidth Operation:** SENAITE send-out custody guard blocks sample restoration until a post-dispatch **External Laboratory Report PDF** is uploaded; OpenMRS `@openmrs/esm-laboratory-app` stays available for bedside POCT & downtime fallback; **26,420 offline packaged Egyptian drugs**; **14-digit National ID & 365-district Arabic Address Hierarchy** template; **94.6% CSS (3.38 MB → 182 KB)** & **78.0% Odoo JS (4.69 MB → 1.03 MB)** origin gzip; **zero external CDN, telemetry, or remote font calls**.

### 3. Multithreaded, Content-Addressed Source Builds & Runtime Speed
- **Parallel Maven Reactor (`-T 4` Mandatory):** Diagnosed and fixed a pathological `-T 4` Shade deadlock (42m stall / 14 GB cancelled writes) via **Shade 3.6.2** + **Maven 3.9.16 / Resolver 1.9.27** on **Temurin Java 17**. Dependency-aware selective `-pl` lineage (`tools/maven-cache-lineage.py`) cuts 245-module builds from **25.7 min serial → 14m12s cold T4 → 2m45s warm → 0s reused** (no-op prep **45.8s → 3.4s**).
- **5-Way Parallel O3 Frontend Builds:** `Yarn 4.10.3` + `Turbo 2.9.14` (concurrency 5), split manifest-only `frontenddeps` context (`31.7s → 13.7s`), bounded parallel `npm pack` worker pool (form-entry **74.8s → 20.8s**), persistent Angular AOT cache, and production source-map suppression.
- **Orthanc Shared-ABI & WASM Acceleration:** Single `OrthancFramework/SharedLibrary` producer (**1,838 → 149** Ninja actions), uniform `ninja -j6`, **99.90% Stone WASM ccache hit rate**: Orthanc Server **1,538s → 101.8s**, OHIF **1,233s → 1.5s**, VolView **630s → 0.2s**.
- **Exact-Graph BuildKit GC & Zero-Manual-Step Convergence:** Detached Git worktree snapshots, exact `inputDigest` unit reuse (17 unchanged units in **24s**), selective Compose container reuse (**30/34 reused**), and exact-graph BuildKit GC (`tools/srx-gc.sh`, **116.03 GiB** reclaimed with 100% cache preservation).
- **Runtime Latency & N+1 Fixes:** O3 production import-map memoization (**18 → 1** fetch) + origin gzip cut fresh-Chrome Clinical-to-Location startup **9.48s → 4.49s (-52.6%)**; batched `fhir-odoo` lookup (**355 → 1 RPC**); chunked `odoo-initializer` SQL `IN` (`1,000`-pair chunks for 26,420 drugs).

### 4. Platform Modernization (Java 17, OpenMRS 2.8.8, Orthanc 1.13, Odoo 17, Superset 4)
- **OpenMRS Core 2.8.8 / Java 17 Repin (30 Qualification Rounds):** Converged 40 module trees from 20 legacy targets (`1.9.4`–`2.4.x`) and **280 failing test classes → 0 unexpected failures**, fixing 10+ live bugs (XStream 1.4.21 + Hibernate 5.6 ByteBuddy proxies, Liquibase 4.32, Servlet 4.0.1, `ProviderRole` clash, `idgen` `char(38)` UUID).
- **Orthanc 1.13.0 Unified Debian 13 (`trixie`) PACS + 11 Plugins:** Unified CPython 3.13, OpenSSL 3.5.7, `emsdk 6.0.10`, and 10 upgraded WASM libraries; purged **>147,000 lines** of static-stack code & 14 dormant repos (357/357 Orthanc tests passing).
- **Odoo 17.0 Upstream Repin (+3,180 commits)** + 7 OCA repos, source-closed `openmrs-eip` & `odoo-java-client`, Superset 4.0.1 SSO/RTL patches, Debezium/Kafka crash fixes, and purge of **15,655 files (307 MiB)** of unused ERPNext/OpenELIS plus 4 dead OWAs (3 EOL Node toolchains).

### 5. Hospital IAM (`SEKMET Authority`), Delegated Audit & Bilingual Arabic/RTL
- **40 Hospital Job Roles Across 24 Bilingual Departments (`contracts/sekmet-iam/`):** Stateless server-rendered bilingual Authority Portal (`platform/sekmet-authority-portal/`) + **Keycloak 26 Java 17 JPA Delegated-Audit SPI** (`platform/sekmet-keycloak-audit/`) signing `X-Sekmet-Delegation` actor attribution on every admin mutation + OpenBao 2.6.1 static auto-unseal secret custody.
- **Honest Arabic / RTL Attribution:** Combines **SEKMET-authored Arabic localization** (**1,939** new O3 MSA translations, **1,772** Odoo refinements incl. 432 ETA codes, **175 fail-closed localized OpenMRS Locations**, bilingual portal pages, SENAITE/LegacyUI/Superset RTL wiring, and single cross-surface `sekmet-language=en|ar` cookie + RP logout) with **inherited upstream Arabic catalogs** from Odoo S.A./OCA (~32k `ar.po` strings), OpenMRS, SENAITE/Plone, Apache Superset, and Keycloak.

*Full architectural mechanisms and benchmark evidence: [**`docs/ENGINEERING_HIGHLIGHTS.md`**](docs/ENGINEERING_HIGHLIGHTS.md) · Interactive architecture map: [**`docs/architecture/system-graph.html`**](docs/architecture/system-graph.html) · Complete CLI & env flag reference: [**`docs/BUILD_AND_DEPLOY_FLAGS.md`**](docs/BUILD_AND_DEPLOY_FLAGS.md).*

---

## System Architecture

```mermaid
flowchart LR
  subgraph Secrets["Secrets Authority"]
    Bao["OpenBao 2.6.1<br/>KV v2 · Static Auto-Unseal"]
  end

  subgraph Edge["Edge & Unified Identity — Bilingual EN / العربية RTL"]
    Proxy["Nginx TLS Proxy<br/>Origin Gzip · Single Language Cookie"]
    Portal["SEKMET Authority Portal<br/>40 Hospital Roles · 24 Depts"]
    KC["Keycloak 26 + Delegated Audit SPI<br/>OIDC SSO · X-Sekmet-Delegation"]
  end

  subgraph Clinical["Clinical Care & Walk-In Cash Desk"]
    O3["OpenMRS 3 SPA + Core 2.8.8 (Java 17)<br/>10 Clinics · 106 Beds · 6-Station HD · MAR · ED STAT<br/>O3 Cashier Desk (OdooActor — 0 browser→Odoo calls)"]
  end

  subgraph EIP["Ozone EIP / Debezium CDC Backbone"]
    EipOdoo["eip-odoo-openmrs<br/>Orders · FEFO Dispense · Beds · Fees"]
    EipLab["eip-openmrs-senaite<br/>STAT Orders · Send-Out PDFs"]
    EipPacs["eip-openmrs-orthanc<br/>Worklists STAT · /changes Cursor"]
    FhirOdoo["fhir-odoo Bridge<br/>Rate-Limited POST _search Facade"]
  end

  subgraph CoreApps["Operational Backends"]
    Odoo["Odoo 17 + 7 OCA + SRX Finance/Claims/eReceipt<br/>3 POS Desks · Live Tariff · Maker-Checker · FEFO"]
    Senaite["SENAITE LIMS<br/>Send-Out Custody · PDF Guard"]
    Orthanc["Orthanc 1.13 PACS + 11 Plugins<br/>OHIF · VolView · Stone · WSI · Worklists"]
    Analytics["Debezium → Kafka → Flink → Superset 4<br/>PHI-Minimized Hospital Dashboards"]
  end

  Bao -.->|"0600 transient env"| Edge
  Bao -.->|"0600 transient env"| CoreApps
  Proxy --> Portal & KC & O3 & Odoo & Senaite & Orthanc & Analytics
  Portal --> KC
  O3 <-->|"FHIR R4 / REST"| FhirOdoo --> Odoo
  O3 <--> EipOdoo <--> Odoo
  O3 <--> EipLab <--> Senaite
  O3 <--> EipPacs <--> Orthanc
  O3 & Odoo --> Analytics
```

---

## Repository Structure (SEKMET Engineering First, Upstream Foundations Second)

SEKMET HIS cleanly separates original SEKMET code from modernized upstream foundations and retained non-assembled directories (see [**`docs/REPOSITORY_MAP.md`**](docs/REPOSITORY_MAP.md) for the complete breakdown):

| Tier | Directories | Ownership & Role |
|---|---|---|
| **Tier 1 — Original SEKMET Engineering** | `erp/srx-addons/srx_hospital_finance/`, `erp/srx-addons/srx_hospital_claims/`, `erp/srx-addons/srx_l10n_eg_ereceipt/`, `platform/sekmet-authority-portal/`, `platform/openmrs-module-sekmet-authority/`, `platform/sekmet-keycloak-audit/`, `contracts/`, `deploy/` *(excluding upstream `env-substitution` & `restic-compose-backup`)*, `tools/`, `analytics/superset-sso/` | Cash-first hospital ERP & claims, Authority Portal, cryptographic Keycloak audit SPI, 40-job IAM & finance contracts, multithreaded source-build/release orchestrator, OpenBao lifecycle, 51 static CI gates. |
| **Tier 2 — Modernized Upstream Foundations** | `platform/` (OpenMRS Core 2.8.8 & 35 OMODs), `frontend-o3/` (O3 MFEs), `erp/` (Odoo 17 + 7 OCA repos), `lab/` (SENAITE LIMS), `imaging/` (Orthanc 1.13 + 11 plugins + OHIF/VolView/Stone/Online3DViewer), `integration/` (Ozone EIP + `fhir-odoo`), `analytics/` (Superset 4 + Kafka/Flink/Debezium), `ozone/` (Distro & hospital metadata), `reporting/`, `security/openbao/`, `testing/` | 133 source-pinned upstream components retaining their original copyright and licenses, modernized to Java 17 / Debian 13 / parallel builds and wired into one cohesive hospital system. |
| **Tier 3 — Retained Non-Assembled** | `mobile/openmrs-contrib-android-client/`, `integration/openmrs-dbsync/`, `integration/eip-analytics-dhis2/`, `integration/eip-hcwathome-openmrs/`, `ozone/ozone-docker-embedded/`, `ozone/ozone-docs/` | Preserved upstream reference trees excluded from the active hospital assembly (`deploy/application-component-lock.json`). |

---

## How SEKMET HIS Compares

A factual comparison of **SEKMET HIS** against widely used open-source hospital platforms (**Bahmni**, **Ozone HIS**, **OpenEMR**, **GNU Health**, and **ERPNext Healthcare**) for 50–250 bed general hospitals:

| Capability | **SEKMET HIS** | **Ozone HIS (Upstream)** | **Bahmni** | **OpenEMR** | **GNU Health / ERPNext Healthcare** |
|---|---|---|---|---|---|
| **Primary Scope** | **Full self-hosted hospital HIS / HMS** (EMR + Cash ERP + Lab + PACS + BI + IAM) | Modular FHIR interoperability starter ecosystem | Turnkey low-resource HIS on OpenMRS + Odoo | Outpatient ambulatory EHR & practice billing | Population health HIS (GNU Health) / ERP-first clinic & hospital module (ERPNext) |
| **Walk-In Cash Clinics Inside EMR + Multi-Desk POS** | **Built-in** (O3 Cashier Desk, 3 concurrent Odoo POS desks, `OdooActor`, server-only pricing, deposits) | Not included | Separate Odoo billing screen | Clinic billing / clearinghouse focus | ERP billing (no integrated O3 clinical cashier) |
| **Anti-Leakage Discounts, Refunds & Live Tariff** | **Built-in** (maker-checker + 10 non-forgeable sentinels + runtime-editable tariff) | Not included | Standard Odoo permissions | Basic practice adjustments | Standard ERP permissions |
| **Hospital Departments (Clinics, Beds, Dialysis, MAR, ED STAT)** | **Built-in** (10 clinics, 106 beds/cots, 6-station Hemodialysis, bedside MAR, care-first ED STAT) | Demo clinic only | Wards/beds & OPD supported | Primarily outpatient clinics | Wards/beds supported (varies by setup) |
| **FEFO Pharmacy & Delivered-Quantity Invoicing** | **Built-in** (Debezium CDC + 30s shortage auto-retry + 26,420 packaged drugs) | Not included | Odoo inventory integration | Basic e-prescribing / dispensary | Stock/lot tracking in ERPNext |
| **Integrated PACS + Multi-Viewer Stack** | **Built-in** (unified Debian 13 Orthanc 1.13 + 11 plugins + OHIF, VolView, Stone, WSI, Worklists)* | Minimal / external | External dcm4chee / Orthanc | External PACS | External PACS |
| **40 Hospital Job Roles + Delegated Keycloak Audit & OpenBao** | **Built-in** (SEKMET Authority Portal + Keycloak 26 JPA audit SPI + OpenBao auto-unseal) | Keycloak SSO (no hospital job catalog) | Manual per-app roles | Native PHP RBAC | Native Tryton / Frappe RBAC |
| **Unified Arabic (RTL) & English Across Every App** | **Built-in** (single `sekmet-language` cookie across all 6 surfaces + 175 localized locations) | Partial / uneven | Partial | Partial Arabic RTL | Good Arabic RTL in ERPNext; partial in GNU Health |
| **100% Source-Built, Parallel & Offline-Friendly** | **Yes** (Java 17 / OpenMRS 2.8.8, `-T 4` Maven, 5-way Turbo, 0 runtime CDN calls) | Fetches prebuilt artifacts | Multi-image orchestration | LAMP / Docker | Python / Frappe bench |

*\*Included radiology viewers (OHIF, VolView, Stone) are open-source investigational viewers and are not FDA/CE-cleared diagnostic medical devices.*

---

## Quick Start (Build & Deploy From Source)

### Host Prerequisites
- **OS & Access:** Linux x86_64 host with **root / `sudo` access** (for `/opt/srx-his-state`, `/opt/srx-his-secrets-state`, `/run/srx-his`, and systemd boot units).
- **Hardware:** Recommended **8+ vCPU**, **32+ GB RAM** (full 34-container hospital stack including OpenMRS, Odoo, SENAITE, Orthanc, Kafka, Flink, Superset, Keycloak), and **150+ GB free SSD** (BuildKit + Maven/Node/C++ caches + container volumes).
- **Tooling:** Docker Engine + Docker Compose v2 + Docker Buildx, Git, Python 3.10+, `jq`, `curl`, `flock`.

### Step-by-Step First Deployment

1. **Clone the repository:**
   ```bash
   git clone https://github.com/karamhelal/SEKMET_HIS.git /opt/sekmet-his
   cd /opt/sekmet-his
   ```

2. **Configure your domain and mode in gitignored `deploy/site.env`** *(never edit tracked `deploy/golden.env`, because `srx-compose.sh` enforces a clean Git worktree before building immutable release snapshots)*:
   ```bash
   cp deploy/site.env.example deploy/site.env
   # Edit deploy/site.env with your hospital hostnames, TIMEZONE, and DEMO=true|false
   ```

3. **Provision TLS certificates & host DNS** for your configured hostnames — use a wildcard (`*.hospital.example.org`) or SAN certificate covering every hostname in `deploy/site.env` (Let's Encrypt, internal hospital CA, or Origin CA) in gitignored `deploy/tls/`:
   ```bash
   mkdir -p deploy/tls
   cp /path/to/fullchain.pem deploy/tls/sekmet-origin.crt
   cp /path/to/privkey.pem   deploy/tls/sekmet-origin.key
   chmod 0600 deploy/tls/sekmet-origin.key
   ```
   Ensure your configured hostnames resolve from the deployment host (DNS or `/etc/hosts`), and if you use an internal hospital CA, install its root certificate into the host OS trust store so post-activation HTTPS verification succeeds.

4. **Run the first cold source build, OpenBao bootstrap, and full convergence** (as root):
   ```bash
   sudo bash deploy/srx-compose.sh build --cold
   ```
   What this single command executes automatically:
   - Generates a fresh 32-byte OpenBao static seal key, initializes OpenBao, generates all declared KV v2 deployment secrets and AppRole custody, revokes the initial root token, and materializes `/run/srx-his/secrets/application.env` (`0600`).
   - Compiles OpenMRS modules (`-T 4`), O3 micro-frontends (Turbo 5-way), Odoo + custom addons, SENAITE, Orthanc 1.13 + 11 plugins + viewers, Superset 4, Keycloak SPI, and OpenBao from source.
   - Starts and converges all services, applies migrations, reconciles Keycloak/Odoo/SENAITE/Superset state, and runs post-activation readbacks.
   - *Tip:* To disable Orthanc PACS on smaller hosts, set `ENABLE_ORTHANC=false` in `deploy/site.env`. To test the build rapidly without the OCL dictionary and 26,420-drug catalogue, run `sudo bash deploy/srx-compose.sh build --cold --skip-content`. For every CLI flag, subcommand, `build-check` target, GC threshold, and environment variable, see [**`docs/BUILD_AND_DEPLOY_FLAGS.md`**](docs/BUILD_AND_DEPLOY_FLAGS.md).

5. **Sign in (Evaluation vs. Production):**
   - **Fast Evaluation (`DEMO=true`, default):** Open `https://<SEKMET_PORTAL_HOSTNAME>` — the Keycloak sign-in screen intentionally pre-fills the hospital admin test login (`sekmet-50`) for rapid post-deployment testing (`sekmettest` is also provisioned for technical diagnostics).
   - **Production Hardening (`DEMO=false`):** Before admitting real patients, set **`DEMO=false`** in `deploy/site.env` (disables login autofill and randomizes initial managed passwords on fresh bootstrap), rotate credentials, and back up `/opt/srx-his-secrets-state/openbao-recovery.key` and `openbao-static-seal.key` offline. See [**`SECURITY.md`**](SECURITY.md).

### Run Local Static CI Verification (No Docker Required)
```bash
python3 tools/run-static-ci.py
```
Runs all **51 static verification gates** (component lock, Maven parallel policy, OpenBao secret authority, browser branding, Arabic localization coverage, hospital finance contracts, IAM matrix, seed-data integrity, Orthanc build scope, and docs/links).

---

## Frequently Asked Questions (FAQ)

**Can a hospital run SEKMET HIS for cash-paying walk-in patients without health insurance or an external clearinghouse?**
Yes. Walk-in cash outpatient clinics are a primary design focus. Patients check into any of the 10 specialty clinics, pay cash directly at the O3 Cashier Desk backed by Odoo POS with tamper-proof server-side pricing and instant receipts, or place upfront deposits—with zero external clearinghouse required. Internal insurance claims (`srx_hospital_claims`) also run 100% locally inside Odoo.

**Does SEKMET HIS work offline or behind a hospital firewall with slow internet?**
Once container images are built from source, runtime operation makes **zero external CDN, telemetry, or remote font calls**, ships **26,420 packaged drugs** and the OCL concept dictionary locally, preserves bedside POCT/downtime lab workflows, uses durable Debezium binlog queues across power/network cuts, and compresses assets at nginx (`-94.6%` CSS, `-78.0%` Odoo JS).

**Is SEKMET HIS a fork of Ozone HIS?**
SEKMET HIS is distributed as its own standalone open-source project and repository built on modernized OpenMRS Core 2.8.8 / O3, Odoo 17 Community, SENAITE LIMS, Orthanc 1.13 PACS, Apache Superset 4, Keycloak 26, OpenBao 2.6, and Ozone HIS / Ozone EIP foundations—with full upstream credit and untouched upstream licenses for all 133 pinned components.

**How is Arabic / RTL supported?**
All 6 browser surfaces (Portal, Keycloak, OpenMRS O3 & LegacyUI, Odoo 17, SENAITE LIMS, Apache Superset) switch between English (LTR) and Arabic (RTL) from one shared `sekmet-language=en|ar` cookie set at login, backed by 1,939 SEKMET-authored O3 MSA translations, 1,772 Odoo Arabic refinements, 175 localized OpenMRS Locations, and inherited upstream Arabic catalogs.

**Does SEKMET HIS support FHIR R4 interoperability?**
Yes. SEKMET HIS exposes a profiled 24-resource FHIR R4 clinical exchange surface (`contracts/fhir-clinical-exchange-capability.json`) with qualified identifier systems, canonical SNOMED URIs (`http://snomed.info/sct`), `DeclaredRevIncludesInterceptor` stripping 39 broken HAPI `_revinclude`s, clean `OperationOutcome` passthrough, and a dedicated read-only `sekmet-partner` OAuth2 `client_credentials` identity (39 `Get` privileges, 0 write privileges).

**How are OpenMRS, Odoo 17, SENAITE LIMS, and Orthanc PACS synchronized?**
All cross-application writes flow exclusively through dedicated, source-built Apache Camel / Debezium EIP pairs (`eip-odoo-openmrs`, `eip-openmrs-senaite`, `eip-openmrs-orthanc`) backed by durable binlog offsets and retry queues—never ad-hoc browser calls or direct cross-database writes. Real-time O3 price/stock/invoice order hints flow through the rate-limited `openmrs-module-fhirproxy` → `fhir-odoo` `POST _search` read facade, and O3 cash collection runs server-side via `openmrs-module-erp` as the signed-in `OdooActor`.

**What is the difference between `DEMO=true` and `DEMO=false`?**
`DEMO=true` (default in `deploy/golden.env`) is designed for fast post-deployment testing and evaluation: Keycloak pre-fills the `hospital-admin` (`sekmet-50`) sign-in credentials on the login page, and both managed accounts (`sekmet-50` and `sekmettest`) use convenient evaluation credentials. Setting `DEMO=false` in `deploy/site.env` disables sign-in autofill completely and causes OpenBao `secrets bootstrap-fresh` / `secrets extend-generated` to generate and preserve 40-character cryptographically random passwords for both managed accounts across rebuilds (see [`SECURITY.md`](SECURITY.md)).

**How do I deploy SEKMET HIS on a brand-new Ubuntu server with my own domain?**
Copy `deploy/site.env.example` to gitignored `deploy/site.env` to set your hospital hostnames, `SERVER_SCHEME`, `DEMO=false` (for production), and optional `ENABLE_ORTHANC=true|false`. Place your TLS certificate and key at `deploy/tls/sekmet-origin.crt` and `deploy/tls/sekmet-origin.key`, then run `sudo bash deploy/srx-compose.sh build --cold` (which automatically bootstraps a fresh local OpenBao vault with unique secrets, builds all components from source, and converges the stack). See [`docs/BUILD_AND_DEPLOY_FLAGS.md`](docs/BUILD_AND_DEPLOY_FLAGS.md) for every CLI flag and environment variable.

**Are the included radiology viewers certified for primary clinical diagnosis?**
No. OHIF Viewer, VolView, and Stone Web Viewer are open-source viewers intended for investigational use, clinical review, research, and quality assurance—they are **not FDA-cleared or CE-marked diagnostic medical devices**.

---

## نظرة عامة بالعربية (SEKMET HIS — نظام معلومات مستشفيات مفتوح المصدر)

**سيكمت (SEKMET HIS)** هو **برنامج إدارة مستشفيات مفتوح المصدر** و**نظام معلومات مستشفيات (HIS / HMS)** متكامل ومستضاف ذاتياً (Self-Hosted) ومبني بالكامل من الشيفرة المصدرية، يجمع **السجل الطبي الإلكتروني (EMR / EHR)** مع **العيادات الخارجية والصيدلية والمخزون والمعمل والأشعة والحسابات والتحليلات**، ويدعم **اللغة العربية (RTL) والإنجليزية** أصلياً عبر جميع الواجهات — مصمم خصيصاً لاحتياجات **المستشفيات العامة (50–250 سريراً) في مصر والدول النامية ومنطقة الشرق الأوسط وشمال أفريقيا**.

### أبرز المزايا المصممة لواقع المستشفيات
- **العيادات الخارجية والدفع النقدي داخل السجل الطبي (O3 Cashier Desk):** تحصيل فوري عبر **3 نقاط بيع (Odoo POS)** متزامنة من داخل واجهة العيادات، تسعير آمن من الخادم فقط، تأمينات/دفعات مقدمة للمرضى، **اعتماد مزدوج (Maker-Checker)** للخصومات والاستردادات، وتعريفة مستشفى موحدة قابلة للتحديث المباشر دون إعادة بناء النظام.
- **أقسام المستشفى المتكاملة:** **10 عيادات خارجية تخصصية**، **100 سرير داخلي + 6 حضّانات**، **وحدة غسيل كلوي (6 محطات)** مستقلة عن أسرّة الأقسام الداخلية، **سجل إعطاء دواء بجانب السرير (Bedside MAR)**، و**قسم طوارئ 24/7** يعمل بمبدأ «الرعاية أولاً» مع أولوية **STAT** فورية للمختبر والأشعة.
- **صيدلية ومخزون بنظام FEFO:** صرف الدواء حسب الأقرب انتهاءً للصلاحية مع فوترة الكمية المصروفة فعلياً فقط، وإعادة محاولة تلقائية عند توفر الرصيد، مع **26,420 صنفاً دوائياً** مدمجاً محلياً للعمل دون اتصال.
- **مختبر (SENAITE LIMS) وأشعة (Orthanc 1.13 PACS):** إدارة التحاليل المرسلة لمختبرات خارجية بضمان رفع ملف PDF قبل الاستلام، ومنظومة PACS متكاملة بـ **11 إضافة** (OHIF وVolView وStone وWSI وWorklists) دون أي رسوم ترخيص لكل دراسة *(ملاحظة: العارضات للاستخدام الاستقصائي والمراجعة وليست أجهزة طبية معتمدة للتشخيص الأولي)*.
- **حوكمة وصلاحيات المستشفى:** **40 دوراً وظيفياً** موزعة على **24 قسماً ثنائي اللغة**، بوابة صلاحيات مستقلة، تدقيق تشفيري عبر **Keycloak 26**، وإدارة أسرار تلقائية عبر **OpenBao 2.6**.

للتفاصيل الهندسية الكاملة راجع [**`docs/ENGINEERING_HIGHLIGHTS.md`**](docs/ENGINEERING_HIGHLIGHTS.md) وخريطة المستودع [**`docs/REPOSITORY_MAP.md`**](docs/REPOSITORY_MAP.md).

---

## Upstream Attribution, Licensing & Clinical Disclaimer

### Licensing
- **Original SEKMET Code:** Licensed under **GNU AGPL-3.0-or-later** — see [`LICENSE`](LICENSE). Under AGPL-3.0 Section 13, complete Corresponding Source is publicly hosted at <https://github.com/karamhelal/SEKMET_HIS>.
- **OpenMRS Authority Module (`platform/openmrs-module-sekmet-authority/`):** Licensed under **MPL-2.0 with Healthcare Disclaimer** (`platform/openmrs-module-sekmet-authority/LICENSE`) for direct compatibility with OpenMRS Core.
- **Upstream Open-Source Components (133 Pinned Repositories):** Retain their exact original copyright, authorship, and licenses (MPL-2.0-with-HD, MPL-2.0, LGPL-3.0, AGPL-3.0, GPL-3.0, GPL-2.0, Apache-2.0, MIT, ISC). See [**`NOTICE`**](NOTICE), [**`THIRD_PARTY_LICENSES.md`**](THIRD_PARTY_LICENSES.md), and [**`import-manifest.csv`**](import-manifest.csv).

### Upstream Credits
SEKMET HIS is built on the remarkable work of the **OpenMRS**, **Ozone HIS (Mekom Solutions & contributors)**, **Odoo Community & OCA**, **SENAITE & Plone**, **Orthanc (UCLouvain / Osimis / Orthanc Team)**, **OHIF**, **Kitware (VolView)**, **Apache Superset / Kafka / Flink / Camel**, **Debezium**, **Keycloak**, and **OpenBao** communities.

### Clinical & Medical Device Disclaimer
SEKMET HIS is provided **"AS IS"**, without warranty of any kind, express or implied. It is **not** a certified or cleared medical device. Deploying hospitals and licensed healthcare professionals remain solely responsible for clinical diagnosis, treatment, medication verification, laboratory and imaging interpretation, patient safety, regulatory compliance, backups, and downtime procedures.

---

## Contributing & Security
- Contributions welcome — see [**`CONTRIBUTING.md`**](CONTRIBUTING.md).
- Report security issues privately via GitHub Security Advisories — see [**`SECURITY.md`**](SECURITY.md).
- Cite SEKMET HIS in research or deployments using [**`CITATION.cff`**](CITATION.cff).
