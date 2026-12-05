# Golden acceptance uses the single live deployment

Date: 2026-09-03
Status: accepted
Authority: Project maintainers

## Decision

Golden is an acceptance state of one exact release from `main`, not a separate
deployment. The sole canonical application runtime is the live Compose project
`ozone-docker-compose` with release state under `/opt/srx-his-state`. A Golden
release is formed, deployed, converged, verified and explicitly accepted in
that same runtime.

The project does not support creating, adopting into, deploying or starting a
second parallel Compose project or separate state directory for acceptance.
Additional public hostnames, when enabled, route to the same accepted live
deployment and do not create another database, volume set, network, EIP home,
Analytics store or release receipt.

Golden remains durable without continuously running containers. Its durable
identity is the accepted source commit, exact release manifest and distro,
immutable image digests, versioned Golden receipt, evidence-only Git revision
and tag, plus the backups required by the accepted release. Stopping the live
application does not change those identities or revoke acceptance. A later
recreation selects that same compatible release through
`deploy-release <release-id>` in the canonical live scope; it does not adopt it
into another scope or rebuild it.

## Supersession and retained history

This decision supersedes the deployment topology in
Decision 0014 and the isolated
adoption consequence in
[Decision 0018](0018-golden-rc2-authentication-and-recovery.md). Golden v2's
versioned receipt and historical runtime evidence remain immutable and may
truthfully record that two deployments existed during RC2 verification. That
historical observation is not current architecture or permission to recreate
the duplicate.

Historical duplicate container topologies were retired so that only one
canonical live runtime and state directory (`/opt/srx-his-state`) exist.

## Consequences

- RC3 and later Golden acceptance run every lifecycle, runtime, integration,
  browser, rollback and reactivation gate against one exact release in the
  canonical live deployment.
- Maintainer acceptance publishes evidence for that already-proven live
  release; it does not trigger an adoption, clone, second Compose project or
  second set of services.
- `build --build-only` remains inert. `build` and `deploy-release` remain the
  only release-forming and existing-release lifecycle owners respectively.
- Source promotion to `main`, Golden acceptance, immutable publication,
  deployment and whether containers are currently running remain distinct
  evidence states.
- Any legacy dual-stack references are retired and unsupported.
- This decision performs no build, deployment, activation, reset, reseed,
  database write, volume deletion or application-state mutation.
