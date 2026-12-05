#!/usr/bin/env python3
"""Discover and lock SEKMET assemblies and project their source architecture."""

from __future__ import annotations

import argparse
import ast
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parent.parent
LOCK = ROOT / "deploy/application-component-lock.json"
MANIFEST = ROOT / "import-manifest.csv"
SPA = ROOT / "platform/openmrs-distro-referenceapplication/frontend/spa-assemble-config.json"
DISTRO = ROOT / "platform/openmrs-distro-referenceapplication/distro/distro.properties"
REFERENCE_DISTRO_POM = ROOT / "platform/openmrs-distro-referenceapplication/distro/pom.xml"
OZONE_POM = ROOT / "ozone/ozone/distro/pom.xml"
RUNTIME = ROOT / "deploy/d20-runtime-services.txt"
STACK_CONTRACT = ROOT / "deploy/stack-contract.json"
NETWORK_POLICY = ROOT / "deploy/application-network-policy.json"
DOWNLOAD_AUDIT = ROOT / "tools/audit-application-downloads.py"
MAVEN_PARALLEL_POLICY = ROOT / "tools/check-maven-parallel-safety.py"
DONOR_ROOT = ROOT / "source-material/bahmni"
ERP_ROOT = ROOT / "erp"
ERP_ADDONS = ERP_ROOT / "addons"
ERP_README = ERP_ROOT / "README.md"
ERP_ADDONS_README = ERP_ADDONS / "README.md"
ODOO_BASE_SELECTION = ROOT / "deploy/golden.env"
ODOO_SSO_OVERLAY = ROOT / "ozone/ozone-docker-compose/docker-compose-odoo-sso.yml"
ODOO_CONFIG = ROOT / "ozone/ozone/distro/configs/odoo/config/odoo.conf"
ODOO_RECONCILER = ROOT / "deploy/srx-compose.sh"
ODOO_ENTRYPOINT = ROOT / "erp/odoo-docker/resources/entrypoint.sh"
ODOO_LINK_GENERATOR = ROOT / "tools/gen-odoo-addons.py"
ODOO_IMAGE = ROOT / "erp/odoo-docker/Dockerfile"
ODOO_IMAGE_CONTEXT = ROOT / "erp/.dockerignore"
ODOO_BUILD_COMPOSE = ROOT / "deploy/compose/docker-compose-build.yml"
ODOO_MANIFEST_SEMANTICS = ROOT / "erp/odoo-core/odoo/modules/module.py"
ODOO_CORE_ROOTS = (
    ROOT / "erp/odoo-core/odoo/addons",
    ROOT / "erp/odoo-core/addons",
)
ODOO_INITIALIZER_MANIFEST = ROOT / "erp/odoo-initializer/odoo_initializer/__manifest__.py"
ODOO_SSO_ROLES_MANIFEST = ROOT / "erp/odoo-sso-user-roles/__manifest__.py"
ODOO_VENDOR_ROOT = ROOT / "ozone/ozone/distro/binaries/odoo/addons"
ODOO_RUNTIME_ROOTS = (
    "/mnt/extra-addons",
    "/opt/srx-erp/addons",
    "/opt/odoo/addons",
)
ODOO_IMPLICIT_CORE_ROOT = "/opt/odoo/odoo/addons"


def validate_donor_boundary() -> None:
    if DONOR_ROOT.exists():
        required = (DONOR_ROOT / "README.md", DONOR_ROOT / "donor-import-manifest.csv")
        missing = [path.relative_to(ROOT).as_posix() for path in required if not path.is_file()]
        if missing:
            raise SystemExit("Bahmni donor boundary is incomplete: " + ", ".join(missing))

    with MANIFEST.open(newline="", encoding="utf-8") as stream:
        targets = [row["target_path"] for row in csv.DictReader(stream)]
    leaked = [
        target for target in targets
        if target == "bahmni"
        or target.startswith("bahmni/")
        or target == "source-material/bahmni"
        or target.startswith("source-material/bahmni/")
    ]
    if leaked:
        raise SystemExit(
            "reference-only Bahmni donor source entered the active import manifest: "
            + ", ".join(sorted(leaked))
        )

    forbidden_paths = (
        ROOT / "bahmni",
        ROOT / "config/standard-config",
        ROOT / "deploy/bahmni-scripts",
        ROOT / "ozone/ozone/distro/configs/bahmniemr",
        ROOT / "ozone/ozone/distro/data/mysql/eip-bahmni",
        ROOT / "ozone/ozone-docker-compose/docker-compose-bahmniemr.yml",
        ROOT / "ozone/ozone-docker-compose/docker-compose-bahmniemr-senaite.yml",
    )
    leaked_paths = [
        path.relative_to(ROOT).as_posix() for path in forbidden_paths if path.exists()
    ]
    if leaked_paths:
        raise SystemExit(
            "Bahmni donor source remains in an active application path: "
            + ", ".join(leaked_paths)
        )

    adopted = ROOT / "platform/openmrs-module-oauth2login/pom.xml"
    if not adopted.is_file():
        raise SystemExit("adopted OAuth2 Login owner is absent from platform")

    executable_owners = (
        ROOT / "pom.xml",
        ROOT / "tools/maven-input-paths.sh",
        ROOT / "ozone/ozone/distro/pom.xml",
        ROOT / "deploy/compose/docker-compose-files.txt",
    )
    donor_literal = "source-material/bahmni"
    consumers = []
    for path in executable_owners:
        active_lines = (
            line for line in path.read_text(encoding="utf-8").splitlines()
            if not line.lstrip().startswith(("#", "<!--"))
        )
        if any(donor_literal in line for line in active_lines):
            consumers.append(path.relative_to(ROOT).as_posix())
    if consumers:
        raise SystemExit(
            "active build owner consumes the reference-only Bahmni root: "
            + ", ".join(consumers)
        )


def read_normalized_bytes(path: Path) -> bytes:
    data = path.read_bytes()
    if b"\0" in data[:8000]:
        return data
    return data.replace(b"\r\n", b"\n")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    digest.update(read_normalized_bytes(path))
    return digest.hexdigest()


def display_path(path: Path) -> str:
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def source_class(target: str) -> str:
    if target.startswith("frontend-o3/"):
        return "o3-mfe"
    if target.startswith("lab/senaite") or target in ("lab/plone.initializer", "lab/ftw.oidcauth"):
        return "senaite-application"
    if target in ("imaging/orthanc-builder", "imaging/orthanc-wasm-builder", "imaging/emsdk"):
        return "orthanc-build-tool"
    if target in ("imaging/ohif-viewers", "imaging/volview", "imaging/online3dviewer", "imaging/threejs"):
        return "orthanc-viewer-source"
    if target.startswith("imaging/orthanc"):
        return "orthanc-application"
    if target.startswith("erp/"):
        return "odoo-application"
    if target.startswith("analytics/"):
        return "analytics-application"
    if target.startswith("integration/"):
        return "integration-application"
    if (ROOT / target / "pom.xml").is_file():
        return "maven-reactor"
    return "application-source"


