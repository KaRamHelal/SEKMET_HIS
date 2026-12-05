# OpenMRS OCL content lifecycle

## Supported states

The bundle is built into every release, but a full seed occurs only on the
first OpenMRS startup against an empty database and empty Initializer checksum
state.

| Database | Bundle checksum state | Supported result |
|---|---|---|
| Empty | Empty | Import the complete canonical bundle once |
| Retained | Matching | Skip the unchanged bundle on restart |
| Retained | Changed by an approved release | Reconcile additions and newer revisions |
| Empty | Retained | Invalid: seed could be skipped |
| Retained | Missing | Invalid: causes unnecessary full reprocessing |

Treat the OpenMRS database and `openmrs-config-checksums` volume as a lifecycle
pair. The authorized golden reset removes both; ordinary restart, activation
and upgrade retain both. Never delete or edit one side by hand.

## Changing content

1. Establish a protected persistent-data authorization before editing an OCL
   archive, merger rule or importer behavior.
2. Replace or add the immutable export under its existing owner: a Reference
   Application collection in its content package, the SEKMET CIEL collection
   in the Ozone distro's `initializer_config/ocl/`. Download the exact file OCL
   serves for the released collection version, under OCL's own file name. Do
   not add a parallel SRX copy.
3. Run the focused warm VPS build/test gates. Inspect the generated manifest;
   every input and collision must be explainable.
4. For ambiguous equal-time revisions, stop and record an explicit canonical
   item decision. Do not use filename order or `is_latest_version` as a silent
   fallback.
5. Form only an inert candidate. Activation and cold reconstruction require
   their own current authorization.

Commit the exact received source ZIP and its owning package provenance. Do not
commit the generated bundle/manifest or copy runtime checksum/database state
back into the repository. Preserve an accepted candidate's generated manifest
with its external release evidence.

Removing a source archive does not delete concepts already stored by OpenMRS.
If an obsolete concept must disappear from supported use, define an explicit
OpenMRS retirement/migration and assess every reader first. The BasicDrugs v2
removal needs no retained deletion because v6 retains the same stable items.

## Verification

On the VPS, use only the canonical wrapper and exact accepted source. A focused
warm verification must prove:

- zero OCL item errors: every concept passes OpenMRS's name rules after the
  merger's recorded normalizations;
- exactly 24 source inputs in the manifest and one runtime OCL ZIP; the Ozone
  distro's own archives are bound as `ozone-distro/<name>` inputs and, like
  every source archive, never ship or export raw beside the bundle
  (`verify-openmrs-distro-provenance.sh`, `export-runtime-artifacts.sh`);
- 7,955 concepts, 40,872 exported mappings (40,882 selected, 10 recorded
  dropped concept links) and no duplicate output URLs;
- all mapping `from_concept_url` values resolve;
- a second identical build produces the same bundle digest;
- the OCL importer source and focused unit tests match the native Ozone
  transaction, retry and item-error mechanics.

Cold acceptance is deliberately separate. When explicitly authorized, capture
the first-import duration, OCL import/item counts, immediate concept-search
visibility, restarts/OOM and a subsequent unchanged restart proving no second
import. The 53m53 baseline and 43m06 threshold were measured on the 24,872-item
bundle and no longer apply: the bundle is 48,827 items since HIS-0020 D199.
Under Hibernate Search's default `write-sync` the first cold import saved
about 205 mappings a minute (over three hours); with the platform's
`read-sync` (HIS-0020 D203) it saves about 615 a minute, about 75 minutes in
all. The concept CSVs (about 14 minutes) and the 26,420 drugs (about 34
minutes, 770 a minute) follow, so a cold first start takes about 2h10; the
OpenMRS initialization wait allows four hours under `build --cold`, the
first-start deployment. This cold-start duration is expected;
each cold acceptance run records the measured OCL phase as its baseline.

## Failure and recovery

- A merger ambiguity or unexpected count is a source/build failure; do not
  weaken the guard.
- An item failure follows the native Ozone OCL error-recording and retry path;
  do not add an outer transaction or replay layer around it.
- An interrupted import is diagnosed from `openconceptlab_import` and
  `openconceptlab_item`; do not edit those tables directly.
- A candidate that fails correctness or performance stays inert. Revert the
  source candidate rather than modifying a live distro or checksum volume.
