# OpenMRS OCL content

## What it is

Open Concept Lab (OCL) data is the reference vocabulary used by OpenMRS:
clinical concepts, diagnoses, drugs, laboratory tests, form questions, coded
answers, sets and mappings. It is configuration/reference data, not patient
data. OpenMRS is its system of record after import; O3, REST/FHIR, reporting and
approved integrations consume it through existing OpenMRS contracts.

The source ZIPs are immutable collection snapshots. They overlap because many
collections reuse CIEL concepts and mappings. A collection version identifies
the package, while each concept or mapping has its own stable `url`,
`version_url` and revision timestamps. Item chronology—not ZIP order—determines
which duplicate is canonical.

## Pinned source inventory

Reference Application core contributes two archives, pinned Reference
Application Demo 1.9.2 contributes 21, and the Ozone distro contributes the
SEKMET CIEL collection (below). Counts describe source entries before
cross-collection deduplication. The Reference Application archives are the
latest OCL releases as of 2026-09-23 (HIS-0020 D199); each is the exact file OCL
serves for that collection version, under OCL's own file name.

| Archive | Collection | Version | Concepts | Mappings |
|---|---|---:|---:|---:|
| `openmrs_CIELImmunizationContent_v12_autoexpand-12.2025-08-11_033345.zip` | CIEL Immunization | 12 | 61 | 327 |
| `openmrs_PD_v8_autoexpand-8.2025-08-11_031911.zip` | PD | 8 | 32 | 133 |
| `openmrs_BasicDrugs_v6_autoexpand-6.2025-09-22_081023.zip` | Basic Drugs | 6 | 165 | 805 |
| `openmrs_BasicLabTests_v25_autoexpand-25.2025-11-19_081008.zip` | Basic Lab Tests | 25 | 523 | 2,964 |
| `openmrs_Billing_202410302350_autoexpand-202410302350.2024-10-30_204428.zip` | Billing | Billing_202410302350 | 94 | 264 |
| `openmrs_CCD_v14_autoexpand-14.2024-11-01_043356.zip` | CCD | 14 | 88 | 516 |
| `openmrs_CDU_v8_autoexpand-8.2026-08-21_172233.zip` | CDU | 8 | 213 | 742 |
| `openmrs_CIELAllergySet_v7_autoexpand-7.2025-08-11_004701.zip` | CIEL Allergy Set | 7 | 116 | 690 |
| `openmrs_CIELMentalHealthContent_v1_autoexpand-1.2025-06-12_203254.zip` | CIEL Mental Health | 1 | 14 | 74 |
| `openmrs_CLF_v7_autoexpand-7.2025-08-11_002629.zip` | CLF | 7 | 33 | 71 |
| `openmrs_DeathCause_v11_autoexpand-11.2025-11-19_070349.zip` | Death Cause | 11 | 8 | 66 |
| `openmrs_DeathCause_v9_autoexpand-9.2025-10-27_160004.zip` | Death Cause | 9 | 7 | 66 |
| `openmrs_DemoPrograms_v2_autoexpand-2.2023-11-18_173351.zip` | Demo Programs | 2 | 4 | 19 |
| `openmrs_DemoQueueConcepts_v4_autoexpand-4.2025-08-08_192126.zip` | Demo Queue | 4 | 11 | 9 |
| `openmrs_DiagnosesStarterKit_v4.1_autoexpand-4.1.2025-07-16_045128.zip` | Diagnoses Starter Kit | 4.1 | 2,186 | 13,472 |
| `openmrs_DrugDispense_v3_autoexpand-3.2025-08-11_031853.zip` | Drug Dispense | 3 | 45 | 189 |
| `openmrs_GenericDemoForm_v3_autoexpand-3.2022-02-25_043204.zip` | Generic Demo Form | 3 | 11 | 2 |
| `openmrs_IPD-DEMO_v1.4.0_autoexpand-1.4.0.2024-10-19_015216.zip` | IPD Demo | 1.4.0 | 12 | 53 |
| `openmrs_SOAPTemplate_v1_autoexpand-1.2023-03-31_074221.zip` | SOAP Template | 1 | 4 | 0 |
| `openmrs_SOAP_v2_autoexpand-2.2026-06-24_193813.zip` | SOAP | 2 | 518 | 2,816 |
| `openmrs_StockManagementConcepts_v1_autoexpand-1.2025-09-22_094818.zip` | Stock Management | 1 | 27 | 86 |
| `openmrs_VitalSignCodes_v1_autoexpand-1.2023-02-28_084421.zip` | Vital Sign Codes | 1 | 1 | 7 |
| `openmrs_procedures_v11_autoexpand-11.2026-05-30_231803.zip` | Procedures | 11 | 75 | 284 |

The former Ozone BasicDrugs v2 archive is excluded: Demo v6 contains all 16 of
its concepts and all 74 mappings at newer revisions. DeathCause v9 and v11 both
remain source inputs because one mapping in v9 is newer than the revision
carried by v11; v11 is still DeathCause's latest release.

The Ozone distro's own input lives in Initializer's native OCL domain,
`ozone/ozone/distro/configs/openmrs/initializer_config/ocl/`:

| Archive | Collection | Version | Concepts | Mappings |
|---|---|---:|---:|---:|
| `SEKMET_SEKMETDictionary_v1_autoexpand-v1.2026-08-21_183242.zip` | SEKMET Dictionary (`/orgs/SEKMET/collections/SEKMETDictionary/`, public) | v1 | 4,079 | 19,258 |