def manifest_sources() -> list[dict[str, object]]:
    with MANIFEST.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    result = []
    for row in sorted(rows, key=lambda value: value["target_path"]):
        target = row["target_path"]
        result.append({
            "target": target,
            "repository": f'{row["org"]}/{row["repo"]}',
            "commit": row["pinned_commit_sha"],
            "ref": row["pinned_ref_label"],
            "version": row["declared_version"],
            "pinRule": row["pin_rule"],
            "license": row["license"],
            "class": source_class(target),
            "imported": (ROOT / target).is_dir(),
        })
    return result


def runtime_services() -> list[str]:
    return sorted(
        line.strip() for line in RUNTIME.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    )


def openmrs_modules() -> list[str]:
    modules = set()
    for line in DISTRO.read_text(encoding="utf-8").splitlines():
        if line.startswith("omod.") and ".groupId=" not in line and ".type=" not in line:
            modules.add(line.split("=", 1)[0][len("omod."):])
    root = ET.parse(OZONE_POM).getroot()
    # The imported Ozone distro POM deliberately has no Maven XML namespace,
    # while other POMs in this repository do. Match by local name so a valid
    # namespace choice cannot silently erase the entire dependency assembly.
    direct_dependencies = next(
        (child for child in root if child.tag.rsplit("}", 1)[-1] == "dependencies"),
        None,
    )
    for dependency in list(direct_dependencies) if direct_dependencies is not None else ():
        artifact = next(
            (
                (child.text or "").strip()
                for child in dependency
                if child.tag.rsplit("}", 1)[-1] == "artifactId"
            ),
            "",
        )
        if artifact.endswith("-omod"):
            modules.add(artifact[:-len("-omod")])
    return sorted(modules)


def xml_child_text(root: ET.Element, name: str) -> str:
    return next(
        (
            (child.text or "").strip()
            for child in root
            if child.tag.rsplit("}", 1)[-1] == name
        ),
        "",
    )


def pom_properties(root: ET.Element) -> dict[str, str]:
    properties = next(
        (child for child in root if child.tag.rsplit("}", 1)[-1] == "properties"),
        None,
    )
    return {
        child.tag.rsplit("}", 1)[-1]: (child.text or "").strip()
        for child in list(properties) if properties is not None
    }


def resolve_pom_value(value: str, properties: dict[str, str]) -> str:
    match = re.fullmatch(r"\$\{([^}]+)\}", value)
    return properties.get(match.group(1), "") if match else value


def openmrs_distro_versions() -> dict[str, str]:
    reference_root = ET.parse(REFERENCE_DISTRO_POM).getroot()
    reference_properties = pom_properties(reference_root)
    versions: dict[str, str] = {}
    for raw_line in DISTRO.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line.startswith("omod.") or ".groupId=" in line or ".type=" in line:
            continue
        key, raw_version = line.split("=", 1)
        module_id = key[len("omod."):]
        version = resolve_pom_value(raw_version.strip(), reference_properties)
        if not version:
            raise SystemExit(f"OpenMRS distro version is unresolved: {module_id}={raw_version}")
        versions[module_id] = version

    ozone_root = ET.parse(OZONE_POM).getroot()
    ozone_properties = pom_properties(ozone_root)
    dependencies = next(
        (child for child in ozone_root if child.tag.rsplit("}", 1)[-1] == "dependencies"),
        None,
    )
    for dependency in list(dependencies) if dependencies is not None else ():
        fields = {
            child.tag.rsplit("}", 1)[-1]: (child.text or "").strip()
            for child in dependency
        }
        artifact = resolve_pom_value(fields.get("artifactId", ""), ozone_properties)
        if not artifact.endswith("-omod"):
            continue
        module_id = artifact[:-len("-omod")]
        version = resolve_pom_value(fields.get("version", ""), ozone_properties)
        if not version:
            raise SystemExit(f"Ozone OpenMRS module version is unresolved: {module_id}")
        versions[module_id] = version
    return versions


POM_NS = {"m": "http://maven.apache.org/POM/4.0.0"}


def openmrs_external_resource_files(module_root: Path) -> list[Path]:
    """Files of POM-declared resource directories outside the module.

    They are packaged into the OMOD, so they are production inputs: the SEKMET
    Authority API bundles the distro roles.csv this way. The Maven cache
    lineage hashes the same directories.
    """
    files: list[Path] = []
    for pom in sorted(module_root.rglob("pom.xml")):
        if any(part in {"target", "node_modules", ".git"} for part in pom.relative_to(module_root).parts):
            continue
        root = ET.parse(pom).getroot()
        for resource in root.findall("m:build/m:resources/m:resource", POM_NS):
            declared = (resource.findtext("m:directory", default="", namespaces=POM_NS) or "").strip()
            declared = declared.replace("${project.basedir}", ".").replace("${basedir}", ".")
            if not declared:
                continue
            if "${" in declared:
                raise SystemExit(f"OpenMRS resource directory is unresolved: {pom.relative_to(ROOT)} {declared}")
            directory = Path(os.path.normpath(pom.parent / declared))
            if directory == module_root or module_root in directory.parents:
                continue
            if ROOT not in directory.parents:
                raise SystemExit(f"OpenMRS resource directory is outside the repository: {pom.relative_to(ROOT)}")
            includes = [
                (item.text or "").strip()
                for item in resource.findall("m:includes/m:include", POM_NS)
            ]
            for candidate in sorted(directory.rglob("*")):
                if not candidate.is_file():
                    continue
                relative = candidate.relative_to(directory).as_posix()
                if includes and not any(Path(relative).match(pattern) or relative == pattern for pattern in includes):
                    continue
                files.append(candidate)
    return files


def openmrs_runtime_digest(module_root: Path) -> str:
    runtime_files: list[Path] = []
    for path in module_root.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(module_root)
        parts = relative.parts
        if any(part in {"target", "node_modules", ".git"} for part in parts):
            continue
        production_source = any(
            parts[index:index + 2] == ("src", "main")
            for index in range(max(0, len(parts) - 1))
        )
        owa_runtime = (
            parts[:2] == ("owa", "app")
            or relative.as_posix() in {
                "owa/assembly.xml",
                "owa/package.json",
                "owa/yarn.lock",
                "owa/webpack.config.js",
            }
        )
        if path.name == "pom.xml" or production_source or owa_runtime:
            runtime_files.append(path)
    if not runtime_files:
        raise SystemExit(f"OpenMRS module has no runtime inputs: {module_root.relative_to(ROOT)}")
    digest = hashlib.sha256()
    for path in sorted(
        runtime_files, key=lambda item: item.relative_to(module_root).as_posix()
    ):
        relative = path.relative_to(module_root).as_posix()
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        digest.update(read_normalized_bytes(path))
        digest.update(b"\0")
    for path in openmrs_external_resource_files(module_root):
        digest.update(("external:" + path.relative_to(ROOT).as_posix()).encode("utf-8"))
        digest.update(b"\0")
        digest.update(read_normalized_bytes(path))
        digest.update(b"\0")
    return digest.hexdigest()


