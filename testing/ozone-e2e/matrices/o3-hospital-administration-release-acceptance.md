# O3 hospital administration release acceptance

## Purpose and verdict

Hospital staff administer wards and beds, concept imports, metadata mappings,
appointment clinics and service hours (HIS-0020 D228, HIS-0027) and patient flags in O3 without a
developer (HIS-0034). This matrix accepts
those surfaces through a fresh normal system Chrome profile, the canonical W1
portal and Keycloak entry and a real `sekmet-50` (`hospital-admin`) login.
HADM-10 alone uses `sekmettest` (`golden-test`), because it proves a technical
capability that hospital administration must not have.

Run the English rows, then HADM-11 in Arabic, selected on the shared `/login` page. Use unique
`HADM-<exact-source>-<UTC>` markers for every created ward, source, mapping,
priority, tag, saved query and flag. Continue through independent rows and
report all failures together.

A release fails this matrix when a required action is unavailable, unauthorized
for `sekmet-50`, fails to persist, shows raw server text or untranslated keys,
changes an unrelated record or leaves residue after cleanup.

| ID | Scenario | Required visible and persisted result |
|---|---|---|
| HADM-01 | System Administration cards | From the O3 app menu, System Administration shows Manage beds, Manage concepts (Open Concept Lab), Metadata mapping and Manage flags cards; each opens its page in the same session. No LegacyUI or `/owa/` page is needed for any function in this matrix. |
| HADM-02 | Create and edit a ward with a bed layout | Bed Management Wards adds a marked ward under a chosen department with a 2 × 3 layout; the list shows its parent, `0 / 0` beds and the layout. Bed allocation offers the ward; a marked bed placed at row 1, column 1 appears on the ward. Editing the ward name persists after reload. |
| HADM-03 | Layout guard | Shrinking that ward's layout to 0 × 0 while the bed occupies row 1, column 1 is refused with a translated explanation; the layout is unchanged after reload. |
| HADM-04 | Open Concept Lab | The OCL page shows the subscription, the previous imports list and one existing import's item details without an access error. No import is started. |
| HADM-05 | Metadata source and mapping lifecycle | Add a marked source; add a marked mapping of type Location that points to a location chosen by name; the list shows the location's name, not a UUID. Edit it to another location, then remove the mapped item (the mapping stays and lists as unmapped), then retire the mapping and the source; both leave the lists. |
| HADM-06 | Core mapping guardrail | Editing `emr.primaryIdentifierType` to a different identifier type shows the core-workflow warning and keeps Save disabled until the confirmation is ticked. Cancel without saving; registration still uses the original identifier type. |
| HADM-07 | Flag set-up without SQL | Add a marked red priority and a marked tag. In the Cohort Builder, save a marked query that selects one known patient. In Manage flags, add a flag whose rule is that saved query, with an Arabic message, the priority and the tag. SQL and Groovy rule types are not offered. |
| HADM-08 | Flag on the chart | The matching patient's chart shows the flag message in the priority's colour; a non-matching patient's chart does not. Edit flags switches it off for the matching patient and back on; each state survives reload. |
| HADM-09 | Flagged patients, tags and re-evaluation | The flag's Flagged patients dialog lists the matching patient with a chart link; Re-evaluate completes and the list is unchanged. Filtering Manage flags by the marked tag lists only the marked flag; Re-evaluate all completes and reports the number of flags re-evaluated. |
| HADM-10 | Scripted flags stay technical | As `sekmettest`, Manage flags offers SQL and Groovy rule types and saves a marked SQL flag; as `sekmet-50`, that flag shows no edit, re-evaluate or delete action. Delete the SQL flag as `sekmettest`. |
| HADM-13 | Appointment service hours | Appointments **Clinics & schedules** opens for `sekmet-50`. For General Medicine, empty hours and no weekly schedule accept a booking with a named provider at any time. Add a weekly row for one provider; it saves, reloads and every control of the row sits inside the workspace panel. A booking with that provider outside the row is refused with "outside the service or provider schedule". Remove the row and save; the service shows no weekly schedule. |
| HADM-14 | Specialty clinics and clinic-first booking | In **Clinics & schedules**, choosing Cardiology Clinic lists only its service; an administrator adds a clinic with English and Arabic names and a walk-in queue, then retires it. On the dashboard the **Clinic** selector narrows the list to that clinic's appointments. **Create new appointment** at Cardiology Clinic offers its service, lists doctors scheduled that day first and shows the service hours; the booking saves at that clinic. In Arabic the clinic and service names show in Arabic. |
| HADM-11 | Arabic | Sign out through the shared sign-out, choose Arabic on the shared `/login` page and sign in again (SEKMET's only language selector; O3 has none by design). Every page and dialog above renders right to left with Arabic labels and messages, no raw translation keys and no clipped controls; the ward form asks for the Arabic location name; the Arabic flag message renders correctly on the chart. |
| HADM-12 | Cleanup and neighbours | Delete the marked flag, priority, tag and saved query; delete the marked bed and retire the marked ward. Wards, bed allocation, metadata mappings, flags and the matching patient's chart show no marked residue, and pre-existing records are unchanged. |

For every row retain the visible URL and rendered state, the relevant request
status and console errors, and each created object's UUID. Supporting owners:
`platform/openmrs-module-patientflags` (`FlagServiceTest`), the Bed Management,
Metadata Mapping and OCL REST resources, and the managed-profile verifier
`tools/verify-sekmet-access-profiles.sh`.
