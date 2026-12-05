#!/usr/bin/env python3
"""Own the static and observed network boundary of every application build."""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parent.parent
POLICY_PATH = ROOT / "deploy/application-network-policy.json"
URL = re.compile(r"https?://[^\s'\"<>|]+", re.I)
REMOTE_CLONE = re.compile(r"\b(?:git|hg)\s+clone\s+(?:--[^\s]+\s+)*https?://", re.I)
REMOTE_SVN = re.compile(r"\bsvn\s+(?:checkout|co)\s+https?://", re.I)
REMOTE_ADD = re.compile(r"^\s*ADD\s+https?://", re.I)
NETWORK_EVENT = re.compile(
    r"\b(?:curl|wget|download(?:ing|ed)?(?:\s+from|:|\s+https?://)|"
    r"could not transfer|failed to transfer|validate integrity of download|"
    r"git\s+clone|hg\s+clone|svn\s+(?:checkout|co)|ADD\s+https?://)",
    re.I,
)
MAVEN_DEPENDENCY_EVENT = re.compile(
    r"\b(?:Downloading from|Downloaded from|Could not transfer|failed to transfer|"
    r"validate integrity of download)\b",
    re.I,
)
NPX_EXECUTION = re.compile(r"(?:\]\s+RUN\b.*|^\s*\+\s*)\bnpx\b", re.I)
MANAGER_PATTERNS = {
    "apk": re.compile(r"\bapk\s+(?:add|update|upgrade)\b"),
    "apt": re.compile(r"\b(?:apt-get|apt)\s+(?:install|update|upgrade)\b"),
    "buildout": re.compile(r"(?:^|[;&|\s])buildout(?:\s|$)"),
    "cmake": re.compile(r"(?:^|[;&|\s])cmake(?:\s|$)"),
    "dnf": re.compile(r"\bdnf\s+(?:install|update)\b"),
    "maven": re.compile(r"(?:^|[;&|\s])mvn(?:\s|$)"),
    "npm": re.compile(r"(?:^|[;&|\s])npm\s+(?:ci|install|add)\b"),
    "pip": re.compile(r"(?:^|[;&|\s])pip(?:3)?\s+install\b"),
    "pnpm": re.compile(r"(?:^|[;&|\s])pnpm\s+(?:install|add)\b"),
    "yarn": re.compile(r"(?:^|[;&|\s])yarn\s+(?:install|add)\b"),
    "yum": re.compile(r"\byum\s+(?:install|update)\b"),
}


@dataclass(frozen=True)
class Finding:
    owner: str
    location: str
    reason: str
    evidence: str


def load_json(path: Path) -> dict[str, object]:
    return json.loads(path.read_text(encoding="utf-8"))


def compile_patterns(values: list[str], label: str) -> list[re.Pattern[str]]:
    compiled = []
    for value in values:
        try:
            compiled.append(re.compile(value, re.I))
        except re.error as error:
            raise SystemExit(f"invalid {label} pattern {value!r}: {error}") from error
    return compiled


def tracked(path: str) -> bool:
    completed = subprocess.run(
        ["git", "ls-files", "--error-unmatch", "--", path],
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env={**dict(os.environ), "GIT_OPTIONAL_LOCKS": "0"},
    )
    return completed.returncode == 0


def source_before_later_stage(text: str, target_stage: str | None) -> str:
    if not target_stage:
        return text
    kept: list[str] = []
    target_seen = False
    from_stage = re.compile(r"^\s*FROM\b.*?\s+AS\s+([A-Za-z0-9_.-]+)\s*$", re.I)
    for line in text.splitlines():
        match = from_stage.match(line)
        if match and target_seen:
            break
        kept.append(line)
        if match and match.group(1).lower() == target_stage.lower():
            target_seen = True
    if not target_seen:
        raise SystemExit(f"target stage {target_stage!r} is absent from declared entrypoint")
    return "\n".join(kept)


def active_source_lines(text: str) -> list[tuple[int, str]]:
    result = []
    for number, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        result.append((number, line))
    return result


