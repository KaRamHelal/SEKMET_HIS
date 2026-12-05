# SEKMET — Visual Asset Specifications & Generation Target Map

This document is the **single source of truth** for all visual assets, dimensions, color requirements, file formats, and directory destinations across the SEKMET hospital operating platform.

Production assets are generated deterministically with
`python3 tools/generate-visual-assets.py` and validated with
`python3 tools/check-visual-assets.py`. `brand_master/` contains the clean
vector masters used for production exports.

---

## 1. Brand Hierarchy & Core Identity Rules

1. **Primary Platform Brand**: **SEKMET** is the single unified brand across all applications, modules, and workspaces.
2. **Open-Source Upstream Attribution**: SEKMET preserves clear attribution to its upstream open-source projects (OpenMRS, Odoo, SENAITE, Orthanc, Superset, Keycloak, and OpenBao) on login/application footers, About dialogs, and `/legal_sources`.
3. **Decoupled Workspaces (Zero Backend Wiring Changes)**:
   - **SEKMET**: Shared HIS shell and primary care workflows (`@openmrs/esm-patient-chart`, `@openmrs/esm-home`). Use functional suffixes only inside dedicated workspaces.
   - **SEKMET Pharmacy**: Dedicated clinical dispensary workspace (`openmrs-esm-dispensing-app`) with Rx iconography, active dispensing queues, and batch/expiration tracking.
   - **SEKMET Financials & ERP**: Dedicated general ledger, invoicing, and accounting workspace in Odoo 17 (`res.company`), fully decoupled from clinical pharmacy presentation.
   - **SEKMET Laboratory**: SENAITE 2.5 LIMS diagnostic workspace.
   - **SEKMET Radiology**: Orthanc PACS DICOM diagnostic viewer.
   - **SEKMET Analytics**: Apache Superset executive intelligence dashboard.

---

## 2. Directory Structure & Generation Target Map

```text
visual_assets/
├── SPECS.md                                 # This master specification and manifest
│
├── brand_master/                            # Clean vector sources used by the generator
│   ├── sekmet_primary_lockup.svg            # Canonical gold + navy horizontal lockup
│   ├── sekmet_app_icon.svg                  # Navy rounded-square application icon
│   ├── sekmet_emblem_navy.svg               # One-color navy emblem
│   ├── sekmet_emblem_white.svg              # Reversed one-color emblem
│   └── sekmet_*_*.svg                       # Workspace and print export masters
│
├── favicons/                                # Browser tab icons, app tiles & PWA marks
│   ├── favicon.ico                          # Multi-resolution ICO (16x16, 32x32, 48x48)
│   ├── logo-512.png                         # 512×512 px square PNG (PWA / Mobile app mark)
│   └── sekmet_emblem.svg                    # 1:1 standalone square canonical vector emblem (512×512 px)
│
├── o3_frontend/                             # OpenMRS 3.x Clinical EMR & Navigation
│   ├── sekmet_navbar_logo.svg               # Top navbar brand logo (light/white vector artwork, 240×40 px)
│   ├── sekmet_login_logo.svg                # Central login card logo (256×64 px, 4:1)
│   └── sekmet_login_backdrop.webp           # Full-screen login wallpaper (1920×1080 px, 16:9)
│
├── pharmacy/                                # SEKMET Pharmacy Clinical Dispensing Workspace
│   ├── sekmet_pharmacy_logo.svg             # Dispensary header banner / Rx mark (240×40 px)
│   └── sekmet_pharmacy_icon.svg             # Pharmacy functional navigation icon (64×64 px)
│
├── keycloak/                                # Keycloak SSO Identity & Access Management
│   ├── keycloak_header_logo.svg             # Keycloak login card banner (250×50 px)
│   └── keycloak_backdrop.jpg                # Keycloak login page backdrop (1920×1080 px, 16:9)
│
├── odoo/                                    # Odoo 17 ERP (SEKMET Financials & Accounting)
│   ├── sekmet_company_logo_web.png          # Odoo web navbar company logo (180×50 px)
│   └── sekmet_company_logo_print.png        # High-res 300 DPI logo for PDF invoices & POs (600×200 px)
│
├── senaite/                                 # SENAITE 2.5 LIMS (SEKMET Laboratory)
│   └── sekmet_senaite_logo.png              # LIMS web portal header banner (240×50 px)
│
└── orthanc/                                 # Orthanc 1.13 PACS (SEKMET Radiology)
    └── sekmet_orthanc_logo.png              # DICOM viewer dark-mode header logo (200×50 px)
```

---

## 3. Production Asset Technical Specifications

