# Official HL7 FHIR Validator diagnostic

A pinned, VPS-resident diagnostic that runs the official HL7 FHIR Validator
(`validator_cli.jar`, from `hapifhir/org.hl7.fhir.core`) against the live
SEKMET FHIR R4 boundary HIS-0022 delivered
(`docs/architecture/fhir/clinical-exchange-profile.md`). It is not part of
HIS-0031 (the deferred external partner programme) and authorizes no
partner-facing scope — see Boundaries below.

## What is provided

| Component | Exact upstream | Pin location |
|---|---|---|
| HL7 FHIR Validator | `hapifhir/org.hl7.fhir.core` release `6.10.4`, asset `validator_cli.jar`, SHA-256 `1106b9d58f9e363e47bea7c4fc065841e5fc91fe9d062775c3bfdd212bd653cc` | `tools/fhir-validator/validator-pin.csv` |
| Java runtime | `eclipse-temurin:21.0.12_8-jre-jammy`, digest `sha256:61d6c7b34d36aee3f45d043101259f97f3c6d428dc2a6f75513789983c5e254f` | this document (below) |

The runtime is an unmodified upstream OS/runtime base image (no custom
repository build step required). The Jammy (Ubuntu 22.04)
base does not bundle `curl`; `tools/fhir-validator/fhir-validate.sh` installs
it via `apt-get` on first use inside the ephemeral container if missing —
this adds a few seconds per run and is expected, not a defect.

## Prerequisites

- SSH access to the deployment host (`ssh <deployment-host>`). Docker is
  already present there — no local/laptop Java, Docker, or other prerequisite
  is required. Run backend/runtime validation directly on the deployment host.
- `OAUTH_CLIENT_SECRET` for the `eip` client (`OAUTH_CLIENT_ID=eip`), read
  on the VPS from the OpenBao materialization
  `/run/srx-his/secrets/application.env` and passed only as an ephemeral
  `docker run -e` value — never written to a file. The tool authenticates the
  way an external machine client does: OAuth `client_credentials` through the
  SEKMET facade's service-account path, not a human login. Until HIS-0031
  issues a dedicated partner client, this audit identity is shared with the
  real EIP routes.

## Persistent space

This tool owns `/opt/srx-fhir-validator/` on the VPS completely — a sibling
directory to `/opt/srx-his` (source checkout) and `/opt/srx-his-state` (the
golden release state root). It is **not** `/opt/srx-his-state`, is **not**
managed by `tools/srx-gc.sh`, and is never adopted as a second application
stack — it runs no clinical service, just this diagnostic's own cache and run
history.

```
/opt/srx-fhir-validator/
  cache/    # persistent jar cache, re-verified by SHA-256 on every run
  runs/
    index.ndjson        # one line per run: timestamp, check type, verdict, issue counts
    <run-id>/            # full output for that run
      metadata.json      # (or resource.json for a bounded instance check)
      outcome.json        # the validator's OperationOutcome/Bundle
      validator-stdout.txt / validator-stderr.txt
```

Create it once before first use:
```bash
ssh <deployment-host>
sudo mkdir -p /opt/srx-fhir-validator/cache /opt/srx-fhir-validator/runs
sudo chown "$(id -u):$(id -g)" -R /opt/srx-fhir-validator
```

## Running it

From `/opt/srx-his` on the VPS, first export `OAUTH_CLIENT_SECRET` into the
SSH session's environment from the OpenBao materialization (never into a
file or shell history that is kept), then:

```bash
docker run --rm \
  -v /opt/srx-his/tools/fhir-validator:/diag:ro \
  -v /opt/srx-fhir-validator/cache:/cache \
  -v /opt/srx-fhir-validator/runs:/runs \
  -v /opt/srx-his/contracts/fhir-clinical-exchange-capability.json:/contract/fhir-clinical-exchange-capability.json:ro \
  -e OAUTH_CLIENT_SECRET \
  eclipse-temurin@sha256:61d6c7b34d36aee3f45d043101259f97f3c6d428dc2a6f75513789983c5e254f \
  sh /diag/fhir-validate.sh
```

Invoked via an explicit `sh`, not direct execution — this repo tracks shell
scripts without the executable bit (`core.fileMode=false`), so a bind-mounted
script is never executable inside the container either.

Every run checks the live `CapabilityStatement` and a sample of every supported
resource:

| Check | Fails the run when |
|---|---|
| Discovery | anonymous `/metadata` is not 200 (discovery is decided public through the facade whitelist) |
| Internal host | any `http://openmrs:8080` appears in the statement |
| Advertised definitions | any `operation.definition` canonical does not return 200 to an external caller — the validator loads packages only and never dereferences these |
| Published surface (`FHIR-P02`) | the live statement, normalized by `capability-surface.jq`, differs from `contracts/fhir-clinical-exchange-capability.json` in any resource, interaction, search parameter, include, reverse include or operation |
| Instance fetch | any supported resource cannot be read as a client reads it (`?_count=`, or `?patient=` for `Procedure`) |
| HL7 validation (`FHIR-P06`) | the validator reports any `error` or `fatal` on the statement or on any sampled resource |

The validator's `information` lines for unresolved `OperationDefinition`
canonicals are expected and do not fail the run; the "Advertised definitions"
check is the authoritative resolution test. `SRX_FHIR_VALIDATOR_SAMPLE`
(default 5) sets the per-resource sample size.

Sampled resource bodies can carry clinical content, so they are validated and
deleted inside the run; only the validator's `outcome.json`, the per-file
`errors-by-file.txt`, the fetch statuses and the surface diff are kept.

The script prints one evidence line,
`FHIR_VALIDATOR_RUNTIME=PASS|FAIL check=... issues=N errors=N discovery=... internal_refs=N unresolved_definitions=N surface=match|drift instance_fetch_failures=N run=<id>`,
and exits non-zero on any failing check or earlier failure (checksum
mismatch, unreachable endpoint, missing credential). Full detail for that run,
including the resolved-definition list, is under
`/opt/srx-fhir-validator/runs/<run-id>/`.

**Cache caveat when judging a result.** HAPI caches the statement; any
`Cache-Control: no-cache` request rebuilds it with that caller's host. A clean
result immediately after such a request proves nothing about startup
behaviour. Judge the internal-host fix on a run after an OpenMRS/EIP restart.

## Updating a pin

A version bump is a normal tracked HIS task. Review the new upstream
validator release or JRE image, update both `validator-pin.csv`'s
`release_tag`/`sha256` and this document's JRE digest together, re-run the
checksum-gate proof, and publish through the normal task/PR route. Never use
`latest` for either.

## Retention

Runs are kept for `SRX_FHIR_VALIDATOR_RETAIN_DAYS` (default 90) *and* at
least the most recent `SRX_FHIR_VALIDATOR_RETAIN_MIN_RUNS` (default 20),
whichever keeps more — never silently unbounded. The retained output never
includes sampled resource bodies; they are deleted within the run.

## Boundaries

This tool is a diagnostic aid, not an authority. It does not replace
`docs/architecture/fhir/clinical-exchange-profile.md`'s measured boundary,
HIS-0022's live acceptance evidence, or any existing FHIR/EIP test. A
validator failure is an input to investigation, not by itself a defect
record or a gate. It is **not part of HIS-0031** and does not authorize,
imply, or start any partner-facing scope; `PROD-C01` remains `UNSELECTED`.
It never runs in Docker Compose, the Maven reactor, `deploy/srx-compose.sh`,
or CI, is not bound in `testing/test-catalog.yaml`, and is not part of
`deploy/application-component-lock.json`.
