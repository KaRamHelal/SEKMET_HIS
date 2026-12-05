# SEKMET HIS — Engineering Highlights & Developing-Country Hospital Design

SEKMET HIS is a source-built, bilingual (**English / Arabic RTL**) Hospital Information System constructed on **OpenMRS Core 2.8.8 / O3**, **Odoo 17 Community**, **SENAITE LIMS**, **Orthanc 1.13 PACS**, **Apache Superset 4**, **Keycloak 26.4.5**, **OpenBao 2.6.1**, and **Ozone EIP**.

Upstream open-source projects provide an extraordinary foundation, yet deploying them in a real general hospital—especially in developing-country / LMIC settings—exposes deep clinical, commercial, governance, localization, and build-engineering gaps. This document records the concrete engineering work built into SEKMET HIS beyond upstream Ozone HIS and OpenMRS defaults, with verified architectural mechanisms and measurements.

---

## 1. Built for Real Developing-Country / LMIC Hospitals

Commercial HIS + ERP + PACS suites are financially out of reach for most 50–250 bed hospitals across MENA, Africa, South Asia, and Latin America, while upstream OpenMRS/Ozone defaults ship primarily as primary-care toolkits without front-desk cash workflows, multi-department inpatient operations, or RBAC governance. SEKMET bridges that exact operational gap with zero per-seat or per-study licensing fees:

| Real Hospital Operational Challenge | Upstream Ozone / OpenMRS Default | SEKMET HIS Implementation |
|---|---|---|
| **Walk-in cash clinics & front-desk revenue leakage** | No O3 cashier desk, no multi-desk POS, no discount/refund approval controls | Native **O3 Cashier Desk** → **3 concurrent Odoo POS desks** (`OdooActor`), server-only pricing, idempotent cash tender & POS receipts, upfront patient deposits, **maker-checker discounts & refunds** guarded by non-forgeable in-process sentinels |
| **Frequent price updates & inflation** | Hardcoded product `list_price` overwritten on redeploy | Single runtime-editable Odoo **Hospital Tariff** (`NO_UPDATE` seeds, 80 seeded services + derived Discounted/Insured pricelists); Finance updates prices live in Odoo and O3 reflects them immediately with **zero rebuild** |
| **Multi-specialty outpatient & mixed inpatient care** | Flat demo clinic; no ED, dialysis, or bedside MAR | **10 bilingual outpatient specialty clinics**, **100 inpatient beds + 6 nursery cots** across 87 rooms, **6-station Hemodialysis unit** (inpatients keep ward beds during dialysis), **bedside MAR** (zero custom clinical OMODs), **care-first 24/7 Emergency Department** with end-to-end **STAT** priority |
| **External lab & imaging send-outs** | Not modeled | Decoupled internal/external fulfillment & supplier directory; SENAITE send-out custody guard blocks sample restoration until a post-dispatch **External Laboratory Report PDF** is uploaded; off-site imaging creates zero fake local DICOM worklists |
| **Power cuts, slow WANs & pharmacy stock-outs** | Uncompressed non-O3 assets; no clinical stock deduction; brittle sync without ops tuning | **Bedside POCT & downtime lab fallback** preserved; durable Debezium binlog + atomic-cursor EIP retry queues; **FEFO** pharmacy expiry exclusion + delivered-quantity invoicing + automatic shortage-retry; **94.6% CSS & 78% Odoo JS** origin gzip; **zero external CDN, telemetry, or remote-font calls** |
| **Commercial PACS & 3D/Pathology viewers ($50k–$250k+)** | Minimal/experimental | Zero-license-fee **11-plugin Orthanc 1.13 PACS** (OHIF, VolView 3D, Stone WASM, WSI digital pathology, STL 3D, Neuro/NIfTI, GDCM, DICOMweb, Worklists, Explorer 2, Keycloak Authorization — *note: OHIF, VolView, and Stone are investigational/non-diagnostic viewers, not FDA/CE-cleared medical devices*) |
| **Arabic / RTL & hospital governance** | Partial catalogs; 0 hospital roles in Ozone | **SEKMET-authored Arabic localization** (1,939 new O3 MSA translations, 1,772 Odoo fixes incl. 432 ETA codes, 175 fail-closed Arabic Locations, RTL shell & unified cookie) layered cleanly on top of inherited upstream catalogs (~32k upstream Odoo S.A./Community `ar.po`, Keycloak, OpenMRS, Superset); **14-digit National ID & 365-district Address Hierarchy** template; **40 realistic hospital jobs** across 24 departments + cryptographic delegated Keycloak audit |

