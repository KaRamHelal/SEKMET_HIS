# SEKMET deployed-frontend release acceptance

This directory is the canonical, maintained home for frontend acceptance
requirements against a deployed SEKMET release. It contains the human-visible
release matrices and retained diagnostic Playwright automation:

- [`matrices/`](matrices/) owns every current deployed-frontend release
  acceptance matrix;
- [`e2e/tests/`](e2e/tests/) owns non-blocking Playwright specifications that
  probe repeatable parts of those matrices; and
- [`e2e/utils/functions/`](e2e/utils/functions/) owns the shared application
  entry and interaction helpers.

The SRX [test catalogue](../test-catalog.yaml) is the executable inventory. A
matrix or specification is not a supported release-acceptance owner until its
path and applicability are recorded there. The project-wide
[testing strategy](../../docs/operations/testing-strategy.md) defines when and
where each lane runs.

Direct interactive browser verification in a clean Chrome profile (using real
SSO login — never injecting cookies, tokens, or storage) is the primary
authority for public redirects, rendered pages, responsive layout, network
behavior, and real user workflows. The imported Ozone Playwright suite is
executed diagnostically by [`tools/run-ozone-e2e.sh`](../../tools/run-ozone-e2e.sh),
which owns only the pinned Playwright runtime, dependency volumes, and spec-name
validation. Like upstream Ozone, it expects its caller to supply the target
environment, URLs, and credentials. Catalogue-owned live transactional runs use
[`tools/verify-d20-transactions.sh`](../../tools/verify-d20-transactions.sh);
with no arguments it runs the full applicable set, and with spec filenames it
runs that focused subset after reading host configuration from `deploy/golden.env`
and `deploy/site.env`. Playwright supplies repeatable diagnostics, assertions,
and traces; findings discovered during manual browser verification should also
be captured by updating or strengthening the closest existing Playwright spec or
helper.

## What belongs here

Put a matrix in this directory when it accepts behavior through a deployed
public frontend, crosses more than one application surface, or verifies an
application-wide browser invariant for a release. Matrices added while
implementing a feature must be moved here before acceptance rather than
remaining only in a plan, checkpoint, session note or temporary browser script.
Add or change diagnostic automation only when it remains useful alongside
manual browser acceptance verification.

Do not move component-owned unit, component or imported package E2E tests out
of `frontend-o3/**`; those stay beside their source and toolchain. Do not move
backend, database, EIP or exact-application verifiers out of `tools/` merely
because their outcome supports a browser workflow. Link those supporting
owners from the relevant matrix instead of creating a duplicate test path.

## Naming

- Matrix files use `<scope>-release-acceptance.md`.
- Cross-application Playwright files use
  `<source>-<destination>-flows.spec.ts`.
- Single-surface Playwright files use `<surface>-<behavior>.spec.ts`.
- Scenario IDs are stable and scope-qualified. `W1` through `W6` are reserved
  for the cross-surface workflow families; additional matrices use prefixes
  such as `CER`, `OFI`, `O3R` and `PACS`.
- Names must describe durable behavior. Do not put an RC number, date, task ID,
  session name, temporary release ID, `sample`, `misc` or `final` in a current
  acceptance filename or scenario ID.

Existing imported source filenames are provenance and need not be mechanically
renamed. New SRX release-acceptance owners follow these rules.

## Adding or changing frontend behavior

Every change to a user-visible workflow, role-visible action, cross-application
result, public route, locale, responsive layout, or browser security boundary
must review the closest matrix in [`matrices/`](matrices/). Map verified
behavior to the closest existing Playwright specification and shared helper,
repairing stale locators, fixtures, or assumptions when workflows change. Add a
new matrix only for a materially distinct release surface that no existing owner
covers cleanly.

Each accepted matrix row states the entry identity, starting surface, visible
action, persisted or propagated result, failure observers, and cleanup. Reuse
the canonical W1 portal/Keycloak entry and shared helpers; do not create a
direct application login, inject browser state, or duplicate selectors.

Release runs use unique source-linked markers and continue through independent
rows so one failure does not hide the rest of the defect set. Screenshots,
traces, and profiles stay outside the repository and are labelled with the exact
source SHA and release ID. Never record credentials, tokens, or patient
information.

These matrices are post-deployment browser acceptance gates, not build steps. A
release-forming build may reach `ready` without launching a browser, but full
acceptance verifies every applicable matrix against that exact already-built
deployment.

---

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
