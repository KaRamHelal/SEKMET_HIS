# OpenMRS OCL content lifecycle

## Supported states

The canonical OCL bundle is built into every release, but a full seed occurs
only on the first OpenMRS startup against an empty database and empty
Initializer checksum state.

| Database | Bundle checksum state | Supported result |
|---|---|---|
| Empty | Empty | Import the complete canonical bundle once |
| Retained | Matching | Skip the unchanged bundle on restart |
| Retained | Changed by a release | Reconcile additions and newer revisions |
| Empty | Retained | Invalid: seed could be skipped |
| Retained | Missing | Invalid: causes unnecessary full reprocessing |

Treat the OpenMRS database and `openmrs-config-checksums` volume as a lifecycle
pair. A full state reset removes both; ordinary restart, activation, and
upgrade retain both. Never delete or edit one side by hand.

## Changing content

1. Review the persistent-data boundary in
   `contracts/ozone-protected-boundaries.yaml` before editing an OCL archive,
   merger rule, or importer behavior.
2. Replace or add the immutable export under its existing owner: a Reference
   Application collection in its content package, or the SEKMET CIEL collection
   in `ozone/ozone/distro/configs/openmrs/initializer_config/ocl/`. Download
   the exact file OCL serves for the released collection version under OCL's
   own file name rather than creating a parallel copy.
3. Run the warm build and verification gates (`build-check runtime-artifacts`
   and `verify-openmrs-distro-provenance.sh`). Inspect the generated manifest;
   every input and collision must be explainable.
4. For ambiguous equal-time revisions, record an explicit canonical item
   selection rather than relying on filename order or `is_latest_version` as a
   silent fallback.
5. Form a release candidate with `build --build-only` if you need to inspect
   the generated bundle before activating it.

Commit the exact received source ZIP and its owning package provenance. Do not
commit the generated merged bundle/manifest or copy runtime checksum/database
state back into the repository.

Removing a source archive does not delete concepts already stored by OpenMRS.
If an obsolete concept must disappear from supported use, author an explicit
OpenMRS retirement or migration and audit all consumers first.

## Verification

A warm build verification must confirm:

- zero OCL item errors: every concept passes OpenMRS's name rules after the
  merger's recorded normalizations;
- exactly 24 source inputs in the manifest and one runtime OCL ZIP; the Ozone
  distro's own archives are bound as `ozone-distro/<name>` inputs and never
  ship or export raw beside the merged bundle
  (`tools/verify-openmrs-distro-provenance.sh`,
  `tools/export-runtime-artifacts.sh`);
- 7,955 concepts, 40,872 exported mappings (40,882 selected, 10 recorded
  dropped concept links; 48,827 merged items total), and no duplicate output
  URLs;
- all mapping `from_concept_url` values resolve;
- a second identical build produces the same bundle digest;
- the OCL importer source and unit tests match native Ozone transaction, retry,
  and item-error mechanics.

On a cold first start (`build --cold`), capture the first-import duration, OCL
import/item counts, immediate concept-search visibility, restarts/OOM status,
and a subsequent unchanged restart proving no second import occurs. With
Hibernate Search configured for `read-sync`, the 48,827-item bundle saves
roughly 615 mappings per minute (about 75 minutes total). The concept CSVs
(about 14 minutes) and the 26,420 Egyptian drugs (about 34 minutes, ~770/min)
follow, so a complete cold first start takes roughly 2 hours 10 minutes.
`build --cold` sets the OpenMRS initialization wait to 4 hours and monitors
live database row growth across OCL items, concepts, and drugs.

## Failure and recovery

- A merger ambiguity or unexpected count is a source/build failure; do not
  weaken the guard.
- An item failure follows the native Ozone OCL error-recording and retry path;
  do not add an outer transaction or replay layer around it.
- Diagnose an interrupted import from `openconceptlab_import` and
  `openconceptlab_item`; do not edit those tables directly.
- Revert a failing source candidate rather than modifying a live distro or
  checksum volume.