It references CIEL `v2026-08-24` concepts that no Reference Application
collection provides: laboratory tests, lab panels, radiology/imaging and
procedures with their answer and set-member closure, and the CIEL drugs and
dosage forms that the packaged national drug catalogue
(`ozone/ozone/distro/configs/openmrs/initializer_config/drugs/`) points to. A later refresh
releases a new collection version and replaces this archive.

## Canonical bundle

At distro `prepare-package`, `merge-ocl-bundle.groovy` derives the exact
archive paths and SHA-256 digests from the two pinned source-content packages
and the Ozone distro's own OCL domain,
reconciles generated staging to that inventory, and produces:

- `ocl/srx-ocl-bundle.zip` — one Initializer-compatible `export.json` with
  7,955 unique concepts and 40,872 mappings (48,827 items; 40,882 selected,
  10 dropped as below) for the
  24 inputs above;
- `ocl/srx-ocl-bundle-manifest.json` — source paths, SHA-256 digests,
  collection provenance, counts, collision choices, name normalizations and
  bundle digest.

Concepts and mappings are grouped separately by stable `url`. Freshness uses
`version_updated_on`, then `version_created_on`, then `updated_on`. Equal item
versions with serialization differences use the timestamp encoded in the
source archive filename; OCL's top-level `export_time` is an elapsed-duration
field and is not chronology. Ambiguous ties fail the build.

The selected concept revision is then held to OpenMRS's per-locale name rules
(`ConceptValidator`): no name repeated once trimmed and case-folded (short
names excepted), no empty name, at most one fully specified, one short and one
locale-preferred name. CIEL content on OCL does not always hold them, and the
importer then rejects the concept and every mapping from it. The merger drops
empty names and repeats (keeping the fully specified, then the preferred,
then the earliest name), keeps one fully specified and one preferred name
(the preferred fully specified one, else the first) and demotes the rest to
synonyms; each change is recorded under `name_normalizations`, and a concept
still breaking a rule fails the build (HIS-0020 D204). 65 of the 7,955
concepts are normalized; counts are unchanged.

A `CONCEPT-SET` or `Q-AND-A` mapping becomes a concept-to-concept link, and
the importer rejects one whose target is neither a bundle concept nor reachable
through a `SAME-AS` mapping (with `fail_on_error` that stops OpenMRS). Such
mappings are dropped and recorded under `dropped_mappings` (HIS-0020 D205):
eight CIEL set memberships of drugs CIEL has retired, and the arterial blood
gas panel's member 5088 "Temperature (C)", which SEKMET defines only later
through the Reference Application CSV. The importer also uses a link's
`external_id` as the stored link's UUID: DemoQueueConcepts v4 repeats its
Service → Clinical Consultation link without one beside the original that
carries it (`6b100fd4…`), so that identity-less duplicate is dropped too; any
other identity-less link fails the build. The expected counts are exact (9
and 1).

A concept's default name (preferred, else fully specified; compared case-
and accent-insensitively) must be unique across the bundle and every shipped
concept CSV: OCL loads first on an empty database and OpenMRS then rejects a
later row reusing it under another UUID. `verify-openmrs-distro-provenance.sh`
checks the final bundle and final concept CSVs together. The Reference Application demo drug concepts and drugs
duplicated CIEL and are excluded by the Ozone distro POM (HIS-0020 D206); the
demo surgery form's two anesthesia answers use CIEL 161914/161916 (D207).

The output is canonically sorted and uses fixed ZIP metadata. Therefore the
same inputs produce the same bytes and Initializer checksum across releases.
Initializer imports the one bundle through the unchanged native Ozone OCL
seeding path. Consolidation changes only the packaged input set; it does not
replace, wrap or tune the importer's transaction, retry, validation or
error-recording mechanics. Indexing is a platform setting: OpenMRS runs
Hibernate Search with `read-sync` (HIS-0020 D203), because the default
`write-sync` makes each imported item wait for a Lucene disk commit.

## Repository archival boundary

Git archives the exact upstream OCL ZIP bytes under their owning content
packages, each package's upstream tag/commit provenance, the merger and tests,
and this accepted ownership/collision policy. Those immutable blobs ensure the
accepted dictionary can still be rebuilt if an upstream export later moves or
disappears.

Do not commit generated `target/` bundles or manifests, Initializer checksum
files, OpenMRS database rows, import logs, runtime evidence, credentials or
patient data. An accepted release preserves its generated bundle manifest and
timing/import receipts with the release evidence outside Git.

When an approved source export is replaced, keep only the current active ZIP in
the content package and rely on Git history for the retired bytes. Multiple
versions remain active inputs only when an item-level reason is documented,
such as the DeathCause v9/v11 chronology anomaly. Never recompress or edit an
upstream ZIP merely to rename it; its archived SHA-256 must describe the exact
received artifact.

## Concept CSVs replace OCL mappings

Initializer loads OCL before the concepts CSV domain, and its
`MappingsConceptLineProcessor` clears every mapping of a concept that a
concepts CSV defines before applying that row's mapping columns. A concept
defined in both therefore keeps only the mappings its CSV row lists, and the
OCL importer later treats the cleared mappings as already imported. The
Reference Application demo CSVs carry each CIEL concept's own `CIEL:<id>` and
the CIEL LOINC mappings clinical exchange needs (vital signs, the vital-signs
set, serum potassium, HIV viral load, positive/negative answers); other OCL
mappings of those concepts are intentionally not copied into CSV columns.
