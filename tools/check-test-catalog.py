#!/usr/bin/env python3
"""Validate verification lanes and the SRX-owned static CI bindings."""

from __future__ import annotations

import json
import csv
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
CATALOG = ROOT / "testing/test-catalog.yaml"
MATRIX_DIR = Path("testing/ozone-e2e/matrices")
MATRIX_INDEX = MATRIX_DIR / "README.md"
MATRIX_ROW = re.compile(r"^\|\s*(?!ID\s*\|)([A-Z][A-Z0-9]*(?:-\d+)?)\s*\|")
MATRIX_INDEX_ROW = re.compile(
    r"\[[^\]]+\]\((?P<file>[a-z0-9][a-z0-9-]*\.md)\)\s*\|\s*`(?P<first>[^`]+)`\s*-\s*`(?P<last>[^`]+)`"
)
REQUIRED_FIELDS = {
    "id",
    "title",
    "level",
    "owner",
    "applicability",
    "authority",
    "kind",
    "mutation",
    "milestoneBlocking",
    "goldenBlocking",
    "commands",
    "paths",
    "evidence",
}
LEVELS = {"T0", "T1", "T2", "T3", "T4", "T5"}
APPLICABILITY = {"default", "diagnostic", "golden-only", "optional"}
AUTHORITIES = {"vps", "local-browser"}
KINDS = {"command", "procedure"}
WORKFLOWS = {"W1", "W2", "W3", "W4", "W5", "W6"}
GENERIC_OZONE_E2E_RUNNER = "tools/run-ozone-e2e.sh"
STATIC_FIELDS = {"id", "argv", "timeoutSeconds", "requiredTools", "expectedMarker", "paths"}
CANONICAL_CONTRACTS = {
    "contracts/arabic-localization-coverage.yaml",
    "contracts/deployment-secrets.yaml",
    "contracts/fhir-clinical-exchange-capability.json",
    "contracts/hospital-finance.yaml",
    "contracts/hospital-finance-inventory.json",
    "contracts/ozone-protected-boundaries.yaml",
    "contracts/sekmet-iam/manifest.json",
    "deploy/stack-contract.json",
    "deploy/application-component-lock.json",
    "deploy/application-network-policy.json",
    "deploy/d20-runtime-services.txt",
    "testing/test-catalog.yaml",
}


def matrix_files() -> set[str]:
    """Release matrices present on disk, by file name. README.md is the index."""
    directory = ROOT / MATRIX_DIR
    if not directory.is_dir():
        return set()
    return {path.name for path in directory.glob("*.md") if path.name != "README.md"}


def matrix_row_ids(name: str) -> list[str]:
    """Stable row identifiers declared by one matrix, in file order."""
    rows: list[str] = []
    for line in (ROOT / MATRIX_DIR / name).read_text(encoding="utf-8").splitlines():
        match = MATRIX_ROW.match(line)
        if match:
            rows.append(match.group(1))
    return rows


def matrix_index_failures(on_disk: set[str]) -> list[str]:
    """The index must name every matrix and state its true first and last row.

    The index is the declared scope of the golden-blocking browser lane, so a
    stale range silently narrows what a release run executes.
    """
    failures: list[str] = []
    index = ROOT / MATRIX_INDEX
    if not index.is_file():
        return [f"release matrix index is absent: {MATRIX_INDEX}"]
    declared = {
        match.group("file"): (match.group("first"), match.group("last"))
        for match in MATRIX_INDEX_ROW.finditer(index.read_text(encoding="utf-8"))
    }
    for name in sorted(on_disk - set(declared)):
        failures.append(f"release matrix is absent from {MATRIX_INDEX}: {name}")
    for name in sorted(set(declared) - on_disk):
        failures.append(f"{MATRIX_INDEX} names an absent matrix: {name}")
    for name in sorted(on_disk & set(declared)):
        rows = matrix_row_ids(name)
        if not rows:
            failures.append(f"release matrix declares no rows: {MATRIX_DIR / name}")
            continue
        first, last = declared[name]
        if (rows[0], rows[-1]) != (first, last):
            failures.append(
                f"{MATRIX_INDEX} declares {name} as {first}-{last} "
                f"but the matrix holds {rows[0]}-{rows[-1]} ({len(rows)} rows)"
            )
    return failures