def openmrs_source_modules(modules: list[str]) -> dict[str, dict[str, str]]:
    assembled = set(modules)
    result: dict[str, dict[str, str]] = {}
    configs = sorted(ROOT.glob("**/omod/src/main/resources/config.xml"))
    for config in configs:
        if any(part in {"source-material", "target", ".git"} for part in config.parts):
            continue
        module_root = config.parents[4]
        pom = module_root / "pom.xml"
        if not pom.is_file():
            continue
        pom_root = ET.parse(pom).getroot()
        module_id = xml_child_text(pom_root, "artifactId")
        version = xml_child_text(pom_root, "version")
        if module_id not in assembled:
            continue
        if not version:
            raise SystemExit(f"assembled OpenMRS source module has no root version: {module_id}")
        if module_id in result:
            raise SystemExit(f"assembled OpenMRS module has duplicate source roots: {module_id}")
        for child_pom in sorted(module_root.glob("*/pom.xml")):
            child_name = child_pom.parent.name
            if child_name != "api" and child_name != "omod" \
                    and not child_name.startswith("api-") and not child_name.startswith("omod-"):
                continue
            child_root = ET.parse(child_pom).getroot()
            parent = next(
                (child for child in child_root if child.tag.rsplit("}", 1)[-1] == "parent"),
                None,
            )
            if parent is None:
                continue
            parent_fields = {
                child.tag.rsplit("}", 1)[-1]: (child.text or "").strip()
                for child in parent
            }
            if parent_fields.get("artifactId") == module_id and parent_fields.get("version") != version:
                raise SystemExit(
                    f"OpenMRS module child parent version drift: "
                    f"{child_pom.relative_to(ROOT)}={parent_fields.get('version')} root={version}"
                )
        result[module_id] = {
            "sourcePath": module_root.relative_to(ROOT).as_posix(),
            "version": version,
            "sourceSha256": openmrs_runtime_digest(module_root),
        }
    return result


def openmrs_numeric_version(version: str) -> tuple[int, ...]:
    numeric = version.split("-", 1)[0]
    if not numeric or any(not part.isdigit() for part in numeric.split(".")):
        raise SystemExit(f"OpenMRS module version must have a numeric core: {version}")
    return tuple(int(part) for part in numeric.split("."))


def openmrs_module_policies(modules: list[str]) -> dict[str, dict[str, object]]:
    policies = {module: {"mandatory": False} for module in modules}
    if "referencedemodata" in policies:
        policies["referencedemodata"]["executionPolicy"] = "manual-only"
    distro_versions = openmrs_distro_versions()
    missing_versions = sorted(set(modules) - set(distro_versions))
    if missing_versions:
        raise SystemExit(
            "assembled OpenMRS modules have no distro version: " + ", ".join(missing_versions)
        )
    for module_id, source in openmrs_source_modules(modules).items():
        distro_version = distro_versions[module_id]
        if source["version"] != distro_version:
            raise SystemExit(
                f"OpenMRS module source/distro version drift: {module_id} "
                f"source={source['version']} distro={distro_version}"
            )
        policies[module_id].update(source)
    return policies


def module_tree_unchanged(source_path: str, baseline_ref: str) -> bool:
    external = {
        path.parent.relative_to(ROOT).as_posix()
        for path in openmrs_external_resource_files(ROOT / source_path)
    }
    result = subprocess.run(
        ["git", "diff", "--quiet", baseline_ref, "--", source_path, *sorted(external)],
        cwd=ROOT,
        check=False,
    )
    return result.returncode == 0


def align_unchanged_openmrs_digests(
    discovered: dict[str, object], locked: dict[str, object], baseline_ref: str
) -> None:
    """Keep lock hashes when the module git tree is unchanged.

    Windows Path sort of the same blobs can disagree with the Linux lock
    without any OpenMRS source change. Tree identity vs HEAD^ is the
    version-advance authority in that case.
    """
    try:
        discovered_policies = discovered["assemblies"]["openmrsOmodPolicies"]
        locked_policies = locked["assemblies"]["openmrsOmodPolicies"]
    except (KeyError, TypeError):
        return
    if not isinstance(discovered_policies, dict) or not isinstance(locked_policies, dict):
        return
    for module_id, policy in discovered_policies.items():
        locked_policy = locked_policies.get(module_id)
        if not isinstance(policy, dict) or not isinstance(locked_policy, dict):
            continue
        source_path = str(policy.get("sourcePath") or "")
        if not source_path or not module_tree_unchanged(source_path, baseline_ref):
            continue
        if "sourceSha256" in locked_policy:
            policy["sourceSha256"] = locked_policy["sourceSha256"]


