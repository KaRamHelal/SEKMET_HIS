# Changelog

## SRX unreleased

- Advance to `7.2.0.0.3`: allow a clinician with bed-read authority to end a
  bedless visit while requiring `Assign Beds` before any occupied-bed release.

- Advance the SRX downstream runtime version to `7.2.0.0.2`: remove the bundled
  OWA and its LegacyUI admin links; wards, beds, bed types and bed tags are
  administered in O3 (`esm-bed-management-app`, HIS-0034 S6).

- Advance the SRX downstream runtime version to `7.2.0.0.1`. Ordinary bed
  assignment, transfer, unassignment and ended-visit release now require only
  `Assign Beds`; admission-location configuration and manual interval
  correction retain their administrative guards.

- Make native bed occupancy intervals monotonic and revisioned, with immutable
  assignment-time bed, bed type, ward and optional room UUID context.
- Add the reasoned correction behavior to the existing REST assignment update
  and preserve existing privileges and unsupported create/delete boundaries.
- Stop encounter-time edits from rewriting occupancy, converge bed availability
  on encounter void without nested transactional saves, and preserve complete
  BedType state during unassignment.
- Qualify the inherited API fixture so regression tests reach product behavior
  instead of duplicate-key or impossible-interval setup failures.
- Align all existing API and OMOD assignment fixture rows with the native
  non-null revision zero introduced by the retained optimistic-lock mapping.
