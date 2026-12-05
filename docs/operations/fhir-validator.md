# Official HL7 FHIR Validator diagnostic

A pinned diagnostic that runs the official HL7 FHIR Validator
(`validator_cli.jar`, from `hapifhir/org.hl7.fhir.core`) against a live
SEKMET FHIR R4 boundary
([clinical exchange profile](../architecture/fhir/clinical-exchange-profile.md)).
It is an optional runtime inspection aid, not an automated CI gate — see
[Boundaries](#boundaries) below.

## What is provided

| Component | Exact upstream | Pin location |
|---|---|---|
| HL7 FHIR Validator | `hapifhir/org.hl7.fhir.core` release `6.10.4`, asset `validator_cli.jar`, SHA-256 `1106b9d58f9e363e47bea7c4fc065841e5fc91fe9d062775c3bfdd212bd653cc` | `tools/fhir-validator/validator-pin.csv` |
| Java runtime | `eclipse-temurin:21.0.12_8-jre-jammy`, digest `sha256:61d6c7b34d36aee3f45d043101259f97f3c6d428dc2a6f75513789983c5e254f` | this document (below) |

The runtime is an unmodified upstream JRE base image (no custom repository
build step required). The Jammy (Ubuntu 22.04) base does not bundle `curl` or
`jq`; `tools/fhir-validator/fhir-validate.sh` installs them via `apt-get` on
first use inside the ephemeral container if missing — this adds a few seconds
per run and is expected.

## Prerequisites

- Docker on a host that can reach the target SEKMET FHIR and Keycloak endpoints
  (typically the deployment host). No host Java installation is required.
- OAuth `client_credentials` for a machine client in the `sekmet` realm, passed
  only as ephemeral `docker run -e` environment variables — never written into
  the repository or shell history:
  - **Dedicated read-only partner client (recommended):** set
    `OAUTH_CLIENT_ID=sekmet-partner` and supply `OAUTH_CLIENT_SECRET` from your
    restricted partner-credential custody file (see
    [External FHIR partner access](fhir-partner-access.md)).
  - **Default internal client:** omit `OAUTH_CLIENT_ID` (defaults to `eip`) and
    export `OAUTH_CLIENT_SECRET` from `/run/srx-his/secrets/application.env`.
- If your deployment uses custom domains in `deploy/site.env`, also pass
  `SEKMET_FHIR_BASE_URL` and `SEKMET_AUTH_BASE_URL`.

## Persistent cache and run history

This diagnostic stores its verified JAR cache and run history in a dedicated
host directory outside the repository checkout (for example
`/opt/srx-fhir-validator/`). It is **not** `/opt/srx-his-state`, is **not**
managed by `tools/srx-gc.sh`, and runs no clinical service.

```text
/opt/srx-fhir-validator/
  cache/    # persistent jar cache, re-verified by SHA-256 on every run
  runs/
    index.ndjson        # one line per run: timestamp, check type, verdict, issue counts
    <run-id>/           # full output for that run
      metadata.json     # live CapabilityStatement snapshot
      outcome.json      # the validator's OperationOutcome/Bundle
      validator-stdout.txt / validator-stderr.txt
```

Create it once before first use:

```bash
sudo mkdir -p /opt/srx-fhir-validator/cache /opt/srx-fhir-validator/runs
sudo chown "$(id -u):$(id -g)" -R /opt/srx-fhir-validator
```

## Running it

From the repository checkout root, export `OAUTH_CLIENT_ID` (for example
`sekmet-partner`) and `OAUTH_CLIENT_SECRET` into the current shell session
only, then run:

```bash
docker run --rm \
  -v "$PWD/tools/fhir-validator:/diag:ro" \
  -v /opt/srx-fhir-validator/cache:/cache \
  -v /opt/srx-fhir-validator/runs:/runs \
  -v "$PWD/contracts/fhir-clinical-exchange-capability.json:/contract/fhir-clinical-exchange-capability.json:ro" \
  -e OAUTH_CLIENT_ID \
  -e OAUTH_CLIENT_SECRET \
  -e SEKMET_FHIR_BASE_URL \
  -e SEKMET_AUTH_BASE_URL \
  eclipse-temurin@sha256:61d6c7b34d36aee3f45d043101259f97f3c6d428dc2a6f75513789983c5e254f \
  sh /diag/fhir-validate.sh
```

Invoke the script through an explicit `sh` so execution does not depend on
host filesystem executable bits.

Every run checks the live `CapabilityStatement` and a sample of every supported
resource:

| Check | Fails the run when |
|---|---|
| Discovery | anonymous `/metadata` is not `200` (discovery is public through the facade whitelist) |
| Internal host | any `http://openmrs:8080` appears in the statement |
| Advertised definitions | any `operation.definition` canonical does not return `200` to an external caller — the validator loads packages only and never dereferences these |
| Published surface | the live statement, normalized by `capability-surface.jq`, differs from `contracts/fhir-clinical-exchange-capability.json` in any resource, interaction, search parameter, include, reverse include, or operation |
| Instance fetch | any supported resource cannot be read as a client reads it (`?_count=`, or `?patient=` for `Procedure`) |
| HL7 validation | the validator reports any `error` or `fatal` on the statement or on any sampled resource |

The validator's `information` lines for unresolved `OperationDefinition`
canonicals are expected and do not fail the run; the "Advertised definitions"
check is the authoritative resolution test. `SRX_FHIR_VALIDATOR_SAMPLE`
(default `5`) sets the per-resource sample size.

Sampled resource bodies can carry clinical content, so they are validated and
deleted inside the run; only the validator's `outcome.json`, the per-file
`errors-by-file.txt`, the fetch statuses, and the surface diff are kept.

The script prints one summary line,
`FHIR_VALIDATOR_RUNTIME=PASS|FAIL check=... issues=N errors=N discovery=... internal_refs=N unresolved_definitions=N surface=match|drift instance_fetch_failures=N run=<id>`,
and exits non-zero on any failing check or earlier failure (checksum
mismatch, unreachable endpoint, missing credential). Full detail for that run,
including the resolved-definition list, is under
`/opt/srx-fhir-validator/runs/<run-id>/`.

**Cache caveat when judging a result.** HAPI caches the `CapabilityStatement`;
any `Cache-Control: no-cache` request rebuilds it with that caller's host. A
clean result immediately after such a request does not reflect cold-startup
behaviour — validate internal-host rewriting after an OpenMRS restart.

## Updating a pin

Review the new upstream validator release or JRE image, update both
`tools/fhir-validator/validator-pin.csv` (`release_tag`/`sha256`) and this
document's JRE digest together, and re-run the validator to verify the checksum
gate. Never use `latest` for either pin.

## Retention

Runs are kept for `SRX_FHIR_VALIDATOR_RETAIN_DAYS` (default `90`) *and* at
least the most recent `SRX_FHIR_VALIDATOR_RETAIN_MIN_RUNS` (default `20`),
whichever keeps more. Retained output never includes sampled resource bodies;
they are deleted before the run finishes.

## Boundaries

This tool is a diagnostic aid, not a release authority. It complements — and
does not replace — the measured boundary in
[`docs/architecture/fhir/clinical-exchange-profile.md`](../architecture/fhir/clinical-exchange-profile.md)
or existing FHIR/EIP tests. It does not run in Docker Compose, the Maven
reactor, `deploy/srx-compose.sh`, or static CI, and is not listed in
`testing/test-catalog.yaml` or `deploy/application-component-lock.json`.