def validate_openmrs_version_advances(value: dict[str, object], baseline_ref: str) -> None:
    relative_lock = LOCK.relative_to(ROOT).as_posix()
    committed = subprocess.run(
        ["git", "show", f"{baseline_ref}:{relative_lock}"],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    if committed.returncode:
        return
    try:
        previous = json.loads(committed.stdout)["assemblies"]["openmrsOmodPolicies"]
        current = value["assemblies"]["openmrsOmodPolicies"]
    except (json.JSONDecodeError, KeyError, TypeError):
        return
    for module_id, policy in current.items():
        old = previous.get(module_id) if isinstance(previous, dict) else None
        if not isinstance(old, dict) or "sourceSha256" not in old:
            continue
        if old.get("sourceSha256") == policy.get("sourceSha256"):
            continue
        source_path = str(policy.get("sourcePath") or "")
        if source_path and module_tree_unchanged(source_path, baseline_ref):
            continue
        old_version = str(old.get("version", ""))
        new_version = str(policy.get("version", ""))
        if openmrs_numeric_version(new_version) <= openmrs_numeric_version(old_version):
            raise SystemExit(
                f"OpenMRS module runtime inputs changed without a numeric version advance: "
                f"{module_id} {old_version} -> {new_version}"
            )


def o3_modules() -> dict[str, str]:
    value = json.loads(SPA.read_text(encoding="utf-8"))
    return dict(sorted(value["frontendModules"].items()))


# O3 evaluates backend module versions with the framework's
# isVersionSatisfied (esm-utils/src/version.ts): it keeps the first three
# numeric parts, turns any qualifier into a semver prerelease and calls
# semver.satisfies with includePrerelease. SRX downstream revisions
# (7.2.0.0.1, 2.2.0.0.11-SNAPSHOT) therefore reach O3 as 7.2.0 and
# 2.2.0-SNAPSHOT. The range subset below is the one assembled modules
# declare; any other syntax fails closed instead of being guessed.
O3_RANGE_OPERATORS = ("<=", ">=", "<", ">", "=")


def o3_installed_version(version: str) -> tuple[tuple[int, ...], tuple[str, ...]] | None:
    core, _, prerelease = version.partition("-")
    parts = core.split(".")
    if len(parts) < 3 or not all(part.isdigit() for part in parts[:3]):
        return None
    return tuple(int(part) for part in parts[:3]), tuple(prerelease.split(".")) if prerelease else ()


def o3_compare(left, right) -> int:
    if left[0] != right[0]:
        return -1 if left[0] < right[0] else 1
    left_pre, right_pre = left[1], right[1]
    if left_pre == right_pre:
        return 0
    if not left_pre or not right_pre:
        return 1 if not left_pre else -1
    for a, b in zip(left_pre, right_pre):
        if a == b:
            continue
        if a.isdigit() and b.isdigit():
            return -1 if int(a) < int(b) else 1
        if a.isdigit() or b.isdigit():
            return -1 if a.isdigit() else 1
        return -1 if a < b else 1
    return -1 if len(left_pre) < len(right_pre) else 1


def o3_range_comparators(simple: str) -> list[tuple[str, tuple]]:
    """Expand one comparator the way node-semver does with includePrerelease."""
    if simple == "*":
        return []
    operator = next((op for op in O3_RANGE_OPERATORS if simple.startswith(op)), "")
    body = simple[len(operator):]
    shorthand = body[:1] if body[:1] in ("^", "~") and not operator else ""
    body = body[len(shorthand):]
    core, _, prerelease = body.partition("-")
    parts = core.split(".")
    if not 1 <= len(parts) <= 3 or not all(part.isdigit() for part in parts):
        raise ValueError(simple)
    numbers = [int(part) for part in parts]
    pre = tuple(prerelease.split(".")) if prerelease else ()
    floor = lambda nums: (tuple(nums), ("0",))
    if len(numbers) < 3:
        if shorthand or pre:
            raise ValueError(simple)
        low = numbers + [0] * (3 - len(numbers))
        high = numbers[:-1] + [numbers[-1] + 1] + [0] * (3 - len(numbers))
        return {
            ">=": [(">=", floor(low))],
            ">": [(">=", floor(high))],
            "<": [("<", floor(low))],
            "<=": [("<", floor(high))],
            "": [(">=", floor(low)), ("<", floor(high))],
            "=": [(">=", floor(low)), ("<", floor(high))],
        }[operator]
    version = (tuple(numbers), pre)
    if shorthand == "~":
        return [(">=", version), ("<", floor([numbers[0], numbers[1] + 1, 0]))]
    if shorthand == "^":
        index = next((i for i, n in enumerate(numbers) if n), 2)
        upper = numbers[:index] + [numbers[index] + 1] + [0] * (2 - index)
        return [(">=", version), ("<", floor(upper))]
    return [(operator or "=", version)]


def o3_version_satisfied(required: str, installed: str) -> bool:
    version = o3_installed_version(installed)
    if version is None:
        return False
    for alternative in required.split("||"):
        comparators = [c for s in alternative.split() for c in o3_range_comparators(s)]
        if all(
            {
                "<": lambda d: d < 0, "<=": lambda d: d <= 0, ">": lambda d: d > 0,
                ">=": lambda d: d >= 0, "=": lambda d: d == 0,
            }[operator](o3_compare(version, bound))
            for operator, bound in comparators
        ):
            return True
    return False


def validate_o3_backend_dependencies() -> None:
    """Every assembled O3 module's backend range accepts the assembled OMOD."""
    omod_versions = openmrs_distro_versions()
    assembled = o3_modules()
    root_package = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
    failures = []
    for pattern in root_package["workspaces"]:
        for manifest in sorted(ROOT.glob(pattern + "/package.json")):
            name = json.loads(manifest.read_text(encoding="utf-8")).get("name")
            routes = manifest.parent / "src/routes.json"
            if name not in assembled or not routes.is_file():
                continue
            declared = json.loads(routes.read_text(encoding="utf-8"))
            for kind in ("backendDependencies", "optionalBackendDependencies"):
                for module_id, value in sorted((declared.get(kind) or {}).items()):
                    required = value if isinstance(value, str) else value.get("version", "")
                    installed = omod_versions.get(module_id)
                    if installed is None:
                        continue
                    try:
                        satisfied = o3_version_satisfied(required, installed)
                    except ValueError as error:
                        failures.append(f"{name} {kind}.{module_id}: unsupported range syntax {error}")
                        continue
                    if not satisfied:
                        failures.append(
                            f"{name} {kind}.{module_id} {required!r} rejects assembled {installed}"
                        )
    if failures:
        raise SystemExit(
            "O3 backend dependency ranges reject assembled OpenMRS module versions:\n  "
            + "\n  ".join(failures)
        )


def exact_env_value(path: Path, key: str) -> str:
    matches = []
    prefix = f"{key}="
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if line.startswith(prefix):
            matches.append(line[len(prefix):])
    if len(matches) != 1 or not matches[0]:
        raise SystemExit(
            f"Odoo configuration must define exactly one non-empty {key} in "
            f"{path.relative_to(ROOT)}"
        )
    return matches[0]


def comma_identifiers(value: str, label: str) -> list[str]:
    identifiers = value.split(",")
    if not all(identifier and identifier.strip() == identifier for identifier in identifiers):
        raise SystemExit(f"{label} contains an empty or whitespace-padded addon identifier")
    if len(identifiers) != len(set(identifiers)):
        raise SystemExit(f"{label} contains duplicate addon identifiers")
    return identifiers


def odoo_selection() -> tuple[list[str], list[str], bool]:
    base = comma_identifiers(
        exact_env_value(ODOO_BASE_SELECTION, "ODOO_ADDONS"),
        "deploy/golden.env ODOO_ADDONS",
    )
    enabled_text = exact_env_value(ODOO_BASE_SELECTION, "ENABLE_SSO")
    if enabled_text not in ("true", "false"):
        raise SystemExit("deploy/golden.env ENABLE_SSO must be true or false")

    overlay_text = ODOO_SSO_OVERLAY.read_text(encoding="utf-8")
    overlay_matches = re.findall(r"ADDONS=\$\{ODOO_ADDONS\},([^\s]+)", overlay_text)
    if len(overlay_matches) != 1:
        raise SystemExit(
            "Odoo SSO overlay must extend ODOO_ADDONS exactly once"
        )
    conditional = comma_identifiers(
        overlay_matches[0], "Odoo SSO conditional addon selection"
    )
    overlap = sorted(set(base) & set(conditional))
    if overlap:
        raise SystemExit(
            "Odoo base and conditional selections overlap: " + ", ".join(overlap)
        )
    return base, conditional, enabled_text == "true"


def odoo_runtime_roots() -> list[str]:
    matches = re.findall(
        r"^\s*addons_path\s*=\s*([^\n#]+)",
        ODOO_CONFIG.read_text(encoding="utf-8"),
        re.MULTILINE,
    )
    if len(matches) != 1:
        raise SystemExit("canonical Odoo configuration must define addons_path exactly once")
    roots = [item.strip() for item in matches[0].split(",")]
    if tuple(roots) != ODOO_RUNTIME_ROOTS:
        raise SystemExit(
            "canonical Odoo addons_path changed; review delivery resolution before updating the lock"
        )
    return roots


def odoo_link_map() -> dict[str, str]:
    tree = ast.parse(
        ODOO_LINK_GENERATOR.read_text(encoding="utf-8"),
        filename=str(ODOO_LINK_GENERATOR),
    )
    assignments = [
        node for node in tree.body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "ADDONS" for target in node.targets)
    ]
    if len(assignments) != 1:
        raise SystemExit("Odoo addon link generator must define one literal ADDONS map")
    try:
        raw = ast.literal_eval(assignments[0].value)
    except (ValueError, SyntaxError) as exc:
        raise SystemExit("Odoo ADDONS link map must be a safe literal") from exc
    if not isinstance(raw, dict) or not raw:
        raise SystemExit("Odoo ADDONS link map must be a non-empty object")

    result: dict[str, str] = {}
    for name, entry in raw.items():
        if (
            not isinstance(name, str)
            or not name
            or not isinstance(entry, tuple)
            or len(entry) != 3
            or not isinstance(entry[0], str)
            or not isinstance(entry[1], bool)
            or not isinstance(entry[2], str)
        ):
            raise SystemExit("Odoo ADDONS entries must retain the reviewed three-field shape")
        if name in result:
            raise SystemExit(f"duplicate Odoo ADDONS technical name {name}")
        result[name] = entry[0]
    return dict(sorted(result.items()))