---

## 2. Cash-First Outpatient Clinics, Hospital Finance & Anti-Leakage ERP

SEKMET retired the competing OpenMRS Billing and Stock Management modules (`37 OMOD / 48 O3 → 35 OMOD / 46 O3`), establishing **Odoo 17** (`srx_hospital_finance`, `srx_hospital_claims`, `srx_l10n_eg_ereceipt`, plus 134 native/OCA addons) as the sole financial and inventory writer while proving all **32 capability equivalence outcomes**, **10 native warehouse reports**, and **4 clinical fulfillment reports**:

- **Walk-In Cash Desk Inside O3 (Zero Context-Switching, Zero Browser-to-Odoo Traffic):**
  - Checking a patient into any outpatient specialty clinic queue creates a billable consultation `ServiceRequest` on a single hospital-root visit supporting **multiple separately priced services per visit** (e.g., Ophthalmology + Orthopedics on one attendance).
  - Cashiers open and close personal shifts across **3 concurrent Odoo POS desks** directly inside O3 (`openmrs-esm-patient-billing-status-app` → `openmrs-module-erp` → `srx_hospital_finance` running `with_user(actor)` as the signed-in human's matched `OdooActor`). Cash can only post into the collector's own open POS session.
  - **O3 never supplies a price:** `POST /ws/rest/v1/erp/outpatient-payments/collect-cash` sends only `{commandId, serviceRequestUuid}`. Advisory locks + `unique(command_id)` make clicks idempotent on unstable hospital networks and generate receipts directly from the posted POS order.
  - **Upfront Patient Deposits:** `srx.patient.deposit` records cash prepayments backed by native inbound `account.payment` records with strict allocation bounds.
  - **Care-First Emergency Department Billing:** ED queues are excluded from upfront outpatient payment; care and arrival are never gated on identity or prepayment, and unpriced services surface as retryable `unpriced` clinical requests rather than blocking clinical care.
- **Maker-Checker Anti-Leakage Controls (10 Non-Forgeable Sentinels):**
  - `srx.discount.request` and `srx.refund.request` enforce strict separation of duties (`requester_id != env.user`; approved by a separate Finance Officer or General Manager Approver; refund payout completion restricted exclusively to Finance Officer with reconciled outbound payment verification).
  - Direct non-superuser writes to discounts, credit notes, cash payments, care-package totals, requisitions, location mappings, and bed-occupancy lines fail closed via **10 module-level Python `object()` sentinels** across the hospital finance & claims addons checked by identity (`is`) in `env.context`, making remote XML-RPC/JSON-RPC context spoofing impossible.
- **Single Runtime-Editable Hospital Tariff & Bounded Real-Time Order Hints:**
  - `Hospital tariff` (`init.product_pricelist_hospital_tariff`) prices all 80 seeded services (`product.template.list_price = 0.0` fails closed on missing tariff rows), with `NO_UPDATE` seed rules so live edits by Finance Officers survive upgrades and take effect immediately in O3. SENAITE `ShowPrices` is forced off so Odoo is the sole price authority.
  - Replaced unsafe upstream GET-by-code hints with authenticated, rate-limited, `no-store` `POST _search` FHIR R4 facades (`ChargeItemDefinition`, `InventoryItem`, `Invoice`) through OpenMRS FHIR Proxy → `fhir-odoo` (dual 4-request fair admission gates, 60 rpm/burst 10, 8 KiB body cap, 10s/30s timeouts, CIEL 36-char UUID support).
- **Atomic FEFO Pharmacy & Medical Supply Dispensing (`eip-odoo-openmrs`):**
  - Upstream `camel-openmrs-fhir` 4.3.0 has no `MedicationDispense` router and performs zero warehouse stock deduction. SEKMET watches `medication_dispense` (migrated to `datetime(3)` millisecond precision for collision-free `meta.versionId`) and `medical_supply_dispense` (`@Version` revision) through persistent Debezium CDC, rehydrates canonically, and applies exact cumulative deltas in Odoo:
    - **FEFO** lot selection excluding expired, removal-due, quarantined, and reserved stock.
    - **Exact lot/bin returns** linked via `origin_returned_move_id`.
    - **Substitution-aware** charge-line retargeting and **delivered-quantity invoicing** (patients are billed strictly for what was dispensed, not what was ordered during a shortage).
    - **Self-healing `blocked` state:** Stock shortages or over-dispenses roll back cleanly via savepoint, surface in Odoo's `Clinical Fulfillment Events` report, and automatically retry every 30s—applying without operator intervention once stock is received.
- **Full Hospital Revenue Cycle (Zero Clearinghouse Lock-In):**
  - **Care Packages:** Service-product price anchors freezing total package price across clinical component lines with strict currency-rounded allocation validation.
  - **Elapsed-Time Bed Charging (`srx.bed.occupancy`):** Exact UTC-second pro-rata bed-day billing synced from OpenMRS `BedPatientAssignment` intervals with post-invoice supplemental/credit-note reconciliation.
  - **Completed-Procedure Doctor Fees:** Automatic general-journal expense/payable accruals (`Dr. Expense / Cr. Doctor Payable`) triggered strictly on completed EMRAPI `Procedure` records.
  - **Internal Insurance Claims (`srx_hospital_claims`):** 9-state lifecycle (`draft → validated → ready → accepted/partial → paid`, plus `denied/appealed/cancelled`), eligibility & pre-authorization validation, FHIR R4 `Claim`/`CommunicationRequest` snapshots, and race-free Gregorian annual-limit enforcement via `FOR UPDATE NOWAIT` row locks—working 100% offline/internally without external EDI infrastructure.
  - **Fiscal eReceipt Preparation (`srx_l10n_eg_ereceipt`):** Savepoint-protected deterministic UUIDv5 + SHA-256 canonical JSON preparation for paid POS orders (live external transmission intentionally disabled by default).

---

## 3. Clinical Depth, Bilingual Arabic/RTL, LIMS & PACS

- **Zero-New-OMOD Inpatient, Bedside MAR & 6-Station Hemodialysis:**
  - **100 inpatient beds + 6 newborn nursery cots** across 6 admission locations / 87 rooms (`Medicine 28`, `Surgery & Orthopedics 28`, `OB/GYN 20`, `Pediatrics 16`, `Adult ICU 8`, `Newborn Nursery 6`).
  - **Native Initializer `bedtypes` and `beds` domains:** Built native occupancy-preserving CSV loaders in `openmrs-module-initializer`, migrating all 106 beds out of fragile checksum-locked Liquibase SQL changesets.
  - **Bedside MAR** built purely on OpenMRS Core `Encounter` + order-linked `Obs` (`obs.order_id`) with 24-hour MAR timeline, 1-click 5-Rights modal, coded non-administration reasons, live `Due Soon`/`Overdue` chips on `@openmrs/esm-ward-app` bed cards, and bilingual AMPATH nursing admission/progress forms—**0 new OMODs, 0 new DB tables, 0 spurious Odoo side effects**.
  - **6-Station Hemodialysis Unit (`HD-S01`–`HD-S06`):** Modeled as `Appointment Location`s (deliberately not Bed Management beds so inpatients keep their ward bed during dialysis), with bilingual pre/intra/post-dialysis flowsheet, fixed session package billing, and actual-quantity consumable billing.
- **10 Outpatient Specialty Clinics, Non-Blocking Scheduling & Native ED + STAT Urgency:**
  - **10 bedless specialty clinics** (`Internal Medicine`, `General Surgery`, `Pediatrics`, `OB/GYN`, `Orthopedics`, `Cardiology`, `ENT`, `Ophthalmology`, `Dermatology`, `Dental`) unified across Location, Speciality, Appointment Service, Walk-In Queue, and Odoo Tariff—all sharing one hospital-root visit.
  - **Appointments engine:** Provider-scoped weekly schedules, dated `AppointmentUnavailability`, pessimistic conflict locking (`PATIENT_DOUBLE_BOOKING`, `PROVIDER_DOUBLE_BOOKING`, `SERVICE_UNAVAILABLE`) with audited `overrideReason`, O3 **Clinics & schedules** self-service admin, and a non-blocking care rule (absent scheduling metadata never blocks booking).
  - **Native Emergency Department:** Walk-in & unidentified ("unknown") patients, fixed 3-level acuity priority sorting (`Not Urgent < Urgent < Emergency`), 7 unified native dispositions (including `Transfer Outside`, `Death`, `LWBS`, `AMA`), and **end-to-end STAT urgency propagation** fixed in `openmrs-module-fhir2` (`ServiceRequest.priority=stat`) → SENAITE (`Priority=1`) and Orthanc Worklist (`RequestedProcedurePriority=STAT`).
- **First-Class Bilingual Arabic + RTL Across Every Surface (Honest Authorship Separation):**
  - **SEKMET-authored localization & RTL engineering:** **1,939** newly authored Modern Standard Arabic translations across O3 MFE catalogs, **1,772** Odoo Arabic refinements (including **432** Egyptian Tax Authority activity codes), **175 fail-closed localized OpenMRS Locations** (mandatory Arabic attribute; FHIR writes in Arabic locale rejected so canonical English `Location.name` is never overwritten), 7 bilingual Portal HTML pages, SENAITE/Plone `is_rtl()` wiring, LegacyUI RTL shell, Superset Ant Design RTL `ConfigProvider`, and a single cross-surface `sekmet-language=en|ar` cookie selected at `/login` + coordinated Keycloak RP front-channel logout.
  - **Inherited upstream Arabic catalogs (retained & credited to upstream communities):** Together with upstream catalogs from Odoo S.A./OCA (~32,953 active messages across 133 `ar.po` files), OpenMRS O3 & LegacyUI (4,360 O3 + 1,717 LegacyUI reachable messages total), Apache Superset (3,845 messages), SENAITE/Plone (1,991 messages), and Keycloak 26 (625 inherited Arabic keys), every hospital surface presents a complete bilingual Arabic/RTL experience.
  - Ships reusable national templates: **14-digit National ID** (`UNIQUE`, optional at registration), **365-row Arabic Address Hierarchy** (27 governorates / 365 districts), and **26,420 offline packaged drugs** + SHA-256 verified OCL bundle.
- **SENAITE LIMS & Orthanc PACS End-to-End Loops:**
  - **SENAITE LIMS:** Send-out `operatingOrganization` & `serviceLocation` snapshot persistence, `ExternalReportRestoreGuard` blocking restoration without a post-dispatch PDF attachment, byte-verified PDF `Attachment` Obs + order-linked `DiagnosticReport` + `Task.output`, while intentionally preserving OpenMRS `@openmrs/esm-laboratory-app` for bedside POCT & downtime fallback.
  - **Orthanc PACS (11 native plugins):** Closed-loop pipeline from signed OpenMRS `Imaging Order` → `eip-openmrs-orthanc` → Orthanc Worklist (`STAT`/`ROUTINE`) → crash-safe 10s `/changes` cursor → triple-verified (`AccessionNumber` + `PatientID` + `StudyInstanceUID`) order-linked `Attachment` Obs → O3 `PRELIMINARY`/`FINAL` `DiagnosticReport` → explicit clinician acknowledgement → human-entered EMRAPI `Procedure` → Odoo doctor fee + PHI-minimized Flink analytics facts. *(OHIF Viewer, VolView, and Stone Web Viewer are for investigational/review use only and are not FDA/CE-cleared diagnostic medical devices.)*
- **Measured FHIR R4 Clinical Exchange Boundary:**
  - Empirically profiled 24-resource FHIR R4 surface (`contracts/fhir-clinical-exchange-capability.json`), qualified identifier systems, canonical SNOMED URI (`http://snomed.info/sct`), `DeclaredRevIncludesInterceptor` stripping **39 broken HAPI `_revinclude`s**, clean passthrough of `OperationOutcome` errors at nginx, and dedicated read-only `sekmet-partner` `client_credentials` identity (39 `Get` privileges, 0 write privileges).

---

## 4. Build Speed, Multithreading, Caching & Runtime Performance

SEKMET replaces upstream Ozone's slow, serial, binary-fetching workflow with a **100% source-closed, multithreaded, content-addressed build and convergence platform**:

- **Parallel Maven Reactor (`-T 4` Mandatory in All Modes):**
  - Diagnosed a pathological `-T 4` stall (**42 min with 0 progress** vs 25.7 min serial; JVM sampling showed **14 GB cancelled of 16 GB written** from mixed non-thread-safe `maven-shade-plugin` versions concurrently rewriting `dependency-reduced-pom.xml`). Fixed by unifying on **Shade 3.6.2** + `<forceCreation>true</forceCreation>` and upgrading to **Maven 3.9.16 / Resolver 1.9.27** on **Temurin Java 17**.
  - Benchmarked T4 vs T6 across 233 modules (T4 won total wrapper wall time **17m24s vs 17m49s**); stripped dead packaging mojos (`jacoco`, `javadoc`, `source`, `spotless`, `license`, `formatter`, `impsort` — previously 105 source-mutating formatter runs) while retaining `-DskipTests` (never `-Dmaven.test.skip=true`) to preserve **290 sibling `test-jar` dependencies**.
  - Built dependency-aware content lineage (`tools/maven-cache-lineage.py`, schema v3) emitting selective `-pl <closure> -am` builds: Maven no-op prep dropped **45.78s → 3.40s**; full 245-module serial baseline **25.7 min → 14m12s cold T4 → 2m45s warm cached → 0s when reused**.
- **Parallel O3 Frontend Builds (`Yarn 4.10.3` + `Turbo 2.9.14`):**
  - Split manifest-only `frontenddeps` context from source edits (`31.7s → 13.7s` overlay prep); raised Turbo concurrency to **5**; excluded 18 test/mock globs from production build hashes; removed global `yarn.lock` invalidation so dependency edits invalidate only owning/dependent packages.
  - Replaced serial 48-module `npm pack` loop (**261.2s**, 55.4% of build time even on 76/76 FULL TURBO hits) with a bounded parallel worker pool (form-entry pack **74.8s → 20.8s**); added persistent BuildKit `srx-his-angular-cache` for Angular AOT (`esm-form-entry-app`) and disabled production source-map leaks (`devtool: false`).
- **Orthanc C++ / WASM Shared-ABI & Cache Acceleration:**
  - Replaced per-plugin framework recompilation with one shared `OrthancFramework/SharedLibrary` producer (**1,838 → 149** Ninja actions), raised uniform parallelism to **`--parallel 6` / `ninja -j6`**, stripped volatile tags from intermediate layers, and isolated 30+ BuildKit `ccache`/Emscripten/download caches:
    - Orthanc Server: **1,538.4s → 101.8s** (and cold Debian 13 unified build **1,707s → 622s**)
    - GDCM: **579.4s → 22.6s** · WSI: **527.3s → 13.4s** · STL: **907.3s → 89.5s**
    - OHIF: **1,233.5s → 1.5s** · VolView: **630.4s → 0.2s** · Stone WASM: **99.90% ccache hit rate** (949 direct hits, 1 miss).
- **Detached Snapshots, Selective Container Reuse & Exact-Graph BuildKit GC:**
  - `deploy/srx-compose.sh` builds from a detached immutable Git worktree (eliminating mid-build push races), reuses unchanged units by exact `inputDigest` + daemon `imageId` (**17-unit unchanged candidate in 24s**), reuses unchanged Compose containers (**30 of 34 containers reused**), skips 137-module Odoo `-u` when backed-up input receipts match, and automates every reconciler with zero manual post-build steps.
  - Exact-graph mark-and-sweep BuildKit GC (`tools/srx-gc.sh`) computes the exact touched + recursive-parent + `exec.cachemount` closure and prunes only the complement leaf-before-parent (**116.03 GiB** reclaimed in a single live run with 100% cache-mount preservation).
- **Measured Runtime Performance Speedups:**
  - **O3 Startup Latency:** Production import-map memoization (**18 → 1** `/importmap.json` fetch) + `http`-level origin gzip across all apps cut O3 principal CSS **3.38 MB → 182 KB (-94.6%)**, Phase-1 transfer **8.92 MB → 1.48 MB (-83.4%)**, Odoo JS **4.69 MB → 1.03 MB (-78.0%)**, and fresh-Chrome Clinical-to-Location startup **9.477s → 4.494s (-52.6%)**.
  - **N+1 Eliminations:** Batched `ir.model.data` lookup in `fhir-odoo` (**355 → 1 RPC**, eliminating 30s drug-sync timeouts); batched `LanguageLoader` and chunked `BaseLoader` SQL `IN` lookups (`EXTERNAL_ID_LOOKUP_CHUNK = 1000`) in `odoo-initializer` so the **26,420-drug** import never blows PostgreSQL stack depth.

---

## 5. Java 17, OpenMRS 2.8.8 & Full-Stack Modernization

- **OpenMRS Core 2.8.8 / Java 17 Repin (30 Qualification Rounds):**
  - Upstream Ozone ran 35 OMODs on 2.8.8/JDK 17 at runtime while 40 module trees still compiled/tested against **20 legacy targets (`1.9.4`–`2.4.x`)**. Starting from **280 failing test classes**, SEKMET converged all modules across 30 rounds to **0 unexpected failures**, fixing 10+ live production bugs: XStream 1.4.21 security allow-lists & Hibernate 5.6 ByteBuddy proxy serialization (`serialization.xstream`), `commonreports` `NoSuchMethodError` on image obs, `reportingui` empty cohort params, `patientsummary` removed 1.x APIs, `appointments` 4 defects + Velocity `${DOLLAR}` scoping, `idgen` `char(38)` UUID for Debezium + autowire fix, Core 2.8 native `ProviderRole` clash, Liquibase 4.32 classpath ambiguity, Servlet 4.0.1, and PowerMock 2.0.9 / Mockito 3.12.4 / Surefire 3.5.4.
- **Orthanc 1.13.0 Unified Debian 13 Stack:**
  - Unified Orthanc Server, all 11 plugins, `orthanc-auth-service`, and the WASM builder onto **Debian 13 (`trixie`)**, CPython 3.13, OpenSSL 3.5.7, system DCMTK 3.6.9 / GDCM 3.0.24 / OpenJPEG 2.5.3 / Boost 1.83, and **`emsdk 6.0.10`** (upgrading all 10 Stone WASM libraries). Fixed WSI/OHIF/VolView auth bugs, pruned 14 dormant radiology repos and **>147,000 lines** of static-stack/graveyard code, and achieved 357/357 Orthanc server tests passing.
- **Source Closure & Toolchain Pruning:**
  - Source-closed `integration/openmrs-eip` (`403fd1ba`) and `integration/odoo-java-client` (`3.3.5`).
  - Repinned `erp/odoo-core` to upstream `odoo/odoo` **17.0** (catching up **3,180 commits** and 142 `[FIX]` fixes over the forked branch while carrying the 7-line `post_startup_hook` as a clean patch) + 7 vendored OCA repos.
  - Source-closed **Superset 4.0.1** with a 7-patch SSO/security/RTL/reconciliation series and hardened Debezium/Kafka/Flink (excluding Odoo `base_import_` scratch tables that previously produced an 8.3 MB Kafka crash during drug seeding, 1-year Kafka retention, Docker 29 Testcontainers fixes).
  - Purged **15,655 files (307 MiB)** of unused ERPNext/OpenELIS, removed unused donor trees, and retired **4 unreachable OpenMRS OWAs** that previously downloaded **3 EOL Node toolchains (`v5.1.1`, `v14.7.0`, `v14.17.0`)** per cold build while delivering full Arabic O3 admin parity.

---

## 6. Unified IAM (`SEKMET Authority`), Delegated Audit & Secret Custody

- **40 Hospital Staff Jobs & 24 Bilingual Departments (`contracts/sekmet-iam/`):**
  - 29 `ordinary` jobs (Clerk-assignable) + 11 `administrator` jobs (Admin-only), 9 cross-application roles (e.g., Doctor = OpenMRS + Orthanc; Pharmacist = OpenMRS + Odoo; Cashier Desk = OpenMRS + Odoo), 12 launcher-only support jobs, and native Odoo HR (`Employees`, `Attendances`, `Expenses`, `Recruitment`, `Time Off`) wired with zero custom HR addon.
  - **Fail-Closed Native Role Projection Across 6 Apps:** OpenMRS (`oauth2login` + read-only startup validator `openmrs-module-sekmet-authority`), Odoo (`odoo-sso-user-roles` exact `res.groups.full_name` replacement), SENAITE (`ftw.oidcauth` 4-role allowlist + `Manage users`/`FTP access` locked to Manager), Superset (`security.py` role allowlist + separated Viewer/Author/Hospital Admin roles, no SQL Lab), Orthanc (`permissions.json` 5 native roles + conditional `service-account-eip`), and SEKMET Authority portal (stdlib-only Python, CSRF + CSP nonces + atomic compensating transitions).
  - **Exact-Cover Assembly Lock (`module-specialties.json`):** Statically enforces that every assembled OpenMRS OMOD (**35**), O3 MFE (**46**, presentation-only), Odoo addon (**137**, exact match to `resolvedSourceClosure`), and SENAITE distribution (**7**) is explicitly accounted for.
- **Custom Keycloak 26.4.5 JPA Delegated-Audit Provider (`platform/sekmet-keycloak-audit/`):**
  - Subclasses `JpaEventStoreProvider` natively (zero shadow DB); requires every write from `service-account-sekmet-authority` to carry a short-lived (±60s) **HMAC-SHA256 `X-Sekmet-Delegation`** header binding human subject, UUIDv4 nonce, correlation ID, HTTP method, and exact raw REST path/query.
  - Enforces replay protection via `ADMIN_EVENT_ENTITY` primary key uniqueness and enriches native Keycloak `DETAILS_JSON` with `sekmet.delegatedActorId`, `sekmet.delegatedActorUsername`, `sekmet.correlationId`, and `sekmet.outcome=success` (`includeRepresentation=false` so secrets/tokens are never stored).
- **Protected Identity Pair, Edge Hardening & OpenBao 2.6.1:**
  - Inseparable `golden-test` (43 technical roles) vs. `hospital-admin` (34 ordinary hospital roles, stripped of DB/SQL Lab/module/Keycloak/deployment authority), locked behind Keycloak V2 FGAP `NEGATIVE` deny policies.
  - Dynamic role-aware **`/apps`** launcher, cross-subdomain `JSESSIONID` normalization + legacy cookie expiry in nginx, internal-only Keycloak `/admin/`, and loopback-only **OpenBao 2.6.1** KV v2 managing all 43 deployment secrets with AppRole + CAS + mode-0600 `/run` materialization and fresh-host random bootstrap.