def import_repo_markers(manifest: Path) -> list[tuple[str, str]]:
    markers: set[tuple[str, str]] = set()
    with manifest.open(newline="", encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            parsed = urlparse(row["clone_url"])
            path = parsed.path.removesuffix(".git").strip("/").lower()
            if parsed.hostname and path:
                markers.add((parsed.hostname.lower(), path))
    return sorted(markers)


def imported_application_url(url: str, markers: list[tuple[str, str]]) -> bool:
    parsed = urlparse(url.rstrip(".,);]"))
    host = (parsed.hostname or "").lower()
    path = parsed.path.strip("/").lower()
    if host == "raw.githubusercontent.com":
        host = "github.com"
    for marker_host, marker_path in markers:
        if host == marker_host and (path == marker_path or path.startswith(marker_path + "/")):
            return True
    return False


def direct_artifact_match(url: str, units: dict[str, object]) -> bool:
    host = (urlparse(url).hostname or "").lower()
    for unit in units.values():
        for artifact in unit.get("directArtifacts", []):
            if re.search(artifact["urlPattern"], url, re.I):
                return True
            if ("$" in url or "{" in url) and host and host in artifact["urlPattern"].replace("\\.", "."):
                return True
    return False


def local_maven_coordinates() -> list[str]:
    completed = subprocess.run(
        ["git", "ls-files", "-z", "--", "pom.xml", "**/pom.xml"],
        cwd=ROOT,
        check=True,
        stdout=subprocess.PIPE,
        env={**dict(os.environ), "GIT_OPTIONAL_LOCKS": "0"},
    )
    markers: set[str] = set()
    for raw_path in completed.stdout.split(b"\0"):
        if not raw_path:
            continue
        try:
            root = ET.parse(ROOT / os.fsdecode(raw_path)).getroot()
        except ET.ParseError:
            continue
        children = {child.tag.rsplit("}", 1)[-1]: (child.text or "").strip() for child in root}
        group = children.get("groupId", "")
        artifact = children.get("artifactId", "")
        if not group:
            parent = next((child for child in root if child.tag.rsplit("}", 1)[-1] == "parent"), None)
            if parent is not None:
                group = next(
                    ((child.text or "").strip() for child in parent if child.tag.rsplit("}", 1)[-1] == "groupId"),
                    "",
                )
        if group and artifact and "$" not in group + artifact:
            markers.add(f"/{group.replace('.', '/')}/{artifact}/")
    return sorted(markers)


def local_maven_url(url: str, markers: list[str]) -> bool:
    path = unquote(urlparse(url.rstrip(".,);]}")).path)
    return any(marker in path for marker in markers)


def classify_url(
    url: str,
    *,
    markers: list[tuple[str, str]],
    units: dict[str, object],
    ignored: list[re.Pattern[str]],
    ordinary: list[re.Pattern[str]],
    forbidden: list[re.Pattern[str]],
    maven_coordinates: list[str] | None = None,
    ordinary_dependency_event: bool = False,
) -> str | None:
    clean = url.rstrip(".,);]}")
    if any(pattern.search(clean) for pattern in ignored):
        return None
    if imported_application_url(clean, markers):
        return "imported application repository fetched outside its pinned in-tree owner"
    if maven_coordinates and local_maven_url(clean, maven_coordinates):
        return "locally owned Maven application artifact fetched from a repository"
    if any(pattern.search(clean) for pattern in forbidden):
        return "known application artifact fetched outside its pinned in-tree owner"
    if direct_artifact_match(clean, units):
        return None
    if ordinary_dependency_event:
        return None
    if any(pattern.search(clean) for pattern in ordinary):
        return None
    return "unknown network artifact is not classified by the build policy"


def inventory() -> list[Finding]:
    policy = load_json(POLICY_PATH)
    contract = load_json(ROOT / policy["stackContract"])
    units = policy["buildUnits"]
    markers = import_repo_markers(ROOT / policy["importManifest"])
    ignored = compile_patterns(policy["ignoredUrlPatterns"], "ignored URL")
    ordinary = compile_patterns(policy["ordinaryDependencyUrlPatterns"], "ordinary dependency")
    forbidden = compile_patterns(policy["forbiddenApplicationUrlPatterns"], "forbidden application")
    contract_owners = set(contract["buildUnits"])
    policy_owners = set(units)
    findings: list[Finding] = []
    for owner in sorted(contract_owners - policy_owners):
        findings.append(Finding(owner, str(POLICY_PATH.relative_to(ROOT)), "build unit has no network policy owner", owner))
    for owner in sorted(policy_owners - contract_owners):
        findings.append(Finding(owner, str(POLICY_PATH.relative_to(ROOT)), "network policy owner is not a build unit", owner))

    manifest = ROOT / policy["importManifest"]
    if not manifest.is_file() or not tracked(str(manifest.relative_to(ROOT))):
        findings.append(Finding("global", str(manifest.relative_to(ROOT)), "import manifest is absent or untracked", ""))

    for owner, unit in sorted(units.items()):
        declared = set(unit["dependencyManagers"])
        unknown = declared - set(MANAGER_PATTERNS)
        for manager in sorted(unknown):
            findings.append(Finding(owner, str(POLICY_PATH.relative_to(ROOT)), "unknown dependency-manager class", manager))
        source_parts: list[str] = []
        for entrypoint in unit["entrypoints"]:
            path = ROOT / entrypoint
            if not path.is_file() or not tracked(entrypoint):
                findings.append(Finding(owner, entrypoint, "entrypoint is absent or untracked", ""))
                continue
            source = source_before_later_stage(path.read_text(encoding="utf-8"), unit.get("targetStage"))
            source_parts.append(source)
            for number, line in active_source_lines(source):
                if REMOTE_CLONE.search(line) or REMOTE_SVN.search(line):
                    findings.append(Finding(owner, f"{entrypoint}:{number}", "remote source checkout in build entrypoint", line.strip()))
                if NPX_EXECUTION.search(line) and "--no-install" not in line:
                    findings.append(Finding(owner, f"{entrypoint}:{number}", "npx may install an unowned package", line.strip()))
                if (NETWORK_EVENT.search(line) or REMOTE_ADD.search(line)) and URL.search(line):
                    for url in URL.findall(line):
                        if "$" in url or "{" in url:
                            if any(pattern.search(url) for pattern in ignored):
                                continue
                            host = (urlparse(url).hostname or "").lower()
                            owned_host = any(host and host in artifact["urlPattern"].replace("\\.", ".") for artifact in unit["directArtifacts"])
                            if not owned_host and not any(pattern.search(url) for pattern in ordinary):
                                findings.append(Finding(owner, f"{entrypoint}:{number}", "interpolated network artifact has no direct-artifact owner", line.strip()))
                        else:
                            reason = classify_url(
                                url,
                                markers=markers,
                                units={owner: unit},
                                ignored=ignored,
                                ordinary=ordinary,
                                forbidden=forbidden,
                            )
                            if reason:
                                findings.append(Finding(owner, f"{entrypoint}:{number}", reason, line.strip()))
        combined = "\n".join(source_parts)
        observed = {name for name, pattern in MANAGER_PATTERNS.items() if pattern.search(combined)}
        for manager in sorted(observed - declared):
            findings.append(Finding(owner, ",".join(unit["entrypoints"]), "observed dependency manager is undeclared", manager))
        for dependency_manifest in unit["dependencyManifests"]:
            path = ROOT / dependency_manifest
            if not path.is_file() or not tracked(dependency_manifest):
                findings.append(Finding(owner, dependency_manifest, "dependency manifest is absent or untracked", ""))
        for artifact in unit["directArtifacts"]:
            try:
                re.compile(artifact["urlPattern"])
                re.compile(artifact["verifierPattern"])
            except re.error as error:
                findings.append(Finding(owner, str(POLICY_PATH.relative_to(ROOT)), "invalid direct-artifact pattern", str(error)))
                continue
            if not any(re.search(artifact["verifierPattern"], source) for source in source_parts):
                findings.append(Finding(owner, ",".join(unit["entrypoints"]), "direct artifact has no in-entrypoint verifier", artifact["urlPattern"]))
    return findings


def audit_log(log: Path) -> list[Finding]:
    policy = load_json(POLICY_PATH)
    units = policy["buildUnits"]
    markers = import_repo_markers(ROOT / policy["importManifest"])
    ignored = compile_patterns(policy["ignoredUrlPatterns"], "ignored URL")
    ordinary = compile_patterns(policy["ordinaryDependencyUrlPatterns"], "ordinary dependency")
    forbidden = compile_patterns(policy["forbiddenApplicationUrlPatterns"], "forbidden application")
    maven_coordinates = local_maven_coordinates()
    findings: list[Finding] = []
    for number, raw_line in enumerate(log.read_text(errors="replace").splitlines(), 1):
        line = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", raw_line)
        if REMOTE_CLONE.search(line) or REMOTE_SVN.search(line):
            findings.append(Finding("observed", f"{log}:{number}", "remote source checkout", line.strip()))
            continue
        if NPX_EXECUTION.search(line) and "--no-install" not in line:
            findings.append(Finding("observed", f"{log}:{number}", "npx may install an unowned package", line.strip()))
            continue
        if not NETWORK_EVENT.search(line):
            continue
        for url in URL.findall(line):
            reason = classify_url(
                url,
                markers=markers,
                units=units,
                ignored=ignored,
                ordinary=ordinary,
                forbidden=forbidden,
                maven_coordinates=maven_coordinates,
                ordinary_dependency_event=bool(MAVEN_DEPENDENCY_EVENT.search(line)),
            )
            if reason:
                findings.append(Finding("observed", f"{log}:{number}", reason, line.strip()))
    return findings


def print_findings(findings: list[Finding]) -> None:
    for finding in findings:
        print(f"  {finding.location}: [{finding.owner}] {finding.reason}: {finding.evidence}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Inventory and audit application build network ownership"
    )
    parser.add_argument("mode", choices=("inventory", "discover", "confirm"))
    parser.add_argument("log", type=Path, nargs="?")
    args = parser.parse_args()

    if args.mode == "inventory":
        if args.log is not None:
            parser.error("inventory does not accept a build log")
        findings = inventory()
        if findings:
            print("Application build network inventory failed:")
            print_findings(findings)
            return 1
        policy = load_json(POLICY_PATH)
        print(f"application build network inventory: PASS ({len(policy['buildUnits'])} build units)")
        return 0
    if args.log is None or not args.log.is_file():
        parser.error(f"build log does not exist: {args.log}")
    findings = audit_log(args.log)
    if findings:
        print("Unclosed application downloads:")
        print_findings(findings)
        return 1 if args.mode == "confirm" else 0

    print(f"application download audit: PASS mode={args.mode} log={args.log}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
