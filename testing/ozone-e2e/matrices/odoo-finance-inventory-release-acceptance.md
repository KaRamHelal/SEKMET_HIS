# Odoo finance and inventory release acceptance

## Purpose and ownership

This is the canonical deployed-frontend matrix for the authoritative Odoo
finance, claims, Egyptian e-receipt and inventory behavior completed during
HIS-0018. The exact domain contract remains
`contracts/hospital-finance.yaml`; this matrix owns the staff-visible release
journey and does not create another financial or stock authority.

Run the applicable rows through the shared portal as the named ordinary role.
Use disposable, uniquely marked records and native Odoo workflows. Supporting
database, EIP and FHIR evidence comes from the separately catalogued
`verify-odoo-authority-equivalence.sh`; it is not copied into browser code.

| ID | Contract outcomes | Identity and visible action | Required result |
|---|---|---|---|
| OFI-01 | B01, S01-S03 | `hospital-admin` enters ERP and opens Hospital Finance and Inventory | Required menus, products, warehouses and operation types render; technical settings and unrelated location mutation are unavailable. |
| OFI-02 | B01 | Pharmacist opens one Clinical order and its price/availability presentation | Quantity-one EGP price and mapped-location available-to-dispense state render; an unavailable result is distinct from numeric zero and creates no reservation. |
| OFI-03 | B02, B10, B10B | `hospital-admin` places a Clinical order, then opens the correlated Odoo customer and visit quotation | One current charge line and patient/visit financial status appear; revise/discontinue updates the same lineage without a duplicate. |
| OFI-04 | B05, B06 | Billing Cashier opens a native POS session, records disposable self-pay and closes the session | Cash point ownership, sequential receipt and stable reprint work; session totals and permissions remain exact. |
| OFI-05 | B03, B04, B10B, B12 | Billing Cashier and Finance Officer exercise deferred invoice, post, full/partial payment, cancellation/adjustment and search/history | Native accounting states and payment history persist; authorized FHIR Invoice read/search agrees with the displayed customer invoice or credit note. |
| OFI-06 | B07 | Requester submits a discount and a distinct Finance Officer decides it | The requester cannot self-approve; decision, approver and resulting sale totals are visible and auditable. |
| OFI-07 | B08 | Requester submits a refund and a distinct Finance Officer decides it | The requester cannot self-approve; approval creates the linked credit-note workflow and preserves the original accounting record. |
| OFI-08 | B09, B11 | Finance Officer applies payer, exemption, coverage, eligibility and authorization | Native fiscal/pricelist and internal claim state render with no external payer call. |
| OFI-09 | B09, B11 | Finance Officer finalizes one internal claim and prepares/downloads one Egyptian receipt payload | Both operations remain internal, persist their audit state and make no external browser request. |
| OFI-10 | S01-S05 | Storekeeper searches products, locations, lots, reservations, moves, valuation and expiry | Data is location-scoped, lot-aware and consistent with the native FEFO/removal configuration. |
| OFI-11 | S06, S07 | Storekeeper or Inventory Manager records opening stock/stocktake and a purchase receipt with lot, expiry and cost | Native validated stock moves establish the quantity and goods-received evidence; no direct quant edit participates. |
| OFI-12 | S08-S10 | Requester and approver exercise internal requisition, issue/transfer/dispatch/receipt, cancellation/return and scrap | Approval separation holds; linked moves and returns are visible; neighboring stock and accounting remain unchanged. |
| OFI-13 | S11, S12, S17 | Pharmacist records medication and medical-supply fulfillment in Clinical, then corrects or returns it through the supported native action and opens Odoo clinical fulfillment reports | Exact cumulative issue/correction/return effects and patient correlation render once, including linked return and any required finance-review activity; no original accounting or stock audit row is overwritten. |
| OFI-14 | S13-S16, S18, S19 | Inventory Manager exercises replenishment, procurement/landed cost, bounded import, scheduled health and reports | Low-stock/expiry actions, warehouse reports, inventory overview, operation documents, Moves History/bin-card/stock-card and native search render current authoritative state. |
| OFI-15 | All role-scoped outcomes | Repeat the applicable read/mutation boundaries as Billing Cashier, Finance Officer, Pharmacist, Storekeeper, Inventory Manager and Procurement Officer | Each role sees its required actions and no forbidden mutation; cross-location clinical fulfillment read access does not expand stock mutation authority. |
| OFI-16 | B10B, S12, S17 | Exercise supported cancellation for one draft charge and one uncompleted stock request | Only the selected correlated effect is cancelled; posted accounting remains corrected by native reversal/credit and completed stock remains corrected by a linked return, never destructive deletion. |
| OFI-17 | B10B, S11-S13 | Hold the applicable EIP boundary unavailable during one uniquely marked clinical charge or fulfillment input, then restore it and replay the same source/current-state input once | Native persistent retry converges one charge/issue/return effect with no duplicate payable, invoice, stock move, procurement or clinical fulfillment row. |
| OFI-18 | All exercised outcomes | After queues settle and after one restart-bounded final reread, compare the visible documents with their native accounting, stock, claim and source-correlation records | Every current/cancelled/corrected state and neighbor remains exact; unexplained backlog, duplicate effects, stale active state or missing audit lineage fails the release. |

## Verdict

Continue through independent rows, including the outage/replay and final reread,
and issue one collective OFI verdict. Any
missing action, privilege escape, browser/RPC failure, duplicate effect,
uncorrelated record, external transport or disagreement with the authoritative
Odoo record blocks release acceptance. This matrix does not reopen deprecated
OpenMRS Billing or Stock Management checks.