| Subdirectory | Target File Name | Format | Dimensions | Aspect Ratio | Visual & Styling Requirements | Deployment Destination |
|---|---|---|---|---|---|---|
| `o3_frontend/` | `sekmet_navbar_logo.svg` | **SVG** (Vector) | `240 × 40 px` | `6:1` | **Light / White artwork** or transparent cutout. High contrast against dark navbar (`#161616` / `#071F45`). | `ozone/ozone/distro/configs/openmrs/frontend_config/assets/` & `ozone-frontend-config.json` |
| `o3_frontend/` | `sekmet_login_logo.svg` | **SVG** (Vector) | `256 × 64 px` (`16rem × 4rem`) | `4:1` | **Full-color primary logo** (navy wordmark + gold emblem). Rendered on light-gray login card (`$ui-02`). | `ozone-frontend-config.json` -> `@openmrs/esm-login-app.logo` |
| `o3_frontend/` | `sekmet_login_backdrop.webp` | **WebP** (< 250 KB) | `1920 × 1080 px` (FHD) | `16:9` | Soft, low-contrast healthcare/abstract gradient ensuring high readability of the login card. | Mounted to frontend container `/usr/share/nginx/html/` |
| `pharmacy/` | `sekmet_pharmacy_logo.svg` | **SVG** (Vector) | `240 × 40 px` | `6:1` | **SEKMET Pharmacy** header brand for dispensing queue header (`openmrs-esm-dispensing-app`). | `@openmrs/esm-dispensing-app` -> `appName: "SEKMET Pharmacy"` |
| `pharmacy/` | `sekmet_pharmacy_icon.svg` | **SVG** (Vector) | `64 × 64 px` | `1:1` | Distinct **SEKMET Pharmacy** functional navigation icon (byte-distinct from `favicons/sekmet_emblem.svg`). | Pharmacy navigation & app tile icon |
| `favicons/` | `favicon.ico` | **Multi-layer ICO** | `16×16, 32×32, 48×48 px` | `1:1` | Multi-resolution icon for browser tabs across all web services. | `esm-app-shell/src/assets/favicon.ico` |
| `favicons/` | `logo-512.png` | **PNG** (transparent) | `512 × 512 px` | `1:1` | High-res square icon for PWA web manifest and mobile home screens. | `esm-app-shell/src/assets/logo-512.png` |
| `favicons/` | `sekmet_emblem.svg` | **SVG** (Vector) | `512 × 512 px` | `1:1` | Standalone square gold emblem glyph for app tiles and icon slots. | `esm-app-shell/src/assets/logo.svg` |
| `keycloak/` | `keycloak_header_logo.svg` | **SVG** (Vector) | `250 × 50 px` | `5:1` | **SEKMET brand banner** visible against Keycloak SSO theme header. | `ozone/ozone/distro/configs/keycloak/themes/ozone/login/resources/img/` |
| `keycloak/` | `keycloak_backdrop.jpg` | **JPG** (< 300 KB) | `1920 × 1080 px` | `16:9` | Keycloak SSO backdrop matching O3 visual palette. | Keycloak login theme background |
| `odoo/` | `sekmet_company_logo_web.png` | **PNG** (transparent) | `180 × 50 px` | `18:5` | **SEKMET Financials** logo for Odoo top app bar. | Odoo web navbar `res.company.logo_web` |
| `odoo/` | `sekmet_company_logo_print.png` | **High-Res PNG** @ 300 DPI | `600 × 200 px` | `3:1` | **SEKMET** crisp 300 DPI logo for customer invoices, prescriptions, and receipt PDF rendering. | `ozone/ozone/distro/configs/odoo/initializer_config/company/res.company.csv` |
| `senaite/` | `sekmet_senaite_logo.png` | **PNG** (transparent) | `240 × 50 px` | `24:5` | **SEKMET Laboratory** logo visible on Plone 5 / SENAITE light top banner. | `lab/plone.initializer/` & SENAITE portal skin |
| `orthanc/` | `sekmet_orthanc_logo.png` | **PNG** (transparent) | `200 × 50 px` | `4:1` | **SEKMET Radiology** light/white mark for high contrast against dark `#1e1e1e` DICOM viewer theme. | active Orthanc Explorer/viewer configuration |

---

## 4. Brand Color Token Reference

| Token Name | Reference Hex | Approved Range | Primary Application |
|---|---|---|---|
| **SEKMET Navy** | `#071F45` | `#071F45` to `#0A2855` | Primary institutional anchor, top navbar, wordmark, dark framing, typography |
| **SEKMET Gold** | `#C99018` | `#C99018` to `#D6A11C` | Signature solar accent, canonical emblem, high-level brand accents |
| **Warm Limestone** | `#F3EFE6` | `#F3EFE6` | Light neutral background, quiet panels, login canvas |
| **Slate Charcoal** | `#303740` | `#303740` | Secondary typography, table borders, neutral elements |
