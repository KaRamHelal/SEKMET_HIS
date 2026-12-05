# Deployed-frontend release matrices

This is the sole current inventory of SEKMET deployed-frontend release
acceptance matrices. The parent [README](../README.md) defines placement,
naming, evidence and evolution rules. `testing/test-catalog.yaml` determines
applicability and whether a lane blocks a milestone or Golden acceptance.

Each matrix is claimed by at least one lane through that catalogue's `matrices`
binding, and `tools/check-test-catalog.py` fails when a matrix is claimed by no
lane, when a lane names a matrix that is absent, or when the stable-ID range
below does not match the rows the matrix actually holds. Adding or removing a
row therefore requires updating the range in the same change.

| Matrix | Stable IDs | Browser authority | Supporting non-browser or diagnostic owners | Scope |
|---|---|---|---|---|
| [W1-W6 cross-surface release acceptance](w1-w6-cross-surface-release-acceptance.md) | `W1`-`W6` | Direct Chrome DevTools runbook | T3 EIP/database readbacks; retained Ozone E2E diagnostics | Identity, Clinical, ERP, Laboratory, Analytics and propagation |
| [Clinical and ERP customer release acceptance](clinical-erp-customer-release-acceptance.md) | `CER-01`-`CER-21` | Direct Chrome DevTools runbook | Odoo/OpenMRS/EIP readbacks; retained customer-demo diagnostics | Cumulative hospital-administrator Clinical/ERP journey |
| [Odoo finance and inventory release acceptance](odoo-finance-inventory-release-acceptance.md) | `OFI-01`-`OFI-18` | Direct Chrome DevTools runbook | Separately catalogued Odoo authority verifier | Authoritative Odoo finance, claims, receipt and stock surfaces |
| [O3 responsive-layout release acceptance](o3-responsive-layout-release-acceptance.md) | `O3R-01`-`O3R-08` | Direct Chrome DevTools runbook | Optional component diagnostics | Phone, tablet and desktop usability |
| [PACS frontend release acceptance](pacs-release-acceptance.md) | `PACS-01`-`PACS-13` | Direct Chrome DevTools runbook | Orthanc/EIP readbacks; retained Ozone E2E diagnostics | PACS launch, patient correlation, O3 attachment and viewers |
| [O3 hospital administration release acceptance](o3-hospital-administration-release-acceptance.md) | `HADM-01`-`HADM-12` | Direct Chrome DevTools runbook | Patient Flags `FlagServiceTest`; Bed Management, Metadata Mapping and OCL REST resources; managed-profile verifier | Ward/bed, concept import, metadata mapping and patient-flag administration by hospital staff, English and Arabic |

Historical release matrices and checkpoint results remain provenance. They are
not edited as the current definition and must not be copied forward unchanged.
Ongoing work modifies the applicable matrix above and the browser verification
runbook when its supported execution procedure changes.
