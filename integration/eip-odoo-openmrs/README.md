<p align="center">
    <a href="https://docs.ozone-his.com/"><img src="https://raw.githubusercontent.com/ozone-his/.github/refs/heads/main/profile/ozone-logo.png" alt="Ozone" width="30%"/></a>
</p>

<h3 align="center">The Instant HIS</h3>

<p align="center">
    Welcome to Ozone's open-source repositories!
    <br/>Engage with the Ozone community and access useful resources below:
</p>

<h3 align="center">
    <a href="https://docs.ozone-his.com/">Docs</a>&nbsp;&nbsp;&nbsp;&nbsp;•&nbsp;&nbsp;&nbsp;&nbsp;<a href="https://talk.openmrs.org/c/software/ozone-his/70">Forum</a>&nbsp;&nbsp;&nbsp;&nbsp;•&nbsp;&nbsp;&nbsp;&nbsp;<a href="https://openmrs.slack.com/archives/C02PYQD5D0A">Chat Room</a>
</h3>

## SEKMET RC3 clinical fulfillment extension

This repository-local route JAR remains the single OpenMRS/Odoo application
pair. In addition to upstream Ozone patient, visit and clinical-charge
projection, RC3 sends committed clinical fulfillment facts to authoritative
Odoo Inventory:

- the exact `camel-openmrs-fhir` 4.3.0 dependency has no
  `MedicationDispense` resource mapping or router. The existing watcher
  therefore captures the core `medication_dispense` identity and operation,
  then hydrates the canonical FHIR R4 resource through the already-configured
  OpenMRS FHIR client. A release-owned Initializer migration upgrades its audit
  columns to `datetime(3)` so numeric FHIR versions cannot collide within one
  second;
- the same watcher captures `medical_supply_dispense` UUID/revision and
  hydrates `/ws/rest/v1/medicalsupplydispense/{uuid}` through the existing
  OpenMRS REST client;
- one `direct:clinical-fulfillment-db-event` route dispatches both table events;
  both paths construct the same canonical scalar payload and call only
  `stock.picking.srx_apply_clinical_fulfillment(payload)`.

The pair reuses its one Debezium consumer, offsets/history, management database
and retry queues. It does not create another service, queue, ledger, FHIR
alias, direct quant write or OpenMRS Stock Management write. FHIR
epoch-millisecond versions and MedicalSupplyDispense `bigint` revisions remain
lossless. Medication retry rehydrates only from its persistent event identity;
the supply path does the same and reads its revision from the REST resource.
Neither depends on the CDC current-state map that the inherited retry schema
does not retain. Physical deletion fails closed; final ordering and digest
collision handling remain at the atomic Odoo method. Odoo persists terminal
poison and rejects later versions for the resource; the EIP logs that terminal
disposition and does not convert it into an endless transport retry.

The `openmrs-watcher` and `camel-openmrs-fhir` classes are built in the same
reactor from `integration/openmrs-eip`, imported at upstream commit
`403fd1baa3015e69643496f81aef758a7f47a150`. The route must not fall back to a
moving remote `4.3.0-SNAPSHOT`; import provenance and the application component
lock bind the exact source without introducing another runtime host.

The inherited transport reads at most 2,048 source records per Debezium batch,
loads at most 1,000 primary queue rows per one-second poll and processes them
sequentially. Failed transport/application calls remain in the existing retry
queue, first polled after two minutes and then every 30 minutes. These are
configured mechanics, not a throughput claim: effective capacity is bounded by
the slowest OpenMRS hydration plus Odoo transaction. Every OpenMRS FHIR/REST
and Odoo XML-RPC call uses the pair's one policy of a 10-second connection
timeout and 30-second request timeout; timeout failures enter the same retained
retry path and never authorize parallel execution. Maximum-load
saturation/recovery remains an exact-release acceptance gate.

Source presence is not runtime proof. Build and integration verification are
VPS-only through the repository deployment wrapper and must prove persistent
CDC state plus native Odoo picking/move readback.

## SEKMET R2 signed request admission

The existing ServiceRequest and MedicationRequest paths now admit the single
typed `service-fulfillment` extension produced by OpenMRS before any Odoo
effect. The boundary rejects missing, duplicate, malformed or contradictory
selections and rejects wrong route body types so the existing persistent retry
owner retains the event instead of silently acknowledging it.

Patient-paid external work has no hospital partner, order or charge effect.
Hospital-paid work keeps the existing sale-order route. Cancellation and
replacement use the canonical FHIR source identity without product lookup;
only a `provisional` request line may be removed, while `billable` and `billed`
facts are retained. A replacement line is established before the prior
provisional request is retired.

This source package adds no queue, route, service, database or polling path.
Distinct stale-source ordering and the atomic commercial transition remain in
the immediately following native Odoo package, so this EIP package is not an
independently deployable R2 candidate. Maven, route-JAR, persistent retry,
Odoo side-effect and exact-release verification remain VPS-only.

## SEKMET R2 bed occupancy boundary

The same watcher and `direct:clinical-fulfillment-db-event` route also consume
`bed_patient_assignment_map`. One processor rehydrates the native Bed
Management assignment and Encounter through the existing OpenMRS REST client,
resolves the company through the existing encounter-location policy and calls
only `srx.bed.occupancy.srx_apply_bed_occupancy(payload)`. Upserts carry the
assignment interval, immutable bed/location snapshots, revision and digest but
no commercial values. Physical deletes use the same RPC's exact UUID tombstone
and become durable terminal poison because the retained watcher event has no
safe clinical state to rehydrate.

This is an extension of the existing application-pair boundary, not another
route owner or synchronization path. Odoo remains responsible for occupancy
correlation, native tariff/sale/reversal effects and exact acknowledgement.
The package remains unverified until its failure-first and corrected heads run
on the VPS with the matching Odoo owner.