def materialized_link_target(path: Path) -> str:
    if path.is_symlink():
        return os.readlink(path)
    if path.is_file():
        # Git materializes a symlink blob as a one-line file when core.symlinks
        # is false. Accept that checkout representation, but no arbitrary file.
        value = path.read_text(encoding="utf-8")
        if "\n" not in value and value:
            return value
    raise SystemExit(
        f"{display_path(path)} is neither a relative symlink nor its Git pointer representation"
    )


def validate_odoo_links(link_map: dict[str, str]) -> None:
    actual = sorted(path.name for path in ERP_ADDONS.iterdir() if path.name != "README.md")
    expected_names = sorted(link_map)
    if actual != expected_names:
        raise SystemExit(
            "erp/addons entries differ from tools/gen-odoo-addons.py ADDONS: "
            f"actual={actual}, expected={expected_names}"
        )
    root = ROOT.resolve()
    for name, source in link_map.items():
        link = ERP_ADDONS / name
        target = materialized_link_target(link)
        if Path(target).is_absolute():
            raise SystemExit(f"erp/addons/{name} uses an absolute target")
        expected = os.path.relpath(ROOT / source, ERP_ADDONS)
        if os.path.normpath(target) != os.path.normpath(expected):
            raise SystemExit(
                f"erp/addons/{name} points to {target}, expected {expected}"
            )
        resolved = (ERP_ADDONS / target).resolve()
        if not resolved.is_relative_to(root):
            raise SystemExit(f"erp/addons/{name} escapes the repository")
        if not (resolved / "__manifest__.py").is_file():
            raise SystemExit(f"erp/addons/{name} target has no __manifest__.py")


def safe_odoo_manifest(path: Path) -> dict[str, object]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (OSError, SyntaxError) as exc:
        raise SystemExit(f"cannot safely parse Odoo manifest {display_path(path)}: {exc}") from exc
    if len(tree.body) != 1 or not isinstance(tree.body[0], ast.Expr):
        raise SystemExit(
            f"Odoo manifest is not one literal expression: {display_path(path)}"
        )
    try:
        value = ast.literal_eval(tree.body[0].value)
    except (ValueError, SyntaxError) as exc:
        raise SystemExit(
            f"Odoo manifest contains executable or unsupported syntax: {display_path(path)}"
        ) from exc
    if not isinstance(value, dict):
        raise SystemExit(f"Odoo manifest is not an object: {display_path(path)}")

    depends = value.get("depends", [])
    if not isinstance(depends, (list, tuple)) or not all(
        isinstance(item, str) and item for item in depends
    ):
        raise SystemExit(f"Odoo manifest has invalid depends: {display_path(path)}")
    if len(depends) != len(set(depends)):
        raise SystemExit(f"Odoo manifest has duplicate depends: {display_path(path)}")

    auto_install = value.get("auto_install", False)
    if not isinstance(auto_install, (bool, list, tuple)):
        raise SystemExit(f"Odoo manifest has invalid auto_install: {display_path(path)}")
    if isinstance(auto_install, (list, tuple)):
        if not all(isinstance(item, str) and item for item in auto_install):
            raise SystemExit(f"Odoo manifest has invalid auto_install triggers: {display_path(path)}")
        if len(auto_install) != len(set(auto_install)):
            raise SystemExit(f"Odoo manifest repeats auto_install triggers: {display_path(path)}")
        outside = sorted(set(auto_install) - set(depends))
        if outside:
            raise SystemExit(
                f"Odoo manifest auto_install triggers are not dependencies in "
                f"{display_path(path)}: {outside}"
            )
    return {
        "depends": list(depends),
        "autoInstall": list(auto_install) if isinstance(auto_install, (list, tuple)) else auto_install,
        "installable": value.get("installable", True),
        "application": value.get("application", False),
        "version": value.get("version", ""),
    }


def odoo_manifest_candidates() -> list[Path]:
    # Maven packages some addons into target/; that build output is not a source manifest.
    paths = [
        path for path in ERP_ROOT.rglob("__manifest__.py")
        if ERP_ADDONS not in path.parents
        and "target" not in path.relative_to(ERP_ROOT).parts
    ]
    paths.extend(ODOO_VENDOR_ROOT.rglob("__manifest__.py"))
    return sorted(set(paths), key=lambda path: path.relative_to(ROOT).as_posix())


def source_provenance(path: Path, sources: list[dict[str, object]]) -> dict[str, object]:
    relative = path.relative_to(ROOT)
    owners = []
    for source in sources:
        target = Path(str(source["target"]))
        if relative == target or target in relative.parents:
            owners.append((len(target.parts), source))
    if owners:
        owner = max(owners, key=lambda item: item[0])[1]
        return {
            "kind": "imported",
            "sourceOwner": owner["target"],
            "repository": owner["repository"],
            "commit": owner["commit"],
            "version": owner["version"],
        }
    first_party = Path("erp/srx-addons")
    if relative == first_party or first_party in relative.parents:
        return {
            "kind": "first-party",
            "sourceOwner": first_party.as_posix(),
            "repository": "SEKMET_HIS",
        }
    raise SystemExit(f"Odoo source has no provenance owner: {relative}")


def validate_odoo_delivery_inputs() -> None:
    image = ODOO_IMAGE.read_text(encoding="utf-8")
    for required in (
        "COPY --from=odoocore . /opt/odoo/",
        "COPY --from=srxerp . /opt/srx-erp/",
    ):
        if required not in image:
            raise SystemExit(f"Odoo image delivery omits {required}")
    ignore = ODOO_IMAGE_CONTEXT.read_text(encoding="utf-8")
    for required in ("!addons/**", "!oca/**", "!srx-addons/**"):
        if required not in ignore:
            raise SystemExit(f"Odoo image context omits {required}")
    build_compose = ODOO_BUILD_COMPOSE.read_text(encoding="utf-8")
    for required in ("odoocore: ${REPO_ROOT}/erp/odoo-core", "srxerp: ${REPO_ROOT}/erp"):
        if required not in build_compose:
            raise SystemExit(f"Odoo build context omits {required}")
    distro = OZONE_POM.read_text(encoding="utf-8")
    for required in (
        "<includeArtifactIds>${odooInitializerArtifactId}</includeArtifactIds>",
        "<includeArtifactIds>${odooSsoUserRolesArtifactId}</includeArtifactIds>",
        "/binaries/odoo/addons/sso_user_roles",
    ):
        if required not in distro:
            raise SystemExit(f"Ozone distro Odoo delivery omits {required}")


