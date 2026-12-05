# SRX HIS testing

The [project-wide testing strategy](../docs/operations/testing-strategy.md)
defines evidence levels, execution authority and acceptance. The
JSON-compatible YAML [test catalogue](test-catalog.yaml) records supported
lanes and is also the single manifest for SRX-owned static guardrails and their
contract bindings. Imported/forked tests are outside that static inventory.

Run the static verification aggregate locally from any repository checkout (no Docker required):

```bash
python3 tools/run-static-ci.py
```

The runner executes all **51** registered checks sequentially (`continue-on-failure`), validating process exit code, timeout, required tools, and each check's declared evidence marker. Pass `--only <check-id ...>` to run a focused subset.

Every SEKMET-owned static test is either registered under `staticCi.tests` or explicitly classified under `staticCi.excluded`. Every machine-readable contract is bound to at least one registered guardrail; additions, removals, or renames must update `testing/test-catalog.yaml` in the same commit (`tools/check-test-catalog.py` enforces those bindings).

GitHub Actions CI (`.github/workflows/static-ci.yml`) runs `python3 tools/run-static-ci.py` on every push and pull request targeting `main`.

Application, Docker, Maven, frontend, and backend runtime verification runs on a deployment host. Direct browser verification against a live deployment is the primary authority for public SEKMET URLs. The [Ozone E2E root](ozone-e2e/README.md) is the canonical maintained home for deployed-frontend release acceptance: human-visible matrices live under [`testing/ozone-e2e/matrices/`](ozone-e2e/matrices/) and complementary Playwright specifications live under [`testing/ozone-e2e/e2e/tests/`](ozone-e2e/e2e/tests/).

Every new or changed release-level frontend matrix goes there, including a
matrix first discovered or written during implementation. It must be durably
named, linked to the closest executable owner and catalogued here before the
affected release can be accepted. Do not leave the current test definition
only in a plan, checkpoint, session transcript or temporary browser script.
Imported component tests remain beside their owning `frontend-o3/**` source,
and non-browser system verifiers remain under `tools/`.

Every deployed-SEKMET browser test first completes the testing strategy's
[canonical browser entry point](../docs/operations/testing-strategy.md#canonical-browser-entry-point)
before branching into its test-specific journey.