def supported_owners() -> set[str]:
    patterns = (
        "tools/test-*",
        "tools/verify-*",
        "tools/verify_*",
        "tools/run-frontend-*",
        "tools/run-ozone-e2e.sh",
        "testing/ozone-e2e/e2e/tests/*.spec.ts",
    )
    result: set[str] = set()
    for pattern in patterns:
        for path in ROOT.glob(pattern):
            if path.is_file():
                result.add(path.relative_to(ROOT).as_posix())
    return result


def srx_test_owners() -> set[str]:
    patterns = (
        "tools/check-*",
        "tools/test-*",
        "tools/verify-*",
        "tools/verify_*",
        "tools/application-component-graph.py",
        "tools/audit-application-downloads.py",
        "erp/srx-addons/*/tests/test_*.py",
        "testing/ozone-e2e/e2e/tests/sekmet-branded-milestone.spec.ts",
    )
    result: set[str] = set()
    for pattern in patterns:
        for path in ROOT.glob(pattern):
            if path.is_file():
                result.add(path.relative_to(ROOT).as_posix())
    return result


def imported_roots() -> set[str]:
    result: set[str] = set()
    with (ROOT / "import-manifest.csv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            target = row.get("target_path", "").strip().rstrip("/")
            if target:
                result.add(target)
    return result


def validate_static_ci(catalog: dict[str, object], failures: list[str]) -> tuple[int, int]:
    static = catalog.get("staticCi")
    if not isinstance(static, dict):
        failures.append("staticCi must be an object")
        return 0, 0
    if static.get("schemaVersion") != 1:
        failures.append("staticCi.schemaVersion must be 1")
    if static.get("owner") != "srx" or static.get("authority") != "local-developer":
        failures.append("staticCi must be SRX-owned and local-developer-authoritative")
    if static.get("execution") != "sequential-continue-on-failure":
        failures.append("staticCi execution must be sequential-continue-on-failure")
    # Open-source static CI uses standard GitHub Actions PR checks.

    tests = static.get("tests")
    if not isinstance(tests, list) or not tests:
        failures.append("staticCi.tests must be a non-empty list")
        tests = []
    ids: set[str] = set()
    commands: set[tuple[str, ...]] = set()
    classified_paths: set[str] = set()
    imported = imported_roots()
    for position, test in enumerate(tests, 1):
        if not isinstance(test, dict):
            failures.append(f"static test {position} is not an object")
            continue
        missing = STATIC_FIELDS - set(test)
        if missing:
            failures.append(f"static test {position} missing fields: {', '.join(sorted(missing))}")
        test_id = test.get("id")
        if not isinstance(test_id, str) or not test_id:
            failures.append(f"static test {position} has invalid id")
            test_id = f"#{position}"
        elif test_id in ids:
            failures.append(f"duplicate static test id: {test_id}")
        ids.add(test_id)
        argv = test.get("argv")
        if not isinstance(argv, list) or not argv or not all(isinstance(value, str) and value for value in argv):
            failures.append(f"{test_id}: argv must be a non-empty string array")
        else:
            command = tuple(argv)
            if command in commands:
                failures.append(f"{test_id}: duplicate static command: {' '.join(command)}")
            commands.add(command)
        timeout = test.get("timeoutSeconds")
        if not isinstance(timeout, int) or timeout < 1 or timeout > 600:
            failures.append(f"{test_id}: timeoutSeconds must be 1..600")
        tools = test.get("requiredTools")
        if not isinstance(tools, list) or not tools or not all(isinstance(value, str) and value for value in tools):
            failures.append(f"{test_id}: requiredTools must be non-empty strings")
        if not isinstance(test.get("expectedMarker"), str) or not test.get("expectedMarker"):
            failures.append(f"{test_id}: expectedMarker must be non-empty")
        paths = test.get("paths")
        if not isinstance(paths, list) or not paths:
            failures.append(f"{test_id}: paths must be non-empty")
            paths = []
        for value in paths:
            if not isinstance(value, str):
                failures.append(f"{test_id}: path must be a string")
                continue
            classified_paths.add(value)
            if not (ROOT / value).is_file():
                failures.append(f"{test_id}: static path is absent or not a file: {value}")
            if any(value == prefix or value.startswith(prefix + "/") for prefix in imported):
                failures.append(f"{test_id}: imported/forked path cannot be SRX static owner: {value}")

    excluded = static.get("excluded")
    if not isinstance(excluded, list):
        failures.append("staticCi.excluded must be a list")
        excluded = []
    for position, exclusion in enumerate(excluded, 1):
        if not isinstance(exclusion, dict):
            failures.append(f"static exclusion {position} is not an object")
            continue
        paths = exclusion.get("paths")
        reason = exclusion.get("reason")
        if not isinstance(paths, list) or not paths or not all(isinstance(value, str) for value in paths):
            failures.append(f"static exclusion {position} has invalid paths")
            continue
        if not isinstance(reason, str) or not reason:
            failures.append(f"static exclusion {position} requires a reason")
        for value in paths:
            classified_paths.add(value)
            if not (ROOT / value).is_file():
                failures.append(f"static exclusion path is absent or not a file: {value}")

    contracts = static.get("contracts")
    if not isinstance(contracts, list) or not contracts:
        failures.append("staticCi.contracts must be a non-empty list")
        contracts = []
    contract_paths: set[str] = set()
    for binding in contracts:
        if not isinstance(binding, dict):
            failures.append("static contract binding is not an object")
            continue
        path = binding.get("path")
        bound_tests = binding.get("tests")
        if not isinstance(path, str) or not path:
            failures.append("static contract binding has invalid path")
            continue
        if path in contract_paths:
            failures.append(f"duplicate static contract binding: {path}")
        contract_paths.add(path)
        if not (ROOT / path).is_file():
            failures.append(f"bound contract is absent: {path}")
        if not isinstance(bound_tests, list) or not bound_tests:
            failures.append(f"bound contract has no guardrail: {path}")
        else:
            for test_id in bound_tests:
                if test_id not in ids:
                    failures.append(f"{path}: unknown bound test id {test_id!r}")
    if contract_paths != CANONICAL_CONTRACTS:
        for path in sorted(CANONICAL_CONTRACTS - contract_paths):
            failures.append(f"canonical contract is unbound: {path}")
        for path in sorted(contract_paths - CANONICAL_CONTRACTS):
            failures.append(f"unknown canonical contract binding: {path}")

    for path in sorted(srx_test_owners() - classified_paths):
        failures.append(f"SRX-owned test is neither registered nor explicitly excluded: {path}")
    return len(tests), len(contracts)


def main() -> int:
    try:
        catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        print(f"TEST_CATALOG=FAIL unable to read JSON-compatible YAML: {error}", file=sys.stderr)
        return 1

    failures: list[str] = []
    if catalog.get("schemaVersion") != 2:
        failures.append("schemaVersion must be 2")
    static_tests, static_contracts = validate_static_ci(catalog, failures)
    lanes = catalog.get("lanes")
    if not isinstance(lanes, list) or not lanes:
        failures.append("lanes must be a non-empty list")
        lanes = []


    ids: set[str] = set()
    referenced: set[str] = set()
    workflow_coverage: set[str] = set()
    matrix_coverage: set[str] = set()
    on_disk = matrix_files()
    for position, lane in enumerate(lanes, 1):
        if not isinstance(lane, dict):
            failures.append(f"lane {position} is not an object")
            continue
        missing = REQUIRED_FIELDS - set(lane)
        if missing:
            failures.append(f"lane {position} missing fields: {', '.join(sorted(missing))}")
        lane_id = lane.get("id")
        if not isinstance(lane_id, str) or not lane_id:
            failures.append(f"lane {position} has invalid id")
            lane_id = f"#{position}"
        elif lane_id in ids:
            failures.append(f"duplicate lane id: {lane_id}")
        ids.add(lane_id)

        if lane.get("level") not in LEVELS:
            failures.append(f"{lane_id}: invalid level {lane.get('level')!r}")
        if lane.get("applicability") not in APPLICABILITY:
            failures.append(f"{lane_id}: invalid applicability {lane.get('applicability')!r}")
        if lane.get("authority") not in AUTHORITIES:
            failures.append(f"{lane_id}: invalid authority {lane.get('authority')!r}")
        if lane.get("kind") not in KINDS:
            failures.append(f"{lane_id}: invalid kind {lane.get('kind')!r}")
        for boolean in ("milestoneBlocking", "goldenBlocking"):
            if not isinstance(lane.get(boolean), bool):
                failures.append(f"{lane_id}: {boolean} must be boolean")

        commands = lane.get("commands")
        if not isinstance(commands, list) or not commands or not all(isinstance(value, str) and value for value in commands):
            failures.append(f"{lane_id}: commands must be non-empty strings")
        else:
            for command in commands:
                if GENERIC_OZONE_E2E_RUNNER in command:
                    failures.append(
                        f"{lane_id}: catalogue command bypasses an environment-aware "
                        f"Ozone E2E wrapper: {GENERIC_OZONE_E2E_RUNNER}"
                    )
        paths = lane.get("paths")
        if not isinstance(paths, list) or not paths:
            failures.append(f"{lane_id}: paths must be non-empty")
            paths = []
        for value in paths:
            if not isinstance(value, str):
                failures.append(f"{lane_id}: non-string path")
                continue
            referenced.add(value)
            path = (ROOT / value).resolve()
            try:
                path.relative_to(ROOT)
            except ValueError:
                failures.append(f"{lane_id}: path escapes repository: {value}")
                continue
            if not path.exists():
                failures.append(f"{lane_id}: path is absent: {value}")

        workflows = lane.get("workflows", [])
        if not isinstance(workflows, list) or any(value not in WORKFLOWS for value in workflows):
            failures.append(f"{lane_id}: workflows must contain only W1-W6")
        else:
            workflow_coverage.update(workflows)

        matrices = lane.get("matrices", [])
        if not isinstance(matrices, list) or any(not isinstance(value, str) or not value for value in matrices):
            failures.append(f"{lane_id}: matrices must be a list of matrix file names")
        else:
            for name in matrices:
                if name not in on_disk:
                    failures.append(f"{lane_id}: matrices names an absent matrix: {name}")
                else:
                    matrix_coverage.add(name)

    missing_owners = supported_owners() - referenced
    for path in sorted(missing_owners):
        failures.append(f"supported executable owner is uncatalogued: {path}")
    missing_workflows = WORKFLOWS - workflow_coverage
    if missing_workflows:
        failures.append(f"milestone workflows are uncatalogued: {', '.join(sorted(missing_workflows))}")
    for name in sorted(on_disk - matrix_coverage):
        failures.append(f"release matrix is claimed by no lane: {MATRIX_DIR / name}")
    failures.extend(matrix_index_failures(on_disk))

    if failures:
        for failure in failures:
            print(f"TEST_CATALOG=FAIL {failure}", file=sys.stderr)
        return 1
    print(
        f"TEST_CATALOG=PASS lanes={len(lanes)} owners={len(supported_owners())} "
        f"workflows={','.join(sorted(workflow_coverage))} matrices={len(matrix_coverage)} "
        f"matrix_rows={sum(len(matrix_row_ids(name)) for name in sorted(on_disk))} "
        f"static_tests={static_tests} contracts={static_contracts}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