def odoo_effective_sources(link_map: dict[str, str]) -> dict[str, dict[str, object]]:
    candidates: dict[str, list[dict[str, object]]] = {}

    def add(name: str, manifest: Path, delivery_class: str, runtime_root: str) -> None:
        candidates.setdefault(name, []).append({
            "manifestPath": manifest,
            "sourcePath": manifest.parent,
            "deliveryClass": delivery_class,
            "runtimeRoot": runtime_root,
        })

    for root, runtime_root in zip(
        ODOO_CORE_ROOTS, (ODOO_IMPLICIT_CORE_ROOT, "/opt/odoo/addons")
    ):
        for manifest in sorted(root.glob("*/__manifest__.py")):
            add(manifest.parent.name, manifest, "odoo-core", runtime_root)
    for name, source in link_map.items():
        add(name, ROOT / source / "__manifest__.py", "image-baked-oca-srx", "/opt/srx-erp/addons")
    add(
        "odoo_initializer",
        ODOO_INITIALIZER_MANIFEST,
        "maven-distro",
        "/mnt/extra-addons",
    )
    add(
        "sso_user_roles",
        ODOO_SSO_ROLES_MANIFEST,
        "maven-distro",
        "/mnt/extra-addons",
    )
    for name in ("auth_oidc", "auth_oauth_autologin"):
        add(
            name,
            ODOO_VENDOR_ROOT / name / "__manifest__.py",
            "vendored-auth-distro",
            "/mnt/extra-addons",
        )

    duplicates = {
        name: [item["manifestPath"].relative_to(ROOT).as_posix() for item in values]
        for name, values in candidates.items() if len(values) != 1
    }
    if duplicates:
        raise SystemExit(
            "duplicate or shadowed Odoo technical names across effective roots: "
            + json.dumps(duplicates, sort_keys=True)
        )
    result = {name: values[0] for name, values in candidates.items()}
    missing = [
        item["manifestPath"].relative_to(ROOT).as_posix()
        for item in result.values() if not item["manifestPath"].is_file()
    ]
    if missing:
        raise SystemExit("effective Odoo manifests are missing: " + ", ".join(sorted(missing)))
    return dict(sorted(result.items()))


def odoo_auto_install_triggers(manifest: dict[str, object]) -> list[str] | None:
    value = manifest["autoInstall"]
    if value is True:
        return list(manifest["depends"])
    if isinstance(value, list):
        return value
    return None


def odoo_node(
    name: str,
    source: dict[str, object],
    sources: list[dict[str, object]],
) -> dict[str, object]:
    manifest_path = source["manifestPath"]
    manifest = safe_odoo_manifest(manifest_path)
    return {
        "manifest": manifest_path.relative_to(ROOT).as_posix(),
        "source": source["sourcePath"].relative_to(ROOT).as_posix(),
        "deliveryClass": source["deliveryClass"],
        "runtimeRoot": source["runtimeRoot"],
        "depends": manifest["depends"],
        "autoInstall": manifest["autoInstall"],
        "installable": manifest["installable"],
        "application": manifest["application"],
        "version": manifest["version"],
        "provenance": source_provenance(manifest_path, sources),
    }


def resolve_odoo_closure(
    configured: list[str],
    conditional: set[str],
    nodes: dict[str, dict[str, object]],
) -> tuple[dict[str, dict[str, object]], dict[str, dict[str, object]]]:
    missing = sorted(set(configured) - set(nodes))
    if missing:
        raise SystemExit("configured Odoo addons have no effective manifest: " + ", ".join(missing))
    closure = set(configured)
    classification = {
        name: "conditional" if name in conditional else "active"
        for name in configured
    }

    while True:
        before = set(closure)
        for parent in sorted(list(closure)):
            for dependency in nodes[parent]["depends"]:
                if dependency not in nodes:
                    raise SystemExit(
                        f"Odoo addon {parent} has unresolved dependency {dependency}"
                    )
                if dependency not in closure:
                    closure.add(dependency)
                    classification[dependency] = "dependency-only"
        for name, node in sorted(nodes.items()):
            if name in closure:
                continue
            triggers = odoo_auto_install_triggers(node)
            if triggers is not None and set(triggers) <= closure:
                closure.add(name)
                classification[name] = "auto-install"
        if closure == before:
            break

    uninstallable = sorted(name for name in closure if nodes[name]["installable"] is not True)
    if uninstallable:
        raise SystemExit("Odoo source closure contains non-installable addons: " + ", ".join(uninstallable))

    dependency_of: dict[str, list[str]] = {name: [] for name in closure}
    for parent in closure:
        for dependency in nodes[parent]["depends"]:
            if dependency in closure:
                dependency_of[dependency].append(parent)

    configured_nodes: dict[str, dict[str, object]] = {}
    closure_nodes: dict[str, dict[str, object]] = {}
    for name in sorted(closure):
        node = dict(nodes[name])
        node["classification"] = classification[name]
        node["dependencyOf"] = sorted(dependency_of[name])
        triggers = odoo_auto_install_triggers(node)
        node["autoInstallTriggeredBy"] = sorted(triggers or [])
        closure_nodes[name] = node
        if name in configured:
            direct = dict(node)
            direct["requestedBy"] = (
                "ozone/ozone-docker-compose/docker-compose-odoo-sso.yml"
                if name in conditional
                else "deploy/golden.env#ODOO_ADDONS"
            )
            configured_nodes[name] = direct
    return configured_nodes, closure_nodes


def validate_odoo_explicit_selection(
    configured: dict[str, dict[str, object]],
    closure: dict[str, dict[str, object]],
) -> None:
    implicit = sorted(set(closure) - set(configured))
    if implicit:
        raise SystemExit(
            "Odoo source closure contains addons that are not explicitly selected: "
            + ", ".join(implicit)
        )


def retained_odoo_manifests(
    candidates: list[Path],
    closure: dict[str, dict[str, object]],
    sources: list[dict[str, object]],
) -> dict[str, object]:
    active_paths = {str(node["manifest"]) for node in closure.values()}
    grouped: dict[str, list[dict[str, object]]] = {}
    for path in candidates:
        relative = path.relative_to(ROOT).as_posix()
        if relative in active_paths:
            continue
        manifest = safe_odoo_manifest(path)
        provenance = source_provenance(path, sources)
        owner = str(provenance["sourceOwner"])
        grouped.setdefault(owner, []).append({
            "technicalName": path.parent.name,
            "manifest": relative,
            "installable": manifest["installable"],
        })
    ordered = {
        owner: sorted(values, key=lambda item: (item["technicalName"], item["manifest"]))
        for owner, values in sorted(grouped.items())
    }
    return {
        "count": sum(len(values) for values in ordered.values()),
        "bySourceOwner": ordered,
    }


def validate_odoo_reconciler(conditional: list[str]) -> None:
    text = ODOO_RECONCILER.read_text(encoding="utf-8")
    function_match = re.search(
        r"reconcile_release_odoo_modules\(\)\s*\{(?P<body>.*?)\n\}", text, re.DOTALL
    )
    if not function_match:
        raise SystemExit("release lifecycle omits reconcile_release_odoo_modules")
    body = function_match.group("body")
    if "ODOO_ADDONS" not in body:
        raise SystemExit("Odoo reconciliation no longer consumes canonical ODOO_ADDONS")
    condition = re.search(
        r'if\s+\[\s+"\$\{ENABLE_SSO:-true\}"\s+=\s+true\s+\];\s+then(?P<body>.*?)fi',
        body,
        re.DOTALL,
    )
    if not condition:
        raise SystemExit("Odoo reconciliation omits the ENABLE_SSO conditional")
    additions = re.findall(r'addons\+="\,([^"]+)"', condition.group("body"))
    if len(additions) != 1 or comma_identifiers(
        additions[0], "Odoo reconciliation conditional addons"
    ) != conditional:
        raise SystemExit("Odoo reconciliation conditional addons differ from the SSO overlay")
    if '-e "ADDONS_LIST=$addons" odoo -u "$addons" --stop-after-init' not in body:
        raise SystemExit("Odoo reconciliation must install and upgrade every selected addon")
    entrypoint = ODOO_ENTRYPOINT.read_text(encoding="utf-8")
    if ': ${ADDONS_LIST:=$ADDONS}' not in entrypoint:
        raise SystemExit("Odoo entrypoint no longer consumes the selected addon list")
    if ('MISSING_ADDONS=$(missing_addons "$ADDONS_LIST")' not in entrypoint
            or 'ADDON_ARGS=(-i "$MISSING_ADDONS")' not in entrypoint):
        raise SystemExit("Odoo entrypoint no longer installs the selected addons the database lacks")
    if "verify_release_odoo_modules_installed" not in text:
        raise SystemExit("Odoo reconciliation omits selected-addon installed-state readback")
    if "SRX_ODOO_SELECTED_MODULES=PASS" not in text:
        raise SystemExit("Odoo installed-state readback omits its success receipt")


