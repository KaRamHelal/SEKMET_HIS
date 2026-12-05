# FHIR

SEKMET's FHIR R4 boundary: what it exposes, where its values come from, and
what remains before any external interoperability claim.

OpenMRS is the clinical FHIR owner. SENAITE owns the central LIMS, Orthanc
imaging and Odoo finance; none is directly exposed through this profile. Data
crosses application ownership through the existing `eip-<a>-<b>` services, not
through a second public API.

| Document | Answers |
| --- | --- |
| [Clinical exchange profile](clinical-exchange-profile.md) | What the accepted release actually exposes — resources, interactions, search parameters, unsupported operations and known conformance defects |
| [Configuration provenance](configuration-provenance.md) | Where each emitted value is stored, seeded and resolved, and which module constants are decoys |

## Status

The profile is a **draft**. It records the measured boundary; it does not
publish a partner API, authorize a credential or permit a marketing claim.

`PROD-C01` is `UNSELECTED`. Its ten sub-gates `FHIR-P01` to `FHIR-P10` and the
permitted claim text live in
production readiness.
Work is sequenced in
HIS-0022;
its measurements and decisions are `HIS-0022-D-22` through `HIS-0022-D-24`.

Six of the remaining gaps are consumer-shaped — a sandbox, an integration kit,
a dedicated partner credential and an independent verification run. The
dedicated credential now exists for one external verifier, as a read-only slice
of HIS-0031. See [external FHIR partner access](../../operations/fhir-partner-access.md).
The sandbox, the kit and `PROD-C01` remain deferred.

## Before changing anything here

Read the profile first. Several of its values are **not** where they appear to
be: the SNOMED system URI is a database row rather than the module constant
that holds the same name, and the default page size is a distro global property
that overrides the module's own fallback by a factor of 100. Provenance records
each trap.
