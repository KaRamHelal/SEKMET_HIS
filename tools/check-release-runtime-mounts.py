#!/usr/bin/env python3
"""Fail when an activatable runtime reads source from the moving VPS checkout."""

from __future__ import annotations

import argparse
import json
import pathlib
import sys
from typing import Any


def validate(config: dict[str, Any], repo: pathlib.Path, runtime_distro: pathlib.Path) -> list[str]:
    errors: list[str] = []
    repo = repo.resolve()
    runtime_distro = runtime_distro.resolve()
    tls = (repo / "deploy/tls").resolve()
    allowed_host_inputs = {
        pathlib.Path(value).resolve()
        for value in (
            "/var/lib/docker/containers",
            "/var/log",
            "/etc/machine-id",
            "/var/run/docker.sock",
        )
    }

    for service_name, service in sorted((config.get("services") or {}).items()):
        image = str(service.get("image") or "")
        if image and not image.startswith("srx-his/") and "@sha256:" not in image:
            errors.append(f"{service_name}: upstream image is not digest-pinned: {image}")

        for mount in service.get("volumes") or []:
            if isinstance(mount, str):
                parts = mount.split(":")
                source = parts[0]
                target = parts[1] if len(parts) > 1 else ""
                read_only = "ro" in parts[2:]
                mount_type = "bind" if source.startswith("/") else "volume"
            else:
                source = str(mount.get("source") or "")
                target = str(mount.get("target") or "")
                read_only = bool(mount.get("read_only", False))
                mount_type = str(mount.get("type") or "volume")
            if mount_type != "bind" or not source:
                continue
            source_path = pathlib.Path(source).resolve()
            donor_source = source_path.as_posix()
            if (
                "/source-material/bahmni" in donor_source
                or "/configs/bahmniemr" in donor_source
                or "/data/mysql/eip-bahmni" in donor_source
            ):
                errors.append(f"{service_name}: reference-only Bahmni donor bind: {source_path}")
            in_repo = source_path == repo or repo in source_path.parents
            in_tls = source_path == tls or tls in source_path.parents
            in_runtime = source_path == runtime_distro or runtime_distro in source_path.parents
            if in_repo and not in_tls:
                errors.append(f"{service_name}: moving primary-worktree bind: {source_path}")
            if in_tls and not read_only:
                errors.append(f"{service_name}: external TLS bind must be read-only: {source_path}")
            if not in_repo and not in_runtime and source_path not in allowed_host_inputs:
                errors.append(f"{service_name}: unowned host bind: {source_path}")
            if source_path in allowed_host_inputs and not read_only:
                errors.append(f"{service_name}: host telemetry bind must be read-only: {source_path}")
            if (
                service_name == "frontend"
                and target == "/usr/share/nginx/html/configs"
                and read_only
            ):
                errors.append(
                    "frontend: release runtime configuration must be writable for startup substitution"
                )
    return errors


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True)
    parser.add_argument("--runtime-distro", required=True)
    parser.add_argument("--compose-json", required=True)
    args = parser.parse_args()
    with pathlib.Path(args.compose_json).open(encoding="utf-8") as stream:
        config = json.load(stream)
    errors = validate(config, pathlib.Path(args.repo), pathlib.Path(args.runtime_distro))
    if errors:
        for error in errors:
            print(f"RELEASE_RUNTIME_MOUNT_FAIL: {error}", file=sys.stderr)
        raise SystemExit(1)
    print("RELEASE_RUNTIME_MOUNTS=PASS")


if __name__ == "__main__":
    main()