def odoo_assembly(sources: list[dict[str, object]]) -> dict[str, object]:
    base, conditional, condition_enabled = odoo_selection()
    roots = odoo_runtime_roots()
    validate_odoo_delivery_inputs()
    validate_odoo_reconciler(conditional)
    link_map = odoo_link_map()
    validate_odoo_links(link_map)
    effective = odoo_effective_sources(link_map)
    nodes = {
        name: odoo_node(name, source, sources)
        for name, source in effective.items()
    }
    configured, closure = resolve_odoo_closure(
        base + conditional, set(conditional), nodes
    )
    validate_odoo_explicit_selection(configured, closure)
    candidates = odoo_manifest_candidates()
    retained = retained_odoo_manifests(candidates, closure, sources)
    return {
        "configuration": {
            "baseSource": "deploy/golden.env#ODOO_ADDONS",
            "conditionalSource": "ozone/ozone-docker-compose/docker-compose-odoo-sso.yml",
            "condition": "ENABLE_SSO",
            "conditionEnabled": condition_enabled,
            "runtimeConfiguration": ODOO_CONFIG.relative_to(ROOT).as_posix(),
            "addonsPath": roots,
            "implicitCorePath": ODOO_IMPLICIT_CORE_ROOT,
            "reconciliationSource": "deploy/srx-compose.sh#reconcile_release_odoo_modules",
            "installedStateReadback": "deploy/srx-compose.sh#verify_release_odoo_modules_installed",
        },
        "counts": {
            "configuredActive": len(base),
            "configuredConditional": len(conditional),
            "configuredTotal": len(configured),
            "resolvedSourceClosure": len(closure),
            "dependencyOnly": sum(
                node["classification"] == "dependency-only" for node in closure.values()
            ),
            "autoInstall": sum(
                node["classification"] == "auto-install" for node in closure.values()
            ),
            "repositoryManifestCandidates": len(candidates),
            "retainedUnassembled": retained["count"],
        },
        "configuredAddons": configured,
        "resolvedSourceClosure": closure,
        "retainedUnassembled": retained,
        "diagnostics": {
            "duplicateOrShadowed": [],
            "missingManifests": [],
            "nonInstallableSelections": [],
            "provenanceGaps": [],
            "unresolvedDependencies": [],
        },
    }


def render_odoo_readme(odoo: dict[str, object]) -> str:
    configuration = odoo["configuration"]
    counts = odoo["counts"]
    closure = odoo["resolvedSourceClosure"]
    retained = odoo["retainedUnassembled"]
    lines = [
        "# Odoo addon assembly",
        "",
        "GENERATED by `python3 tools/application-component-graph.py update-lock`.",
        "Do not edit this inventory by hand. The machine authority is",
        "`deploy/application-component-lock.json#assemblies.odoo`; selection intent remains",
        "`deploy/golden.env#ODOO_ADDONS` plus the conditional Odoo SSO Compose overlay.",
        "",
        "All source-reachable modules are explicit selections. The release lifecycle installs",
        "and upgrades them, then requires a release-specific `ir_module_module` readback.",
        "",
        "## Current projection",
        "",
        f"- Configured: {counts['configuredTotal']} ({counts['configuredActive']} active, {counts['configuredConditional']} conditional SSO)",
        f"- Source-reachable closure: {counts['resolvedSourceClosure']} ({counts['dependencyOnly']} dependency-only, {counts['autoInstall']} auto-install)",
        f"- Retained unassembled: {counts['retainedUnassembled']} of {counts['repositoryManifestCandidates']} repository manifests",
        f"- Runtime addon roots: `{','.join(configuration['addonsPath'])}` plus implicit `{configuration['implicitCorePath']}`",
        "",
        "## Resolved source closure",
        "",
        "| Technical name | Classification | Source | Delivery | Runtime root |",
        "|---|---|---|---|---|",
    ]
    for name, node in closure.items():
        lines.append(
            f"| `{name}` | {node['classification']} | `{node['source']}` | "
            f"{node['deliveryClass']} | `{node['runtimeRoot']}` |"
        )
    lines.extend((
        "",
        "## Retained source summary",
        "",
        "These manifests remain discoverable for provenance and future upgrade planning but",
        "are outside the current resolved source assembly.",
        "",
        "| Source owner | Manifest count |",
        "|---|---:|",
    ))
    for owner, manifests in retained["bySourceOwner"].items():
        lines.append(f"| `{owner}` | {len(manifests)} |")
    lines.extend((
        "",
        "`erp/addons/` remains the physical technical-name link directory for reviewed",
        "OCA/SRX image inputs. Its link map is validated against",
        "`tools/gen-odoo-addons.py::ADDONS`; it is not a second inventory authority.",
        "",
    ))
    return "\n".join(lines)


def render_odoo_addons_pointer() -> str:
    return (
        "# Odoo addon links\n\n"
        "This directory contains the reviewed technical-name links materialized by "
        "`tools/gen-odoo-addons.py`.\n\n"
        "It is not an addon inventory or authority. See `erp/README.md` for the generated "
        "human view and `deploy/application-component-lock.json#assemblies.odoo` for the "
        "enforced machine-readable assembly.\n"
    )


