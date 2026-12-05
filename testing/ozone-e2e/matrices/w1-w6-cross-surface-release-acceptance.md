# W1-W6 cross-surface release acceptance

## Purpose and verdict

This is the canonical current definition of the six SEKMET cross-surface
workflow families first proven during the Golden milestone. It supersedes plan
copies as the definition used for future release acceptance; old plans retain
their exact historical results only.

Execute the complete applicable matrix against one exact ready release. Use a
fresh normal system Chrome profile, real `sekmet-50` login and unique
source-linked business markers. Continue after independent failures and issue
one collective verdict after W1-W6. Any failed row blocks acceptance of that
release.

| ID | Browser action and required evidence | Complementary automation |
|---|---|---|
| W1 | Enter through the shared SEKMET portal and branded Keycloak, authenticate once, open Clinical, ERP, Laboratory and Analytics without another prompt, prove the intended ordinary role boundary, canonical session behavior, locale and zero unexpected external request. | `sekmet-branded-milestone.spec.ts` and the four `keycloak-*-flows.spec.ts` owners |
| W2 | Create one uniquely marked OpenMRS patient and visit in Clinical; prove exactly one current Odoo customer and Analytics identity, then update supported demographics in place without duplicates. | `odoo-openmrs-flows.spec.ts` and `openmrs-superset-flows.spec.ts` |
| W3 | Place a Clinical laboratory order; prove the same order reaches SENAITE, Odoo and Analytics, then publish an authorized SENAITE result and prove it returns to Clinical and Analytics. | `openmrs-senaite-flows.spec.ts`, `odoo-openmrs-flows.spec.ts` and `openmrs-superset-flows.spec.ts` |
| W4 | Create, revise and discontinue a structured medication order; prove one current Odoo financial line, current Analytics state, intended price/availability presentation and no duplicate effect. | `odoo-openmrs-flows.spec.ts`, `odoo-superset-flows.spec.ts` and the supporting Odoo authority verifier |
| W5 | Create uniquely marked clinical and financial activity, prove both source connectors and every declared Flink job remain running, then observe the correlated current datasets and published Superset dashboards. | `openmrs-superset-flows.spec.ts` and `odoo-superset-flows.spec.ts` |
| W6 | Update and cancel selected patient, laboratory, medication, appointment, condition and observation facts; after queues settle, prove neighboring records survive, current downstream state is exact and no duplicate or stale active record remains. | `odoo-openmrs-flows.spec.ts`, `openmrs-senaite-flows.spec.ts`, `openmrs-superset-flows.spec.ts` and `odoo-superset-flows.spec.ts` |

### W2-W6 lifecycle recovery rows

These are required continuations of the owning W2-W6 journeys, not separate
workflows or automation owners.

| ID | Action and required evidence | Existing owner |
|---|---|---|
| W-CR | Correct each selected fact through its supported native action: update an unsigned/current fact where supported, or discontinue and replace a signed request. Preserve the original audit lineage and prove exactly one current downstream effect. | The applicable W2-W6 row and its listed automation |
| W-CA | Cancel the selected appointment, laboratory request and medication request through their supported native actions. Prove only the correlated downstream effect is inactive/removed and neighboring facts survive. | W3, W4 and W6 |
| W-OU | With the applicable EIP boundary deliberately unavailable, perform one uniquely marked supported source action, prove the source remains authoritative and no false downstream success is shown, then restore that same boundary. | W2-W6 asynchronous-boundary owners |
| W-RP | After W-OU, allow persistent retry and deliberately repeat the same source/current-state input once. Prove convergence occurs exactly once with no duplicate customer, request, charge, result, stock or Analytics row and no lost neighboring state. | Existing EIP, browser and Analytics owners listed above |
| W-FR | After every queue settles and after one restart-bounded reread, compare source and destination identifiers/current values, queue state and neighboring facts. Acceptance requires zero unexplained backlog, duplicate, stale active effect or unrelated mutation. | Existing runtime verifier plus the applicable W2-W6 owners |

## Shared observations

Every UI step records the visible start/end URL, rendered outcome, page and
console errors, failed responses and unexpected external hosts. Every
propagation step records source and downstream identifiers plus the matching
business value, without recording patient-identifying content. Wait for the
owning asynchronous boundary by correlated state rather than arbitrary sleeps.

The matrix passes only when all six rows and every applicable lifecycle recovery
row pass on the same exact release and W-FR shows zero unexplained queue
backlog, duplicate effect or unrelated-record mutation.
