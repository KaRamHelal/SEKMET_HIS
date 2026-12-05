# FHIR R4 Clinical Exchange

OpenMRS is the clinical FHIR R4 owner in SEKMET HIS. SENAITE (LIMS), Orthanc
(PACS), and Odoo (ERP/billing) are not exposed directly over FHIR; cross-system
data flows through the dedicated `eip-<a>-<b>` integration services.

| Resource | Purpose |
| --- | --- |
| [Clinical exchange profile](clinical-exchange-profile.md) | Advertised FHIR R4 resources, interactions, authentication, configuration provenance, and known conformance gaps |
| [Machine-readable capability contract](../../../contracts/fhir-clinical-exchange-capability.json) | Canonical normalized `CapabilityStatement` checked statically and against live deployments |
| [FHIR validator operations](../../operations/fhir-validator.md) | Running the pinned HL7 FHIR validator and capability-drift checks |
| [External FHIR partner access](../../operations/fhir-partner-access.md) | Provisioning, rotating, and revoking the read-only `sekmet-partner` OAuth 2.0 client |