def discover() -> dict[str, object]:
    validate_donor_boundary()
    sources = manifest_sources()
    missing = [item["target"] for item in sources if not item["imported"]]
    openmrs_omods = openmrs_modules()
    return {
        "schemaVersion": 2,
        "inputs": {
            "importManifest": "import-manifest.csv",
            "importManifestSha256": sha256(MANIFEST),
            "stackContract": "deploy/stack-contract.json",
            "stackContractSha256": sha256(STACK_CONTRACT),
            "applicationNetworkPolicy": "deploy/application-network-policy.json",
            "applicationNetworkPolicySha256": sha256(NETWORK_POLICY),
            "runtimeInventory": "deploy/d20-runtime-services.txt",
            "applicationDownloadAudit": "tools/audit-application-downloads.py",
            "applicationDownloadAuditSha256": sha256(DOWNLOAD_AUDIT),
            "openmrsDistro": DISTRO.relative_to(ROOT).as_posix(),
            "ozoneDistroPom": OZONE_POM.relative_to(ROOT).as_posix(),
            "ozoneDistroPomSha256": sha256(OZONE_POM),
            "o3Assembly": SPA.relative_to(ROOT).as_posix(),
            "odooBaseSelection": ODOO_BASE_SELECTION.relative_to(ROOT).as_posix(),
            "odooBaseSelectionSha256": sha256(ODOO_BASE_SELECTION),
            "odooConditionalSelection": ODOO_SSO_OVERLAY.relative_to(ROOT).as_posix(),
            "odooConditionalSelectionSha256": sha256(ODOO_SSO_OVERLAY),
            "odooRuntimeConfiguration": ODOO_CONFIG.relative_to(ROOT).as_posix(),
            "odooRuntimeConfigurationSha256": sha256(ODOO_CONFIG),
            "odooReconciliation": ODOO_RECONCILER.relative_to(ROOT).as_posix(),
            "odooReconciliationSha256": sha256(ODOO_RECONCILER),
            "odooEntrypoint": ODOO_ENTRYPOINT.relative_to(ROOT).as_posix(),
            "odooEntrypointSha256": sha256(ODOO_ENTRYPOINT),
            "odooLinkMap": ODOO_LINK_GENERATOR.relative_to(ROOT).as_posix(),
            "odooLinkMapSha256": sha256(ODOO_LINK_GENERATOR),
            "odooImage": ODOO_IMAGE.relative_to(ROOT).as_posix(),
            "odooImageSha256": sha256(ODOO_IMAGE),
            "odooImageContext": ODOO_IMAGE_CONTEXT.relative_to(ROOT).as_posix(),
            "odooImageContextSha256": sha256(ODOO_IMAGE_CONTEXT),
            "odooBuildCompose": ODOO_BUILD_COMPOSE.relative_to(ROOT).as_posix(),
            "odooBuildComposeSha256": sha256(ODOO_BUILD_COMPOSE),
            "odooManifestSemantics": ODOO_MANIFEST_SEMANTICS.relative_to(ROOT).as_posix(),
            "odooManifestSemanticsSha256": sha256(ODOO_MANIFEST_SEMANTICS),
        },
        "authority": {
            "clinicalUi": "o3",
            "legacyUi": "loaded-admin-and-compatibility-reference-only",
            "laboratorySystemOfRecord": "senaite",
            "erpSystemOfRecord": "odoo",
            "analyticsPublicSurface": "superset",
            "pacsPublicSurface": "orthanc-explorer-2-default-with-sekmet-radiology-launcher",
        },
        "assemblies": {
            "defaultRuntimeServices": runtime_services(),
            "openmrsOmods": openmrs_omods,
            "openmrsOmodPolicies": openmrs_module_policies(openmrs_omods),
            "o3Modules": o3_modules(),
            "senaiteLocalDistributions": [
                "senaite.core", "senaite.lims", "senaite.app.listing",
                "senaite.app.spotlight", "senaite.app.supermodel",
                "senaite.impress", "senaite.jsonapi",
            ],
            "analytics": {
                "expectedFlinkJobs": 15,
                "taskManagerSlots": 20,
                "publicServices": ["superset"],
                "requiredServices": ["analytics", "analytics-connect", "analytics-connect-setup", "analytics-migration", "superset", "superset-init", "superset-worker"],
            },
            "pacs": {
                "activationSwitch": "ENABLE_ORTHANC",
                "defaultEnabled": True,
                "publicService": "orthanc",
                "internalAuthService": "orthanc-auth-service",
                "applicationArtifactPolicy": "pinned-in-tree-source-only",
                "confirmationLogAudit": "python3 tools/audit-application-downloads.py confirm <build-log>",
            },
            "optionalCapabilities": {
            },
            "odoo": odoo_assembly(sources),
        },
        "sourceOwners": sources,
        "missingImportedOwners": missing,
    }


def atomic_write(path: Path, value: object) -> None:
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, 0o644)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def atomic_write_text(path: Path, value: str) -> None:
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(value)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, 0o644)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def parse_compose_ps(payload: str) -> list[object]:
    """Accept both Compose's JSON array and newline-delimited JSON formats."""
    decoder = json.JSONDecoder()
    values: list[object] = []
    offset = 0
    while offset < len(payload):
        while offset < len(payload) and payload[offset].isspace():
            offset += 1
        if offset == len(payload):
            break
        value, offset = decoder.raw_decode(payload, offset)
        if isinstance(value, list):
            values.extend(value)
        else:
            values.append(value)
    return values


def live_snapshot() -> dict[str, object]:
    wrapper = ROOT / "deploy/srx-compose.sh"
    completed = subprocess.run(
        ["bash", str(wrapper), "ps", "--format", "json"],
        cwd=ROOT, text=True, capture_output=True,
    )
    if completed.returncode:
        raise SystemExit(completed.stderr or completed.stdout)
    return {
        "schemaVersion": 1,
        "sourceLockSha256": sha256(LOCK),
        "composePs": parse_compose_ps(completed.stdout),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=("discover", "check", "capture-live", "update-lock"))
    args = parser.parse_args()
    if args.operation == "discover":
        json.dump(discover(), sys.stdout, indent=2, sort_keys=True)
        print()
    elif args.operation == "update-lock":
        value = discover()
        if value["missingImportedOwners"]:
            raise SystemExit("refusing lock update: source owners are not imported")
        validate_openmrs_version_advances(value, "HEAD")
        readme = render_odoo_readme(value["assemblies"]["odoo"])
        addons_pointer = render_odoo_addons_pointer()
        atomic_write(LOCK, value)
        atomic_write_text(ERP_README, readme)
        atomic_write_text(ERP_ADDONS_README, addons_pointer)
        print(f"updated {LOCK.relative_to(ROOT)}")
    elif args.operation == "check":
        subprocess.run(
            [sys.executable, str(MAVEN_PARALLEL_POLICY), str(ROOT)], cwd=ROOT, check=True
        )
        subprocess.run(
            [sys.executable, str(DOWNLOAD_AUDIT), "inventory"], cwd=ROOT, check=True
        )
        discovered = discover()
        locked = json.loads(LOCK.read_text(encoding="utf-8"))
        has_parent = (
            subprocess.run(
                ["git", "rev-parse", "--verify", "--quiet", "HEAD^"],
                cwd=ROOT,
                capture_output=True,
                check=False,
            ).returncode
            == 0
        )
        if has_parent:
            align_unchanged_openmrs_digests(discovered, locked, "HEAD^")
            validate_openmrs_version_advances(discovered, "HEAD^")
        if locked != discovered:
            raise SystemExit("application component lock is stale; review discover, then run update-lock")
        expected_readme = render_odoo_readme(discovered["assemblies"]["odoo"])
        if not ERP_README.is_file() or ERP_README.read_text(encoding="utf-8") != expected_readme:
            raise SystemExit("erp/README.md is stale; review discover, then run update-lock")
        expected_pointer = render_odoo_addons_pointer()
        if ERP_ADDONS_README.read_text(encoding="utf-8") != expected_pointer:
            raise SystemExit("erp/addons/README.md is stale; review discover, then run update-lock")
        validate_o3_backend_dependencies()
        print(f"application component graph: PASS ({len(discovered['sourceOwners'])} source owners)")
    else:
        json.dump(live_snapshot(), sys.stdout, indent=2, sort_keys=True)
        print()


if __name__ == "__main__":
    main()
