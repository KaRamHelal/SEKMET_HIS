#!/usr/bin/env python3
"""Content-addressed SRX release planning, receipts, activation and status.

This tool does not build or deploy.  The compose wrapper remains the only
runtime/build entrypoint; it calls this tool to keep release state atomic and
machine-readable.
"""

from __future__ import annotations

import argparse
import bisect
import copy
import datetime as dt
import hashlib
import importlib.util
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
from typing import Any


LIFECYCLE_STATUSES = (
    "build_only",
    "deploying",
    "failed",
    "ready",
)

CLINICAL_REQUEST_BOUNDARY_COMMIT = "4dcd32bf9117e749998bc4363631af10915d2e8c"
REPOSITORY_ROOT = pathlib.Path(__file__).resolve().parents[1]

_MAVEN_LINEAGES: dict[tuple[str, tuple[str, ...]], tuple[Any, dict[str, Any]]] = {}
_TRACKED_FILES: dict[str, list[str]] = {}


def run(*args: str, cwd: pathlib.Path | None = None) -> str:
    command = list(args)
    shell = False
    if os.name == "nt":
        resolved = shutil.which(command[0])
        if resolved:
            command[0] = resolved
            shell = resolved.lower().endswith((".cmd", ".bat"))
    invocation: str | list[str] = subprocess.list2cmdline(command) if shell else command
    return subprocess.check_output(invocation, cwd=cwd, text=True, shell=shell).strip()


