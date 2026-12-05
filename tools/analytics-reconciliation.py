#!/usr/bin/env python3
"""Compute and manage secret-safe Analytics one-shot receipts."""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import pathlib
import secrets
import stat
import tempfile


SERVICES = {
    "analytics-migration": {
        "unit": None,
        "paths": ("configs/analytics/liquibase/analytics",),
    },
    "kafka-setup": {
        "unit": None,
        "paths": ("srx-runtime/deploy/kafka-topic-reconcile.sh",),
    },
    "analytics-connect-setup": {"unit": "analytics-connect-setup", "paths": ()},
    "superset-init": {
        "unit": "superset",
        "paths": ("configs/superset/assets",),
    },
}


def strict_posix_modes() -> bool:
    return os.name == "posix"

ENVIRONMENT_KEYS = (
    "ANALYTICS_CREATE_TOPICS",
    "ENABLE_ORTHANC",
    "ENABLE_SSO",
)


def _add_path(payload: bytearray, root: pathlib.Path, relative: str) -> None:
    target = root / relative
    if not target.exists():
        raise SystemExit(f"missing Analytics reconciliation input: {target}")
    paths = [target] if target.is_file() else sorted(path for path in target.rglob("*") if path.is_file())
    for path in paths:
        name = path.relative_to(root).as_posix().encode()
        payload.extend(b"\0path\0" + name + b"\0" + path.read_bytes())


def ensure_key(state: pathlib.Path) -> pathlib.Path:
    state.mkdir(parents=True, exist_ok=True)
    key = state / "receipt.key"
    if not key.exists():
        try:
            descriptor = os.open(key, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            pass
        else:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(secrets.token_bytes(32))
                stream.flush()
                os.fsync(stream.fileno())
    if strict_posix_modes():
        key.chmod(0o600)
    return key


def compute_digest(
    service: str,
    repo: pathlib.Path,
    state: pathlib.Path,
    distro: pathlib.Path,
    environment: pathlib.Path,
) -> str:
    if service not in SERVICES:
        raise SystemExit(f"unknown Analytics one-shot: {service}")
    if not environment.is_file():
        raise SystemExit(f"missing OpenBao materialization: {environment}")
    live_path = state / "live-stack.json"
    if not live_path.is_file():
        raise SystemExit(f"missing active release receipt: {live_path}")
    live = json.loads(live_path.read_text(encoding="utf-8"))
    manifest = json.loads(pathlib.Path(live["manifestPath"]).read_text(encoding="utf-8"))

    payload = bytearray(f"srx-his.analytics.one-shot.v1\0{service}".encode())
    payload.extend(b"\0source\0" + str(live["sourceRevision"]).encode())
    payload.extend(b"\0release\0" + str(live["activeRelease"]).encode())
    payload.extend(b"\0openbao-materialization\0" + environment.read_bytes())
    _add_path(payload, repo, "deploy/compose/docker-compose-analytics.yml")
    _add_path(payload, distro, "srx-runtime/deploy/analytics-one-shot-reconcile.sh")
    for relative in SERVICES[service]["paths"]:
        _add_path(payload, distro, relative)

    unit = SERVICES[service]["unit"]
    if unit:
        try:
            image_id = manifest["buildUnits"][unit]["imageId"]
        except KeyError as error:
            raise SystemExit(f"active release lacks image ID for {unit}") from error
        payload.extend(b"\0image-id\0" + str(image_id).encode())

    for key in ENVIRONMENT_KEYS:
        payload.extend(b"\0env\0" + key.encode() + b"\0" + os.environ.get(key, "").encode())
    return hmac.new(ensure_key(state).read_bytes(), payload, hashlib.sha256).hexdigest()


def receipt_path(state: pathlib.Path, service: str) -> pathlib.Path:
    if service not in SERVICES:
        raise SystemExit(f"unknown Analytics one-shot: {service}")
    return state / "reconciliation" / "analytics" / f"{service}.hmac"


def receipt_matches(state: pathlib.Path, service: str, digest: str) -> bool:
    receipt = receipt_path(state, service)
    if not receipt.is_file() or (
        strict_posix_modes() and stat.S_IMODE(receipt.stat().st_mode) != 0o600
    ):
        return False
    return hmac.compare_digest(receipt.read_text(encoding="ascii").strip(), digest)


def invalidate_receipt(state: pathlib.Path, service: str) -> None:
    receipt_path(state, service).unlink(missing_ok=True)


def record_receipt(state: pathlib.Path, service: str, digest: str) -> None:
    if len(digest) != 64 or any(character not in "0123456789abcdef" for character in digest):
        raise SystemExit("receipt digest must be 64 lowercase hexadecimal characters")
    receipt = receipt_path(state, service)
    receipt.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    receipt.parent.chmod(0o700)
    descriptor, temporary = tempfile.mkstemp(prefix=f".{service}.", dir=receipt.parent)
    try:
        if strict_posix_modes():
            os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "w", encoding="ascii") as stream:
            descriptor = -1
            stream.write(digest + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, receipt)
        if strict_posix_modes():
            receipt.chmod(0o600)
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        if os.path.exists(temporary):
            os.unlink(temporary)


def main() -> int:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--state", required=True, type=pathlib.Path)
    common.add_argument("--service", required=True, choices=tuple(SERVICES))

    digest_parser = subparsers.add_parser("digest", parents=[common])
    digest_parser.add_argument("--repo", required=True, type=pathlib.Path)
    digest_parser.add_argument("--distro", required=True, type=pathlib.Path)
    digest_parser.add_argument("--environment", required=True, type=pathlib.Path)
    for command in ("status", "invalidate", "record"):
        command_parser = subparsers.add_parser(command, parents=[common])
        if command in {"status", "record"}:
            command_parser.add_argument("--digest", required=True)
    args = parser.parse_args()

    if args.command == "digest":
        print(compute_digest(args.service, args.repo, args.state, args.distro, args.environment))
    elif args.command == "status":
        print("hit" if receipt_matches(args.state, args.service, args.digest) else "miss")
    elif args.command == "invalidate":
        invalidate_receipt(args.state, args.service)
    elif args.command == "record":
        record_receipt(args.state, args.service, args.digest)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
