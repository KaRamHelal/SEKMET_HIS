#!/usr/bin/env python3
"""Fail on tracked deployment secret literals or duplicate generators."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys


ROOT = Path(__file__).resolve().parent.parent
SPEC = json.loads((ROOT / "contracts/deployment-secrets.yaml").read_text(encoding="utf-8"))
KEYS = set(SPEC["generated"]) | set(SPEC["external"])
KEY_PATTERN = re.compile(r"\b(" + "|".join(re.escape(key) for key in sorted(KEYS, key=len, reverse=True)) + r")\b")
PUBLIC_FIXTURE_PARTS = ("/test/", "/tests/", "/testdata/", "/fixtures/", "/examples/")
EXECUTABLE_SUFFIXES = {".py", ".sh", ".js", ".mjs", ".ts"}
EXPECTED_DEVELOPMENT_PROFILE_KEYS = {
    "golden-test": "SEKMET_TEST_PASSWORD",
    "hospital-admin": "SEKMET_HOSPITAL_ADMIN_PASSWORD",
}


def tracked_files(scan_paths: list[str], exclusions: list[str]) -> list[str]:
    environment = dict(os.environ)
    environment["GIT_OPTIONAL_LOCKS"] = "0"
    output = subprocess.check_output(
        [
            "git",
            "ls-files",
            "-z",
            "--",
            *scan_paths,
            *(f":(exclude){path}/**" for path in exclusions),
        ],
        cwd=ROOT,
        env=environment,
    )
    return [item.decode("utf-8") for item in output.split(b"\0") if item]


def literal_for_key(line: str, key: str) -> str | None:
    patterns = (
        rf"^\s*{re.escape(key)}\s*=\s*([^#\s].*)$",
        rf'^\s*["\']{re.escape(key)}["\']\s*:\s*["\']([^"\']+)["\']',
        rf"^\s*{re.escape(key)}\s*:\s*([^#\s].*)$",
    )
    for pattern in patterns:
        match = re.search(pattern, line)
        if match:
            value = match.group(1).strip().rstrip(",").strip('"\'')
            if value and not any(marker in value for marker in ("${", "process.env", "os.getenv", "get_env")):
                return value
    return None


def development_profile_failures(spec: dict) -> list[str]:
    failures: list[str] = []
    lifecycle = spec.get("valueLifecycle", {})
    required_profiles = lifecycle.get("requiredDevelopmentProfiles")
    if required_profiles != list(EXPECTED_DEVELOPMENT_PROFILE_KEYS):
        failures.append(
            "required development profiles must be the ordered inseparable set "
            "golden-test,hospital-admin"
        )
    actual_profile_keys: dict[str, str] = {}
    for key, metadata in spec.get("generated", {}).items():
        if not isinstance(metadata, dict):
            failures.append(f"generated secret metadata must be an object: {key}")
            continue
        profile = metadata.get("developmentProfile")
        if not profile:
            continue
        if profile in actual_profile_keys:
            failures.append(f"development profile has multiple secret owners: {profile}")
            continue
        actual_profile_keys[profile] = key
    if actual_profile_keys != EXPECTED_DEVELOPMENT_PROFILE_KEYS:
        failures.append(
            "development profile secret mapping drift: "
            f"expected={EXPECTED_DEVELOPMENT_PROFILE_KEYS!r} actual={actual_profile_keys!r}"
        )
    return failures


SETUP_STATE_FILES = (
    "openbao-data.tar.gz",
    "openbao-audit.tar.gz",
    "openbao-static-seal.key",
    "openbao-role-id",
    "openbao-approle-secret-id",
)


def setup_state_failures(spec: dict) -> list[str]:
    """Open-source secret guard: never commit OpenBao seal keys, AppRole secrets, or vault archives."""
    failures: list[str] = []
    setup = spec.get("setupState")
    if not isinstance(setup, dict):
        return ["setupState is absent from the deployment secret contract"]
    if setup.get("canonicalEnsureCommand") != "bash deploy/srx-compose.sh secrets ensure":
        failures.append("setupState ensure command must route through srx-compose.sh")
    if setup.get("canonicalCaptureCommand") != "bash deploy/srx-compose.sh secrets capture-setup-state":
        failures.append("setupState capture command must route through srx-compose.sh")
    directory = Path(setup.get("path", ""))
    if not directory.is_absolute():
        directory = ROOT / directory
    for name in SETUP_STATE_FILES:
        if (directory / name).exists():
            failures.append(f"OpenBao private custody/archive file must not be tracked in repository: {name}")
    return failures


def main() -> int:
    failures = development_profile_failures(SPEC) + setup_state_failures(SPEC)
    lifecycle = SPEC.get("valueLifecycle", {})
    assignment_owner = lifecycle.get("assignmentOwner")
    authority_checker = lifecycle.get("authorityChecker")
    command_gateway = lifecycle.get("commandGateway")
    application_gateway = lifecycle.get("applicationGateway")
    readers = set(lifecycle.get("allowedMaterializationReaders", []))
    scan_paths = lifecycle.get("staticScanPaths", [])
    scan_exclusions = lifecycle.get("staticScanExclusions", [])
    expected_lifecycle_paths = {
        assignment_owner,
        authority_checker,
        command_gateway,
        application_gateway,
    } | readers
    if SPEC.get("schemaVersion") != 2:
        failures.append("contract schemaVersion must be 2")
    if not all(isinstance(value, str) and value for value in expected_lifecycle_paths):
        failures.append("valueLifecycle paths must be non-empty strings")
        expected_lifecycle_paths = set()
    for relative in sorted(expected_lifecycle_paths):
        if not (ROOT / relative).is_file():
            failures.append(f"declared secret lifecycle path is absent: {relative}")
    if not isinstance(scan_paths, list) or not scan_paths or not all(
        isinstance(value, str) and value for value in scan_paths
    ):
        failures.append("valueLifecycle.staticScanPaths must be non-empty strings")
        scan_paths = []
    for relative in scan_paths:
        if not (ROOT / relative).exists():
            failures.append(f"declared secret static scan path is absent: {relative}")
    if not isinstance(scan_exclusions, list) or not all(
        isinstance(value, str) and value for value in scan_exclusions
    ):
        failures.append("valueLifecycle.staticScanExclusions must be strings")
        scan_exclusions = []
    for relative in scan_exclusions:
        if not (ROOT / relative).is_dir():
            failures.append(f"declared secret static scan exclusion is absent: {relative}")
    if lifecycle.get("canonicalSeedCommand") != "bash deploy/srx-compose.sh secrets ensure":
        failures.append("canonical secret seed command must route through srx-compose.sh")
    if lifecycle.get("canonicalMaterializeCommand") != "bash deploy/srx-compose.sh secrets materialize":
        failures.append("canonical materialization command must route through srx-compose.sh")
    if lifecycle.get("canonicalBootCommand") != "bash deploy/srx-compose.sh secrets boot":
        failures.append("canonical boot command must route through srx-compose.sh")
    public_fixtures = 0
    scanned_files = 0
    for relative in tracked_files(scan_paths, scan_exclusions):
        scanned_files += 1
        path = ROOT / relative
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        is_fixture = any(part in f"/{relative}" for part in PUBLIC_FIXTURE_PARTS)
        is_srx_fixture = any(part in f"/{relative}" for part in PUBLIC_FIXTURE_PARTS) or path.name.startswith("test-")
        for number, line in enumerate(text.splitlines(), 1):
            for key in set(KEY_PATTERN.findall(line)):
                value = literal_for_key(line, key)
                if value is None:
                    continue
                if is_fixture:
                    public_fixtures += 1
                    continue
                failures.append(f"{relative}:{number}: tracked literal for {key}")
        names_a_secret = KEY_PATTERN.search(text) is not None
        if names_a_secret and relative not in {assignment_owner, authority_checker} and not is_srx_fixture:
            if re.search(r"\b(randomUUID|token_urlsafe|secrets\.choice|/dev/urandom)\b", text):
                failures.append(f"{relative}: duplicate deployment secret generator")
        if (
            path.suffix in EXECUTABLE_SUFFIXES
            and "tools/openbao-secrets.py" in text
            and relative not in {authority_checker, command_gateway, application_gateway}
            and not is_srx_fixture
        ):
            failures.append(f"{relative}: bypasses canonical OpenBao command gateway")
        if SPEC["materialization"] in text and relative not in readers | {assignment_owner, application_gateway}:
            if path.suffix in EXECUTABLE_SUFFIXES and not is_srx_fixture:
                failures.append(f"{relative}: undeclared OpenBao materialization reader")
    for failure in failures:
        print(f"SECRET_AUTHORITY=FAIL {failure}", file=sys.stderr)
    if failures:
        return 1
    print(
        f"SECRET_AUTHORITY=PASS keys={len(KEYS)} "
        f"scanned_srx_files={scanned_files} "
        f"classified_public_fixtures={public_fixtures} authority=openbao"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