def read_json(path: pathlib.Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as stream:
        return json.load(stream)


def read_json_input(value: str) -> dict[str, Any]:
    return json.load(sys.stdin) if value == "-" else read_json(pathlib.Path(value))


def atomic_json(path: pathlib.Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def contract(repo: pathlib.Path) -> dict[str, Any]:
    value = read_json(repo / "deploy/stack-contract.json")
    inventory = [
        line.strip()
        for line in (repo / "deploy/local-source-images.txt").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    units = list(value.get("buildUnits", {}))
    if inventory != units:
        raise SystemExit(
            "deploy/local-source-images.txt must mirror stack-contract.json buildUnits exactly"
        )
    enabled_units: dict[str, Any] = {}
    for name, unit in value["buildUnits"].items():
        switch = unit.get("enabledBy")
        if switch:
            setting = os.environ.get(switch, "false")
            if setting not in {"true", "false"}:
                raise SystemExit(f"{switch} must be true or false")
            if setting != "true":
                continue
        enabled_units[name] = unit
    value["buildUnits"] = enabled_units
    return value


def active_manifest(state: pathlib.Path) -> dict[str, Any] | None:
    live_path = state / "live-stack.json"
    if live_path.exists():
        live = read_json(live_path)
        manifest_path = pathlib.Path(live["manifestPath"])
        if manifest_path.exists():
            return read_json(manifest_path)
    active_env = state / "active-release.env"
    if active_env.exists():
        values = dict(
            line.rstrip("\n").split("=", 1)
            for line in active_env.read_text(encoding="utf-8").splitlines()
            if line and not line.startswith("#") and "=" in line
        )
        tag = values.get("SRX_RELEASE_TAG")
        manifest_path = state / "releases" / str(tag) / "manifest.json"
        if tag and manifest_path.exists():
            return read_json(manifest_path)
    return None


def source_has_clinical_request_boundary(source: str) -> bool:
    has_commit = subprocess.run(
        ("git", "cat-file", "-e", f"{CLINICAL_REQUEST_BOUNDARY_COMMIT}^{{commit}}"),
        cwd=REPOSITORY_ROOT,
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if has_commit.returncode != 0:
        return True
    result = subprocess.run(
        (
            "git",
            "merge-base",
            "--is-ancestor",
            CLINICAL_REQUEST_BOUNDARY_COMMIT,
            source,
        ),
        cwd=REPOSITORY_ROOT,
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )
    if result.returncode == 0:
        return True
    if result.returncode == 1:
        return False
    raise SystemExit(
        "cannot evaluate clinical-request boundary ancestry: "
        + result.stderr.strip()
    )


def maven_profiles() -> tuple[str, ...]:
    profiles = ["distro", "frontend"]
    for setting, profile in (("ENABLE_ORTHANC", "orthanc"),):
        value = os.environ.get(setting, "false")
        if value not in {"true", "false"}:
            raise SystemExit(f"{setting} must be true or false")
        if value == "true":
            profiles.append(profile)
    return tuple(profiles)


def maven_production_fingerprint(repo: pathlib.Path, module_path: str) -> str:
    profiles = maven_profiles()
    key = (str(repo), profiles)
    if key not in _MAVEN_LINEAGES:
        source = repo / "tools/maven-cache-lineage.py"
        spec = importlib.util.spec_from_file_location("srx_maven_cache_lineage", source)
        if spec is None or spec.loader is None:
            raise SystemExit(f"cannot load Maven lineage owner: {source}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        lineage = module.Lineage(repo, set(profiles), "package")
        models = {
            model.directory.relative_to(repo).as_posix(): model
            for model in lineage.models
        }
        _MAVEN_LINEAGES[key] = (lineage, models)
    lineage, models = _MAVEN_LINEAGES[key]
    model = models.get(module_path)
    if model is None:
        raise SystemExit(f"unknown Maven production module: {module_path}")
    return str(lineage.metadata(model)["production"]["final"])


def git_input(repo: pathlib.Path, paths: list[str]) -> str:
    digest = hashlib.sha256()
    ordinary: list[str] = []
    for path in paths:
        if path == "@maven-graph":
            value = run("bash", str(repo / "tools/maven-input-revision.sh"), str(repo), cwd=repo)
            digest.update(f"maven-graph\0{value}\0".encode())
        elif path.startswith("@maven-production:"):
            module_path = path.removeprefix("@maven-production:")
            value = maven_production_fingerprint(repo, module_path)
            digest.update(f"maven-production\0{module_path}\0{value}\0".encode())
        else:
            ordinary.append(path)
    if ordinary:
        repo_key = str(repo)
        if repo_key not in _TRACKED_FILES:
            _TRACKED_FILES[repo_key] = sorted(
                entry
                for entry in subprocess.check_output(
                    ("git", "ls-files", "-z"), cwd=repo
                ).decode().split("\0")
                if entry
            )
        tracked = _TRACKED_FILES[repo_key]
        for path in ordinary:
            if not path or path.startswith(":"):
                raise SystemExit(f"release input must be an exact repository path: {path!r}")
            index = bisect.bisect_left(tracked, path)
            prefix = path.rstrip("/") + "/"
            prefix_index = bisect.bisect_left(tracked, prefix)
            exact_match = index < len(tracked) and tracked[index] == path
            directory_match = (
                prefix_index < len(tracked) and tracked[prefix_index].startswith(prefix)
            )
            if not exact_match and not directory_match:
                raise SystemExit(f"release input matches no tracked file: {path}")
        listing = run("git", "ls-files", "-s", "--", *ordinary, cwd=repo)
        digest.update(listing.encode())
    return digest.hexdigest()


def calculate_digests(repo: pathlib.Path, cfg: dict[str, Any]) -> dict[str, str]:
    units = cfg["buildUnits"]
    memo: dict[str, str] = {}

    def calculate(name: str, visiting: set[str]) -> str:
        if name in memo:
            return memo[name]
        if name in visiting:
            raise SystemExit(f"build dependency cycle at {name}")
        if name not in units:
            raise SystemExit(f"unknown build dependency {name}")
        unit = units[name]
        dependencies = unit.get("dependsOn", [])
        dependency_inputs = unit.get("dependencyInputs", {})
        unknown_inputs = set(dependency_inputs) - set(dependencies)
        if unknown_inputs:
            raise SystemExit(
                f"build unit {name} declares inputs for unknown dependencies: "
                + ", ".join(sorted(unknown_inputs))
            )

        def dependency_digest(dependency: str) -> str:
            full_digest = calculate(dependency, visiting | {name})
            if dependency in dependency_inputs:
                return git_input(repo, dependency_inputs[dependency])
            return full_digest

        payload = {
            "contractSchema": cfg["schemaVersion"],
            "definition": unit,
            "environment": {
                name: os.environ.get(name, "false")
                for name in unit.get("environmentInputs", [])
            },
            "source": git_input(repo, unit.get("inputs", [])),
            "dependencies": {
                dependency: dependency_digest(dependency)
                for dependency in dependencies
            },
        }
        memo[name] = hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        return memo[name]

    for unit_name in units:
        calculate(unit_name, set())
    return memo


def normalize_requested(cfg: dict[str, Any], requested: list[str]) -> set[str]:
    units = cfg["buildUnits"]
    aliases: dict[str, str] = {}
    for name, unit in units.items():
        aliases[name] = name
        aliases[unit["target"]] = name
    aliases.update(
        {
            "eip-odoo-openmrs": "eip-client",
            "eip-openmrs-senaite": "eip-client",
            "eip-openmrs-orthanc": "eip-client",
        }
    )
    result: set[str] = set()
    for value in requested:
        if value not in aliases:
            raise SystemExit(f"unknown local build target: {value}")
        result.add(aliases[value])
    return result


def command_plan(args: argparse.Namespace) -> None:
    repo = pathlib.Path(args.repo).resolve()
    state = pathlib.Path(args.state).resolve()
    cfg = contract(repo)
    digests = calculate_digests(repo, cfg)
    previous = active_manifest(state)
    previous_units = (previous or {}).get("buildUnits", {})
    requested = normalize_requested(cfg, args.requested)
    acceptance_value = os.environ.get("SRX_RELEASE_ACCEPTANCE_ELIGIBLE", "true")
    if acceptance_value not in {"true", "false"}:
        raise SystemExit("SRX_RELEASE_ACCEPTANCE_ELIGIBLE must be true or false")
    acceptance_eligible = acceptance_value == "true"
    development_mode = os.environ.get("SRX_RELEASE_DEVELOPMENT_MODE", "")
    if development_mode and acceptance_eligible:
        raise SystemExit("a development-mode release cannot be acceptance eligible")

    changed = {
        name
        for name, digest in digests.items()
        if previous_units.get(name, {}).get("inputDigest") != digest
    }
    selected = changed | requested
    # Full dependency digests select ordinary consumers. Consumers with an
    # explicit dependencyInputs boundary are selected only when the exact
    # artifact inputs they consume changed.
    while True:
        expanded = selected | {
            name
            for name, unit in cfg["buildUnits"].items()
            if (
                set(unit.get("dependsOn", []))
                - set(unit.get("dependencyInputs", {}))
            )
            & selected
        }
        if expanded == selected:
            break
        selected = expanded

    plan_units: dict[str, Any] = {}
    for name, unit in cfg["buildUnits"].items():
        action = "build" if name in selected else "reuse"
        dependencies_are_reused = all(dependency not in selected for dependency in unit.get("dependsOn", []))
        entry: dict[str, Any] = {
            "action": action,
            "executor": unit["executor"],
            "target": (
                unit.get("scopedTarget", unit["target"])
                if action == "build" and dependencies_are_reused
                else unit["target"]
            ),
            "inputDigest": digests[name],
        }
        if action == "reuse":
            previous_entry = previous_units.get(name)
            if not previous_entry:
                raise SystemExit(f"cannot reuse {name}: active manifest has no receipt")
            entry["fromRelease"] = previous["releaseId"]
            entry["imageId"] = previous_entry["imageId"]
            entry["originRevision"] = previous_entry["originRevision"]
        plan_units[name] = entry

    result = {
        "schemaVersion": 1,
        "releaseId": args.release,
        "sourceRevision": args.source,
        "createdAt": dt.datetime.now(dt.timezone.utc).isoformat(),
        "requested": sorted(requested),
        "changed": sorted(changed),
        "acceptanceEligible": acceptance_eligible,
        "developmentMode": development_mode or None,
        "buildUnits": plan_units,
    }
    atomic_json(pathlib.Path(args.output), result)
    print(" ".join(name for name, value in plan_units.items() if value["action"] == "build"))


def command_list_units(args: argparse.Namespace) -> None:
    plan = read_json(pathlib.Path(args.plan))
    for name, unit in plan["buildUnits"].items():
        if unit["action"] != args.action:
            continue
        values = [name, unit["target"]]
        if args.action == "reuse":
            values.extend([unit["imageId"], unit["fromRelease"]])
        print("|".join(values))


def command_input_digests(args: argparse.Namespace) -> None:
    """Print the canonical current build-unit input digests."""
    repo = pathlib.Path(args.repo).resolve()
    print(json.dumps(calculate_digests(repo, contract(repo)), indent=2, sort_keys=True))


def inspect_image(reference: str) -> tuple[str, str]:
    value = run(
        "docker",
        "image",
        "inspect",
        "--format",
        "{{.Id}}|{{index .Config.Labels \"org.opencontainers.image.revision\"}}",
        reference,
    )
    image_id, revision = value.split("|", 1)
    return image_id, revision


def tree_digest(root: pathlib.Path) -> str:
    """Hash one release tree including paths, kinds, modes and file bytes."""
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*"), key=lambda value: value.relative_to(root).as_posix()):
        relative = path.relative_to(root).as_posix()
        stat = path.lstat()
        mode = stat.st_mode & 0o7777
        if path.is_symlink():
            digest.update(f"L\0{relative}\0{mode:o}\0{os.readlink(path)}\0".encode())
        elif path.is_dir():
            digest.update(f"D\0{relative}\0{mode:o}\0".encode())
        elif path.is_file():
            digest.update(f"F\0{relative}\0{mode:o}\0{stat.st_size}\0".encode())
            with path.open("rb") as stream:
                for block in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(block)
            digest.update(b"\0")
        else:
            raise SystemExit(f"unsupported release-distro entry: {path}")
    return digest.hexdigest()


def path_digest(path: pathlib.Path) -> str:
    """Hash one mounted release input without retaining another cache copy."""
    if path.is_dir():
        return tree_digest(path)
    if path.is_file():
        digest = hashlib.sha256()
        stat = path.lstat()
        digest.update(f"F\0{stat.st_mode & 0o7777:o}\0{stat.st_size}\0".encode())
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        return digest.hexdigest()
    raise SystemExit(f"mounted release input is absent: {path}")


def service_fingerprints(
    manifest: dict[str, Any], compose_config: dict[str, Any]
) -> dict[str, str]:
    """Fingerprint effective service inputs while normalizing release aliases.

    Compose's rendered model is the native topology owner.  Local image tags
    are aliases that change on every release, so they are replaced by the
    immutable image ID.  Bind mounts from the activated distro are represented
    by their exact relative path and content digest.  No copied artifact or
    cache namespace is created.
    """
    services = compose_config.get("services")
    if not isinstance(services, dict) or not services:
        raise SystemExit("rendered Compose configuration has no services")
    runtime_distro = pathlib.Path(manifest["runtimeDistroPath"]).resolve()
    immutable_distro = pathlib.Path(manifest["distroPath"]).resolve()
    unit_ids = {
        f"srx-his/{name}": unit["imageId"]
        for name, unit in manifest["buildUnits"].items()
    }
    digest_cache: dict[pathlib.Path, str] = {}

    def mounted_digest(path: pathlib.Path, relative: str) -> str:
        if relative == "." and manifest.get("distroTreeSha256"):
            return str(manifest["distroTreeSha256"])
        resolved = path.resolve()
        if resolved not in digest_cache:
            digest_cache[resolved] = path_digest(resolved)
        return digest_cache[resolved]

    def normalize(value: Any, key: str = "") -> Any:
        if isinstance(value, dict):
            return {
                child_key: normalize(child_value, str(child_key))
                for child_key, child_value in sorted(value.items())
            }
        if isinstance(value, list):
            return [normalize(entry, key) for entry in value]
        if isinstance(value, str):
            if key == "image":
                repository = value.rsplit(":", 1)[0]
                if repository in unit_ids:
                    return f"{repository}@{unit_ids[repository]}"
            try:
                candidate = pathlib.Path(value).resolve()
                candidate.relative_to(runtime_distro)
            except (ValueError, OSError):
                return value
            relative = candidate.relative_to(runtime_distro).as_posix() or "."
            immutable_input = immutable_distro / relative
            digest_input = immutable_input if immutable_input.exists() else candidate
            return {
                "releaseInput": relative,
                "sha256": mounted_digest(digest_input, relative),
            }
        return value

    result: dict[str, str] = {}
    for name, definition in sorted(services.items()):
        runtime_definition = copy.deepcopy(definition)
        # Build context/Dockerfile metadata is already represented by the
        # immutable selected image ID and must never force runtime recreation.
        runtime_definition.pop("build", None)
        normalized = {
            "schemaVersion": 1,
            "service": name,
            "definition": normalize(runtime_definition),
        }
        result[name] = hashlib.sha256(
            json.dumps(normalized, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
    return result


def observed_services(container_ids: list[str]) -> dict[str, Any]:
    services: dict[str, Any] = {}
    for container_id in container_ids:
        detail = json.loads(run("docker", "inspect", container_id))[0]
        labels = detail.get("Config", {}).get("Labels") or {}
        service = labels.get("com.docker.compose.service")
        if not service:
            continue
        state_detail = detail["State"]
        services[service] = {
            "containerId": detail["Id"],
            "image": detail["Config"]["Image"],
            "imageId": detail["Image"],
            "status": state_detail["Status"],
            "health": (state_detail.get("Health") or {}).get("Status"),
            "exitCode": state_detail["ExitCode"],
            "restartCount": detail.get("RestartCount", 0),
        }
    return dict(sorted(services.items()))


def command_adopt(args: argparse.Namespace) -> None:
    """Copy one verified release receipt into another state root without building."""
    source_state = pathlib.Path(args.from_state).resolve()
    target_state = pathlib.Path(args.state).resolve()
    if source_state == target_state:
        raise SystemExit("release adoption requires distinct source and target state roots")

    source_release = source_state / "releases" / args.release
    source_manifest_path = source_release / "manifest.json"
    source_distro = source_release / "distro"
    if not source_manifest_path.is_file():
        raise SystemExit(f"source release manifest is absent: {source_manifest_path}")
    source_manifest_bytes = source_manifest_path.read_bytes()
    source_manifest = json.loads(source_manifest_bytes)
    if source_manifest.get("releaseId") != args.release:
        raise SystemExit("source release ID does not match its manifest")
    if source_manifest.get("status") not in {"candidate", "active", "superseded"}:
        raise SystemExit(f"source release {args.release} is not complete")
    if pathlib.Path(source_manifest.get("distroPath", "")).resolve() != source_distro.resolve():
        raise SystemExit("source manifest does not point to its immutable release distro")
    if not source_distro.is_dir():
        raise SystemExit(f"source release distro is absent: {source_distro}")

    source_units = source_manifest.get("buildUnits")
    if not isinstance(source_units, dict) or not source_units:
        raise SystemExit("source release manifest has no build-unit receipts")
    for name, unit in source_units.items():
        image_id, _ = inspect_image(unit["image"])
        if image_id != unit["imageId"]:
            raise SystemExit(
                f"source image drift for {name}: expected {unit['imageId']}, got {image_id}"
            )

    source_tree_sha256 = tree_digest(source_distro)
    source_manifest_sha256 = hashlib.sha256(source_manifest_bytes).hexdigest()
    releases = target_state / "releases"
    releases.mkdir(parents=True, exist_ok=True)
    target_release = releases / args.release
    if target_release.exists():
        raise SystemExit(f"target release already exists; adoption never overwrites: {target_release}")

    staging = pathlib.Path(tempfile.mkdtemp(prefix=f".{args.release}.adopt-", dir=releases))
    try:
        target_distro = staging / "distro"
        shutil.copytree(source_distro, target_distro, symlinks=True)
        copied_tree_sha256 = tree_digest(target_distro)
        if copied_tree_sha256 != source_tree_sha256:
            raise SystemExit(
                "adopted distro digest mismatch: "
                f"source={source_tree_sha256} copied={copied_tree_sha256}"
            )
        if tree_digest(source_distro) != source_tree_sha256:
            raise SystemExit("source release distro changed during adoption")

        adopted_at = dt.datetime.now(dt.timezone.utc).isoformat()
        target_manifest = copy.deepcopy(source_manifest)
        for key in ("activatedAt", "supersededAt", "supersededBy"):
            target_manifest.pop(key, None)
        # Adoption starts a distinct deployment lifecycle in the target state.
        # Keep the exact release bytes and source identity, but do not claim the
        # source deployment's readiness or failure history for the isolated
        # runtime.
        target_manifest.pop("lifecycle", None)
        target_manifest.pop("lifecycleHistory", None)
        target_manifest["status"] = "candidate"
        target_manifest["distroPath"] = str(target_release / "distro")
        target_manifest["adoption"] = {
            "adoptedAt": adopted_at,
            "sourceState": str(source_state),
            "sourceManifest": str(source_manifest_path),
            "sourceManifestSha256": source_manifest_sha256,
            "distroTreeSha256": source_tree_sha256,
        }
        atomic_json(staging / "manifest.json", target_manifest)
        atomic_json(
            staging / "adoption.json",
            {
                "schemaVersion": 1,
                "releaseId": args.release,
                "adoptedAt": adopted_at,
                "sourceState": str(source_state),
                "sourceManifest": str(source_manifest_path),
                "sourceManifestSha256": source_manifest_sha256,
                "distroTreeSha256": source_tree_sha256,
                "imageIds": {
                    name: unit["imageId"]
                    for name, unit in sorted(source_units.items())
                },
            },
        )
        os.rename(staging, target_release)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    print(f"adopted {args.release} from {source_state} into {target_state}")


def command_finalize(args: argparse.Namespace) -> None:
    repo = pathlib.Path(args.repo).resolve()
    state = pathlib.Path(args.state).resolve()
    cfg = contract(repo)
    plan = read_json(pathlib.Path(args.plan))
    previous = active_manifest(state)
    previous_units = (previous or {}).get("buildUnits", {})
    units: dict[str, Any] = {}
    for name, planned in plan["buildUnits"].items():
        reference = f"srx-his/{name}:{plan['releaseId']}"
        image_id, label_revision = inspect_image(reference)
        if planned["action"] == "reuse":
            expected = planned["imageId"]
            if image_id != expected:
                raise SystemExit(f"reused image drift for {name}: expected {expected}, got {image_id}")
            origin_revision = previous_units[name]["originRevision"]
            origin_release = previous_units[name].get("originRelease", previous["releaseId"])
        else:
            if label_revision != plan["sourceRevision"]:
                raise SystemExit(
                    f"built image label mismatch for {name}: expected {plan['sourceRevision']}, got {label_revision}"
                )
            origin_revision = plan["sourceRevision"]
            origin_release = plan["releaseId"]
        units[name] = {
            "image": reference,
            "imageId": image_id,
            "inputDigest": planned["inputDigest"],
            "originRevision": origin_revision,
            "originRelease": origin_release,
            "action": planned["action"],
        }

    manifest = {
        "schemaVersion": 1,
        "releaseId": plan["releaseId"],
        "sourceRevision": plan["sourceRevision"],
        "createdAt": plan["createdAt"],
        "completedAt": dt.datetime.now(dt.timezone.utc).isoformat(),
        "status": "candidate",
        "contract": "deploy/stack-contract.json",
        "topology": cfg["topology"],
        "distroPath": args.distro,
        "requested": plan["requested"],
        "changed": plan["changed"],
        "acceptanceEligible": plan.get("acceptanceEligible", True),
        "developmentMode": plan.get("developmentMode"),
        "buildUnits": units,
    }
    manifest_path = state / "releases" / plan["releaseId"] / "manifest.json"
    atomic_json(manifest_path, manifest)
    print(manifest_path)


def command_activate(args: argparse.Namespace) -> None:
    if os.environ.get("SRX_RELEASE_CONVERGENCE_INTERNAL") != "1":
        raise SystemExit(
            "direct release activation is prohibited; use build or deploy-release"
        )
    state = pathlib.Path(args.state).resolve()
    previous_live_path = state / "live-stack.json"
    previous_live = read_json(previous_live_path) if previous_live_path.exists() else None
    previous = active_manifest(state)
    manifest_path = state / "releases" / args.release / "manifest.json"
    if not manifest_path.exists():
        raise SystemExit(f"no completed manifest for {args.release}: {manifest_path}")
    manifest = read_json(manifest_path)
    if not manifest.get("distroTreeSha256"):
        manifest["distroTreeSha256"] = tree_digest(pathlib.Path(manifest["distroPath"]))
    if manifest.get("status") not in {"candidate", "active", "superseded"}:
        raise SystemExit(f"release {args.release} is not activatable")
    if (
        previous
        and source_has_clinical_request_boundary(str(previous["sourceRevision"]))
        and not source_has_clinical_request_boundary(str(manifest["sourceRevision"]))
    ):
        raise SystemExit(
            "clinical-request boundary forbids selection of a pre-D85 release"
        )
    if not pathlib.Path(manifest["distroPath"]).is_dir():
        raise SystemExit(f"release distro is absent: {manifest['distroPath']}")
    for name, unit in manifest["buildUnits"].items():
        image_id, _ = inspect_image(unit["image"])
        if image_id != unit["imageId"]:
            raise SystemExit(f"image drift for {name}: expected {unit['imageId']}, got {image_id}")

    # The release distro is immutable evidence. Ozone's env-substitution
    # service intentionally rewrites selected configuration files, so runtime
    # receives a release-scoped copy instead of mutating the captured build.
    runtime_parent = state / "runtime-distros"
    runtime_parent.mkdir(parents=True, exist_ok=True)
    runtime_distro = runtime_parent / args.release
    staging = runtime_parent / f".{args.release}.tmp"
    if staging.exists():
        shutil.rmtree(staging)
    shutil.copytree(pathlib.Path(manifest["distroPath"]), staging, symlinks=True)
    if runtime_distro.exists():
        shutil.rmtree(runtime_distro)
    os.replace(staging, runtime_distro)

    now = dt.datetime.now(dt.timezone.utc).isoformat()
    previous_runtime = None
    if (
        previous_live
        and previous
        and previous_live.get("activeRelease") == previous.get("releaseId")
    ):
        previous_runtime = {
            "releaseId": previous_live["activeRelease"],
            "runtimeDistroPath": previous_live.get("runtimeDistroPath"),
            "serviceFingerprints": previous_live.get("serviceFingerprints"),
            "services": previous_live.get("services"),
        }
    live = {
        "schemaVersion": 2,
        "activeRelease": args.release,
        "sourceRevision": manifest["sourceRevision"],
        "manifestPath": str(manifest_path),
        "runtimeDistroPath": str(runtime_distro),
        "activatedAt": now,
        "deploymentState": "selected",
        "observedAt": None,
        "contract": manifest["contract"],
        "topology": manifest["topology"],
        "previousRuntime": previous_runtime,
    }
    active_env = state / "active-release.env"
    active_env.parent.mkdir(parents=True, exist_ok=True)
    if active_env.exists():
        history = state / "history"
        history.mkdir(parents=True, exist_ok=True)
        stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        (history / f"active-{stamp}.env").write_bytes(active_env.read_bytes())
    fd, temporary = tempfile.mkstemp(prefix=".active-release.", dir=state)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(f"SRX_RELEASE_TAG={args.release}\n")
            stream.write(f"SRX_SOURCE_REVISION={manifest['sourceRevision']}\n")
            stream.write(f"DISTRO_PATH={runtime_distro}\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, active_env)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    atomic_json(state / "live-stack.json", live)
    if previous and previous.get("releaseId") != args.release:
        previous_path = state / "releases" / previous["releaseId"] / "manifest.json"
        previous["status"] = "superseded"
        previous["supersededAt"] = now
        previous["supersededBy"] = args.release
        atomic_json(previous_path, previous)
    manifest["status"] = "active"
    manifest["activatedAt"] = now
    atomic_json(manifest_path, manifest)
    print(f"activated {args.release}")


def command_deployment_plan(args: argparse.Namespace) -> None:
    """Select exact Compose recreation from the previous observed runtime."""
    state = pathlib.Path(args.state).resolve()
    live_path = state / "live-stack.json"
    if not live_path.exists():
        raise SystemExit(f"cannot plan deployment without {live_path}")
    live = read_json(live_path)
    manifest_path = pathlib.Path(live["manifestPath"])
    manifest = read_json(manifest_path)
    fingerprint_manifest = copy.deepcopy(manifest)
    fingerprint_manifest["runtimeDistroPath"] = live["runtimeDistroPath"]
    compose_config = read_json_input(args.compose_config)
    fingerprints = service_fingerprints(fingerprint_manifest, compose_config)
    previous = live.get("previousRuntime") or {}
    previous_fingerprints = previous.get("serviceFingerprints")
    previous_services = previous.get("services")
    current_services = observed_services(args.container) if args.container else {}

    mode = "selective"
    reason = "exact-fingerprints"
    if not isinstance(previous_fingerprints, dict) or not isinstance(previous_services, dict):
        mode = "full"
        reason = "legacy-or-unobserved-runtime"
    elif set(previous_fingerprints) != set(fingerprints):
        mode = "full"
        reason = "topology-changed"
    elif set(previous_services) != set(current_services) or any(
        current_services[name].get("containerId") != previous_services[name].get("containerId")
        for name in previous_services
    ):
        mode = "full"
        reason = "runtime-drift"

    if mode == "full":
        recreate = sorted(fingerprints)
        reuse: list[str] = []
    else:
        unusable = {
            name
            for name, service in current_services.items()
            if (
                not (
                    service.get("status") == "running"
                    and service.get("health") != "unhealthy"
                )
                and not (
                    compose_config["services"][name].get("restart") == "no"
                    and service.get("status") == "exited"
                    and service.get("exitCode") == 0
                )
            )
        }
        # A healthy container can still run an image from an older release when
        # an earlier deployment failed before recreating it. Its fingerprint is
        # unchanged and it is not unusable, so neither test above sees it and
        # the drift never self-heals. Compare the running image to the one this
        # release selects.
        stale_image = {
            name
            for name, service in current_services.items()
            if name in fingerprints
            and service.get("image")
            and compose_config["services"].get(name, {}).get("image")
            and service["image"] != compose_config["services"][name]["image"]
        }
        # Activation replaces the runtime tree even when the running release
        # is selected again. A reused container keeps its bind mount on the
        # deleted tree, so every service bound into it is recreated.
        runtime_tree = pathlib.Path(live["runtimeDistroPath"]).resolve()
        rebound = set()
        if previous.get("runtimeDistroPath") and (
            pathlib.Path(previous["runtimeDistroPath"]).resolve() == runtime_tree
        ):
            for name, definition in compose_config["services"].items():
                for volume in definition.get("volumes") or []:
                    if not isinstance(volume, dict) or volume.get("type") != "bind":
                        continue
                    source = pathlib.Path(str(volume.get("source", ""))).resolve()
                    if source == runtime_tree or runtime_tree in source.parents:
                        rebound.add(name)
        recreate = sorted(
            name
            for name, fingerprint in fingerprints.items()
            if previous_fingerprints.get(name) != fingerprint
            or name in unusable
            or name in stale_image
            or name in rebound
        )
        reuse = sorted(set(fingerprints) - set(recreate))
        if unusable:
            reason = "runtime-state"
        elif stale_image:
            reason = "image-drift"
        elif rebound:
            reason = "runtime-tree-replaced"
    plan = {
        "schemaVersion": 1,
        "releaseId": live["activeRelease"],
        "previousReleaseId": previous.get("releaseId"),
        "mode": mode,
        "reason": reason,
        "recreate": recreate,
        "reuse": reuse,
        "serviceFingerprints": fingerprints,
    }
    atomic_json(pathlib.Path(args.output), plan)
    live["deploymentPlan"] = {
        key: plan[key]
        for key in ("mode", "reason", "recreate", "reuse")
    }
    atomic_json(live_path, live)
    manifest["serviceFingerprints"] = fingerprints
    atomic_json(manifest_path, manifest)
    print(f"SRX_DEPLOYMENT_PLAN mode={mode} recreate={len(recreate)} reuse={len(reuse)} reason={reason}")


def command_status(args: argparse.Namespace) -> None:
    state = pathlib.Path(args.state).resolve()
    live_path = state / "live-stack.json"
    if not live_path.exists():
        raise SystemExit(f"no central live-stack receipt at {live_path}")
    live = read_json(live_path)
    manifest = read_json(pathlib.Path(live["manifestPath"]))
    result = {"liveStack": live, "release": manifest}
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
        return
    print(f"active release: {live['activeRelease']}")
    print(f"source revision: {live['sourceRevision']}")
    print(f"activated at: {live['activatedAt']}")
    print(f"manifest: {live['manifestPath']}")
    print(f"deployment state: {live.get('deploymentState', 'unknown')}")
    lifecycle = manifest.get("lifecycle") or {}
    if lifecycle:
        print(f"lifecycle status: {lifecycle.get('status', 'unknown')}")
        if lifecycle.get("gate"):
            print(f"lifecycle gate: {lifecycle['gate']}")
    if live.get("observedAt"):
        print(f"observed at: {live['observedAt']}")
        services = live.get("services", {})
        unstable = [
            name
            for name, service in services.items()
            if service["restartCount"] != 0
            or service["status"] not in {"running", "exited"}
            or (service["status"] == "running" and service.get("health") == "unhealthy")
            or (service["status"] == "exited" and service["exitCode"] != 0)
        ]
        print(f"observed services: {len(services)}")
        print(f"unstable services: {', '.join(unstable) or '(none)'}")
    built = [name for name, unit in manifest["buildUnits"].items() if unit["action"] == "build"]
    reused = [name for name, unit in manifest["buildUnits"].items() if unit["action"] == "reuse"]
    print(f"built units: {', '.join(built) or '(none)'}")
    print(f"reused units: {', '.join(reused) or '(none)'}")


def command_lifecycle(args: argparse.Namespace) -> None:
    """Atomically record the outcome of the existing release lifecycle."""
    state = pathlib.Path(args.state).resolve()
    manifest_path = state / "releases" / args.release / "manifest.json"
    if not manifest_path.exists():
        raise SystemExit(f"no completed manifest for {args.release}: {manifest_path}")
    manifest = read_json(manifest_path)
    if manifest.get("releaseId") != args.release:
        raise SystemExit("release ID does not match its manifest")

    release_status = manifest.get("status")
    if args.status == "build_only" and release_status != "candidate":
        raise SystemExit(
            f"lifecycle {args.status} requires an inert candidate, got {release_status}"
        )
    if args.status == "ready" and release_status != "active":
        raise SystemExit(
            f"lifecycle {args.status} requires an active release, got {release_status}"
        )

    now = dt.datetime.now(dt.timezone.utc).isoformat()
    event: dict[str, Any] = {"status": args.status, "recordedAt": now}
    if args.source_head:
        event["sourceHead"] = args.source_head
    if args.gate:
        event["gate"] = args.gate
    if args.exit_code is not None:
        event["exitCode"] = args.exit_code

    history = manifest.setdefault("lifecycleHistory", [])
    if not isinstance(history, list):
        raise SystemExit("release lifecycle history is malformed")
    history.append(copy.deepcopy(event))
    manifest["lifecycle"] = event
    atomic_json(manifest_path, manifest)
    print(f"lifecycle {args.release}: {args.status}")


def command_observe(args: argparse.Namespace) -> None:
    state = pathlib.Path(args.state).resolve()
    live_path = state / "live-stack.json"
    if not live_path.exists():
        raise SystemExit(f"cannot observe runtime without {live_path}")
    live = read_json(live_path)
    compose_config = read_json_input(args.compose_config) if args.compose_config else None
    services = observed_services(args.container)
    manifest = read_json(pathlib.Path(live["manifestPath"]))
    live["deploymentState"] = "observed"
    live["observedAt"] = dt.datetime.now(dt.timezone.utc).isoformat()
    live["services"] = dict(sorted(services.items()))
    if compose_config is not None:
        if not manifest.get("distroTreeSha256"):
            manifest["distroTreeSha256"] = tree_digest(pathlib.Path(manifest["distroPath"]))
        fingerprint_manifest = copy.deepcopy(manifest)
        fingerprint_manifest["runtimeDistroPath"] = live["runtimeDistroPath"]
        fingerprints = service_fingerprints(
            fingerprint_manifest, compose_config
        )
        live["serviceFingerprints"] = fingerprints
        manifest["serviceFingerprints"] = fingerprints
        atomic_json(pathlib.Path(live["manifestPath"]), manifest)
    atomic_json(live_path, live)
    print(f"observed {len(services)} compose services")

    # Staleness must be loud, not something you find by checking the website.
    # Runtime commands always read the active release selected by either the
    # default build lifecycle or an explicit activation. This observation is
    # the final guard against a mismatched active image namespace.
    repo = pathlib.Path(args.repo).resolve()
    head = run("git", "rev-parse", "HEAD", cwd=repo)
    active_release = live["activeRelease"]
    active_source = live["sourceRevision"]
    expected_local_images = {
        unit["image"].rsplit(":", 1)[0]: unit["imageId"]
        for unit in manifest["buildUnits"].values()
        if unit["image"].startswith("srx-his/")
    }
    drifted = sorted(
        name
        for name, service in services.items()
        if service["image"].startswith("srx-his/")
        and expected_local_images.get(service["image"].rsplit(":", 1)[0])
        != service["imageId"]
    )
    if drifted:
        print(
            f"DRIFT: running an image outside active release {active_release}: "
            + ", ".join(drifted),
            file=sys.stderr,
        )
        if args.fail_on_drift:
            raise SystemExit(1)
    elif head != active_source:
        print(
            f"STALE: active release {active_release} is source {active_source}, but repo "
            f"HEAD is {head} - run build or deploy-release before trusting this deploy",
            file=sys.stderr,
        )
    else:
        print(f"RELEASE OK: running stack matches {head} (activated {active_release})")


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser()
    subparsers = result.add_subparsers(dest="command", required=True)
    plan = subparsers.add_parser("plan")
    plan.add_argument("--repo", required=True)
    plan.add_argument("--state", required=True)
    plan.add_argument("--release", required=True)
    plan.add_argument("--source", required=True)
    plan.add_argument("--output", required=True)
    plan.add_argument("requested", nargs="*")
    plan.set_defaults(function=command_plan)
    list_units = subparsers.add_parser("list-units")
    list_units.add_argument("--plan", required=True)
    list_units.add_argument("--action", choices=("build", "reuse"), required=True)
    list_units.set_defaults(function=command_list_units)
    digests = subparsers.add_parser("input-digests")
    digests.add_argument("--repo", required=True)
    digests.set_defaults(function=command_input_digests)
    finalize = subparsers.add_parser("finalize")
    finalize.add_argument("--repo", required=True)
    finalize.add_argument("--state", required=True)
    finalize.add_argument("--plan", required=True)
    finalize.add_argument("--distro", required=True)
    finalize.set_defaults(function=command_finalize)
    activate = subparsers.add_parser("activate")
    activate.add_argument("--state", required=True)
    activate.add_argument("release")
    activate.set_defaults(function=command_activate)
    deployment_plan = subparsers.add_parser("deployment-plan")
    deployment_plan.add_argument("--state", required=True)
    deployment_plan.add_argument("--compose-config", required=True)
    deployment_plan.add_argument("--output", required=True)
    deployment_plan.add_argument("container", nargs="*")
    deployment_plan.set_defaults(function=command_deployment_plan)
    adopt = subparsers.add_parser("adopt")
    adopt.add_argument("--from-state", required=True)
    adopt.add_argument("--state", required=True)
    adopt.add_argument("release")
    adopt.set_defaults(function=command_adopt)
    status = subparsers.add_parser("status")
    status.add_argument("--state", required=True)
    status.add_argument("--json", action="store_true")
    status.set_defaults(function=command_status)
    lifecycle = subparsers.add_parser("lifecycle")
    lifecycle.add_argument("--state", required=True)
    lifecycle.add_argument("--status", choices=LIFECYCLE_STATUSES, required=True)
    lifecycle.add_argument("--source-head")
    lifecycle.add_argument("--gate")
    lifecycle.add_argument("--exit-code", type=int)
    lifecycle.add_argument("release")
    lifecycle.set_defaults(function=command_lifecycle)
    observe = subparsers.add_parser("observe")
    observe.add_argument("--state", required=True)
    observe.add_argument("--repo", required=True)
    observe.add_argument("--fail-on-drift", action="store_true")
    observe.add_argument("--compose-config")
    observe.add_argument("container", nargs="+")
    observe.set_defaults(function=command_observe)
    return result


def main() -> None:
    args = parser().parse_args()
    args.function(args)


if __name__ == "__main__":
    main()
