# SRX changelog

## 3.0.10.0.9 — 2026-10-01

- Groovy flag evaluation no longer can hang: the caller waited for a single notify that the evaluator thread could send before the caller started waiting (both synchronize on the same object). The caller now waits until the evaluation is marked done.

## 3.0.10.0.8 — 2026-10-01

- The flag cache refresh also holds `Get Global Properties` while it reads `patientflags.username`: OpenMRS 2.8 authorizes `getGlobalProperty`, so a Groovy flag evaluated or validated from the anonymous evaluator thread on a fresh server failed with privilegesRequired. Tests use the relocated 2.8.8 test patient 1003.

## 3.0.10.0.7 — 2026-10-01

- Tests add Serialization XStream (test scope): the Reporting Spring context they load declares a serializer built on it.

## 3.0.10.0.6

- Consume FHIR2 `4.2.0.0.3-SNAPSHOT` (HIS-0028 D11); no Patient Flags
  behavior changes.

## 3.0.10.0.5

- A flag staff switch off for a patient stays off when the flag or the patient
  is evaluated again (flag save, Re-evaluate, Re-evaluate all, and the
  evaluation that follows clinical data changes). Before, evaluation created a
  new active patient flag beside the switched-off one.

## 3.0.10.0.4

- Remove the LegacyUI flag pages, their controllers, validators, portlet and
  dashboard extensions, the Reference Application fragment and app
  definitions, and the Patient Flags properties API that only they used. O3
  (`esm-patient-flags-app`) is the flag administration and chart surface
  (HIS-0034 S6).
- Drop the `uiframework` and `legacyui` dependencies and the message keys no
  remaining code reads; the three server messages that reach O3 have Arabic.

## 3.0.10.0.3

- Refreshing the flag cache after a flag, priority or tag save no longer
  requires the saving user to hold `Manage Privileges` when the configured
  flag user is a superuser; the lookup runs under a proxy privilege, like the
  user lookup beside it.

## 3.0.10.0.2

- Compile the saved-query evaluator against the calculation API, which
  reporting's `EvaluationContext` implements; no behaviour change.

## 3.0.10.0.1

- Add `SavedQueryFlagEvaluator`: a flag's criteria can be a query saved in the
  O3 Cohort Builder (reporting `PatientDataSetDefinition` UUID).
- Require `SQL Level Access` to save SQL or Groovy flags.
- Declare the `View Patient Flags` and `Manage Patient Flags` privileges.
- Add the `flag` search parameter to the `patientflag` REST resource.
- Remove the empty CQL evaluator stub and the unserved embedded OWA.
