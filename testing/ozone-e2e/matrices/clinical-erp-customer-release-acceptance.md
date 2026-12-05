# Clinical and ERP customer release acceptance

## Purpose and verdict

This is the maintained successor to the historical HIS-0002 C01-C20 customer
browser matrix. Run one cumulative journey through a fresh normal system Chrome
profile and normal `sekmet-50` login. Use unique `CER-<exact-source>-<UTC>`
markers and disposable business records. Continue through independent rows and
report all failures together.

A release fails this matrix when a required action is unavailable, visually
broken, unauthorized, fails to persist or propagate, creates a duplicate,
affects a neighbor, loses the authenticated session or contacts an unapproved
browser host.

| ID | Scenario | Required visible and propagated result |
|---|---|---|
| CER-01 | Portal login, application launcher and Clinical location selection | One branded login reaches `/apps`; Clinical opens without a second prompt; the native location picker and home render; refresh and a validated deep link retain the session. |
| CER-02 | Clinical home, app menu, patient search and authorization | Search, Add Patient, My Account, app menu and ordinary hospital workflows are usable; deployment, realm and technical administration are absent. Odoo may expose its native read-only Apps catalogue and `Request Access`, but not Settings or module activation, upgrade or uninstall actions. |
| CER-03 | Register and re-find one unique patient | Validation and confirmation render; exactly one patient with the generated identifier is found after reload. |
| CER-04 | Start a visit, open the patient summary and end the visit | The visit starts once, chart sections render, state survives reload and the visit ends without a stuck active visit. |
| CER-05 | Edit demographics and inspect the Odoo customer | Name, DOB and gender edits persist in Clinical; the same correlated Odoo partner updates its supported name projection in place without a duplicate. DOB and gender remain Clinical-owned and are not copied to finance fields. |
| CER-06 | Record vitals and review history | Entered values and timestamp render after reload without a chart or layout failure. |
| CER-07 | Create and remove a condition | Only the selected condition changes and the patient chart remains usable. |
| CER-08 | Schedule and cancel an appointment; open Service Queues | Appointment creation, Today view and cancellation persist; Service Queues renders one visible `Check in patient` entry action without a bounce, blank page or access error. Selecting a patient keeps that patient in context, reuses an active visit or creates the configured visit, and adds the queue entry from the same check-in flow. |
| CER-09 | Place a laboratory order and inspect Odoo | Exactly one matching EGP quotation line appears for the correct customer while unrelated lines remain. |
| CER-10 | Place a structured medication order and inspect Odoo | One correlated Odoo line carries the intended description, quantity, orderer, price and currency. |
| CER-11 | Correct the medication order through the supported native revise action, or discontinue and replace it when the signed request is immutable | Original clinical audit lineage remains; exactly one current Odoo line carries the corrected quantity/instructions and totals, with no duplicate line or quotation. |
| CER-12 | Selectively cancel the laboratory order | Only the laboratory line is removed downstream; the medication line remains. |
| CER-13 | Discontinue the medication order | Only its correlated line, or its now-empty draft quotation, is cancelled according to contract. |
| CER-14 | Free-text dosage and clinical patient weight | Instructions remain legible and complete. Weight persists in Clinical and is not copied into a finance-owned customer field; later orders remain correct without depending on an Odoo weight alias. |
| CER-15 | Odoo Contacts and Sales | Customer, quotation, search/filter and disposable create/edit/save flows render and persist with correct EGP totals. |
| CER-16 | Odoo Finance | The applicable invoice, payment, credit, claim and receipt workflows render and persist without developer-only controls or RPC/access errors; detailed coverage is owned by `odoo-finance-inventory-release-acceptance.md`. |
| CER-17 | Odoo Inventory | Product, lot, on-hand, receipt, transfer and report flows render and persist without access errors or unrelated stock effects; detailed coverage is owned by `odoo-finance-inventory-release-acceptance.md`. |
| CER-18 | Cross-surface session and navigation | Clinical-to-ERP navigation, reload, back/forward and representative deep links require no new credentials and show no blocking visual defect. |
| CER-19 | Browser and network cleanliness | The complete journey has zero unexplained page/console errors, failed application requests, external telemetry or SEKMET redirect loop. |
| CER-20 | Final correlation and duplicate-resistance reread | After every queue settles and one restart-bounded reread, Clinical and Odoo show one customer and one current line per active order, exact cancellations, preserved neighbors and no duplicate, stale or unrelated business state. |
| CER-21 | Boundary outage and replay | While the Odoo EIP boundary is unavailable, create one uniquely marked supported clinical request and observe no false ERP success. Restore the same boundary, then repeat the same source/current-state input once; persistent retry converges exactly one correlated Odoo effect and an empty unexplained backlog. |

## Emergency department (HIS-0028)

Run these rows at the `Emergency Department` session location with the same
`sekmet-50` persona and disposable marked patients.

| ID | Scenario | Required visible and propagated result |
|---|---|---|
| CER-ED-01 | Walk-in arrival | An unidentified or new patient is registered and checked in to `Emergency Triage` on the default facility visit with no payment, insurance or registration step blocking care. |
| CER-ED-02 | Triage and acuity order | Vitals record in the vitals app and the `Emergency Triage` form records presenting complaint and mode of arrival. On the per-queue board (`queue-table-by-status/<queue>`) entries order Emergency above Urgent above Not Urgent with visible priority tags, and a native Edit re-triage re-ranks the entry. That per-queue board shows no Payment column; the all-queues board keeps the shared definition. |
| CER-ED-03 | Flow between queues | Triage to `Emergency Treatment` ends the earlier entry and shows its origin. A patient in an outpatient queue moves into `Emergency Triage` on the same visit. |
| CER-ED-04 | STAT laboratory and imaging | A STAT laboratory order reaches SENAITE with Priority 1; a STAT imaging order's Orthanc worklist carries `RequestedProcedurePriority` STAT. |
| CER-ED-05 | Emergency fee after care | The `Emergency department consultation` procedure order produces one Odoo line of 300.00 EGP, with no pre-payment at check-in. |
| CER-ED-06 | Admission from emergency | `Ward Admission` creates exactly one request in the Ward app, the patient is admitted to a bed on the same visit and the clinician ends the emergency queue entry; no duplicate active entry remains. |
| CER-ED-07 | Discharge home | `Emergency Disposition` Discharged home, a follow-up appointment and End Visit close the queue entry. |
| CER-ED-08 | Other outcomes | Transferred to another facility, left without being seen and left against medical advice record without appearing in any Ward app request list or the emrapi inpatient-request feed. |
| CER-ED-09 | Arabic and outpatient ordering | The department, queues and both forms render in Arabic; outpatient queues still order by priority. |
| CER-ED-10 | Session location order | `/login/location` lists Outpatient Clinic, Emergency Department, the six inpatient wards, Hemodialysis Unit, Main Pharmacy and Community Outreach in that order, in English and Arabic; a saved default still comes first. |

For every row retain visible URLs and rendered state, persisted state after
reload, browser failure observations and correlation identifiers. Screenshots
and traces stay outside the repository and contain no patient information.

`tools/verify-sekmet-customer-demo.sh` and
`e2e/tests/odoo-openmrs-flows.spec.ts` automate the stable subset. Direct
Chrome remains required for rendered and navigation observations not expressed
by those owners.
