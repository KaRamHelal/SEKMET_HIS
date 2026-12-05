# PACS frontend release acceptance

## Purpose

This is the canonical browser matrix for the default-on PACS surface. Orthanc
owns DICOM/PACS state, OpenMRS/O3 owns the clinical record and patient
attachments, and `eip-openmrs-orthanc` remains the only cross-application
writer. The matrix must evolve with the Orthanc release owner rather than being
copied into another plan.

Use a synthetic patient and the repository-owned DICOM fixture. Enter through
the W1 portal path and continue through independent rows before issuing one
collective verdict.

| ID | Identity and action | Required result |
|---|---|---|
| PACS-01 | `hospital-admin` opens the SEKMET Radiology launcher | The authenticated PACS surface opens without another credential prompt, external request or raw technical login. |
| PACS-02 | Sign one internal O3 Imaging Order, read its native worklist, then upload the fixture with exact worklist `AccessionNumber`, official `PatientID` and `StudyInstanceUID` | The stable Orthanc study correlates only through all three canonical facts and produces exactly one order-linked O3 attachment through the existing EIP. |
| PACS-03 | Open the attachment's Stone link from O3 | The intended study renders in authenticated Stone with patient correlation intact. |
| PACS-04 | Open the same study through OHIF | The authenticated viewer loads the correlated study without a public token or external-host request. |
| PACS-05 | Open the same study through VolView where the fixture is supported | The authenticated viewer loads usable study content or reports a truthful supported-format boundary without a broken page. |
| PACS-06 | Exercise WSI, Neuro and STL viewers with their applicable repository fixtures | Each enabled viewer is reachable and functionally renders its supported content; an incompatible fixture is not treated as positive evidence. |
| PACS-07 | Repeat access boundaries for `golden-test`, `hospital-admin` and Radiology Technician | Exact Admin, Hospital Administrator and least-privilege technician behavior is visible; forbidden modify/delete/settings actions remain unavailable to ordinary staff. |
| PACS-08 | Reload, restart-bounded reread and browser cleanliness | The existing order-linked attachment remains singular and usable, its fulfilled worklist is absent, and no duplicate OpenMRS effect, Odoo write, failed application request, exposed credential or unexpected external host appears. |
| PACS-09 | Cancel one internal Imaging Order before acquisition through native OpenMRS discontinuation | Its worklist becomes absent, no study or attachment is invented, and another patient's/order's worklist remains unchanged. |
| PACS-10 | Correct an unperformed signed Imaging Order by discontinuing it and signing one replacement | The discontinued accession remains inactive and exactly one replacement worklist carries the replacement order number; no mutation of the original signed request or name-only correlation occurs. |
| PACS-11 | Make `eip-openmrs-orthanc` unavailable, sign one uniquely marked internal Imaging Order and upload no study, then restore the same boundary | OpenMRS retains the request without false PACS success; persistent retry creates exactly one matching worklist after recovery and no off-site request creates one. |
| PACS-12 | Replay the same current request and, after acquisition, the same stable Orthanc study through the existing boundary | Worklist/current-state reconciliation and study recovery remain idempotent: one worklist before acquisition, one correlated attachment afterward, no duplicate clinical effect and no Odoo write. |
| PACS-13 | After every queue settles and one restart-bounded final reread, inspect the order/accession/patient/study correlation, attachment, worklist, cursor files and neighboring records | Completed worklist is absent, the one attachment/viewer link survives, all three canonical identifiers still agree, all enabled pair queues have zero unexplained backlog and no neighboring or unrelated record changed. |

`e2e/tests/openmrs-orthanc-flows.spec.ts` automates native O3 imaging
authoring, worklist readback, exact stable-study correlation, order-linked
attachment creation, post-readback worklist deletion and viewer handoff. It
requires a Director-approved nonblank modality configuration; the test must
not invent one. The W1 specification automates the launcher and shared
session. Direct Chrome remains required for rendered viewer and role-visible
behavior not covered by those specifications. PACS acceptance requires PACS-09
through PACS-13 as continuations of the same native journey; they do not
authorize a second cancellation, reconciliation or replay implementation.
