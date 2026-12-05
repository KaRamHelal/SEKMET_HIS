#!/usr/bin/env python3
"""Canonical OpenBao lifecycle for SRX-HIS deployment configuration."""

from __future__ import annotations

import argparse
import datetime
import getpass
import hashlib
import json
import os
from pathlib import Path
import secrets
import stat
import string
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid


ROOT = Path(__file__).resolve().parent.parent
CONTRACT_PATH = ROOT / "contracts/deployment-secrets.yaml"
DEFAULT_ADDR = "http://127.0.0.1:8200"
DEFAULT_ENV = Path("/run/srx-his/secrets/application.env")
DEFAULT_ROLE_ID = Path(
    os.environ["SRX_SECRETS_STATE_ROOT"] + "/openbao-role-id"
    if os.environ.get("SRX_SECRETS_STATE_ROOT")
    else "/opt/srx-his-secrets-state/openbao-role-id"
)
DEFAULT_SECRET_ID = Path(
    os.environ["SRX_SECRETS_STATE_ROOT"] + "/openbao-approle-secret-id"
    if os.environ.get("SRX_SECRETS_STATE_ROOT")
    else "/opt/srx-his-secrets-state/openbao-approle-secret-id"
)


def strict_posix_custody() -> bool:
    return os.name == "posix" and hasattr(os, "geteuid")
# HIS-0020 D216: the captured setup state and its digest manifest.
SETUP_FILES = (
    "openbao-data.tar.gz",
    "openbao-audit.tar.gz",
    "openbao-static-seal.key",
    "openbao-role-id",
    "openbao-approle-secret-id",
)
DEFAULT_SETUP_MANIFEST = ROOT / "deploy/secrets/setup-state/manifest.json"
RAFT_NODE_ID = "srx-his-secrets-1"
ROLE = "srx-his-deployer"
POLICY = "srx-his-deployer"
RETIRED_KEYS = frozenset(
    {
        "EIP_DB_PASSWORD_ERPNEXT",
        "ERPNEXT_PASSWORD",
        "OPENELIS_CLIENT_SECRET",
        "OPENELIS_DB_ADMIN_PASSWORD",
        "OPENELIS_DB_PASSWORD",
        "OPENELIS_DEFAULT_PASSWORD",
        "OPENELIS_FHIR_SERVER_PASSWORD",
        "OPENELIS_KEYS",
        "SSL_KEYSTORE_PASSWORD",
        "SSL_TRUSTSTORE_PASSWORD",
    }
)


class BaoError(RuntimeError):
    pass


class Bao:
    def __init__(self, address: str, token: str | None = None):
        self.address = address.rstrip("/")
        self.token = token

    def request(self, method: str, path: str, body: object | None = None) -> dict:
        payload = None if body is None else json.dumps(body).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["X-Vault-Token"] = self.token
        request = urllib.request.Request(
            f"{self.address}/v1/{path.lstrip('/')}",
            data=payload,
            headers=headers,
            method=method,
        )
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                raw = response.read()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as error:
            raw = error.read().decode("utf-8", errors="replace")
            try:
                detail = "; ".join(json.loads(raw).get("errors", []))
            except json.JSONDecodeError:
                detail = raw
            raise BaoError(f"OpenBao {method} {path}: HTTP {error.code}: {detail}") from error
        except urllib.error.URLError as error:
            raise BaoError(f"OpenBao unavailable at {self.address}: {error.reason}") from error
        except OSError as error:
            raise BaoError(f"OpenBao connection failed at {self.address}: {error}") from error


def contract() -> dict:
    try:
        value = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise BaoError(f"invalid deployment secret contract: {error}") from error
    required = {"generated", "external", "mount", "currentPath", "stagedPath"}
    missing = required - value.keys()
    if missing:
        raise BaoError(f"deployment secret contract missing: {', '.join(sorted(missing))}")
    overlap = set(value["generated"]) & set(value["external"])
    if overlap:
        raise BaoError(f"contract keys have two owners: {', '.join(sorted(overlap))}")
    retired_overlap = RETIRED_KEYS & (set(value["generated"]) | set(value["external"]))
    if retired_overlap:
        raise BaoError(
            "retired deployment secret keys became active: "
            + ", ".join(sorted(retired_overlap))
        )
    return value


def health(bao: Bao) -> dict:
    try:
        return bao.request("GET", "sys/health")
    except BaoError as error:
        # Sealed and uninitialized health responses are non-2xx but still JSON.
        request = urllib.request.Request(f"{bao.address}/v1/sys/health")
        try:
            urllib.request.urlopen(request, timeout=10)
        except urllib.error.HTTPError as response:
            raw = response.read()
            if raw:
                return json.loads(raw)
        except (urllib.error.URLError, TimeoutError, OSError) as fallback_error:
            # A newly started listener can accept the socket and reset it before
            # its health handler is ready. Keep that state inside the bounded
            # first-start retry instead of leaking a raw socket exception.
            raise error from fallback_error
        raise error


def wait_for_health(bao: Bao, timeout: int = 60) -> dict:
    deadline = time.monotonic() + timeout
    last_error: BaoError | None = None
    while time.monotonic() < deadline:
        try:
            return health(bao)
        except BaoError as error:
            last_error = error
            time.sleep(1)
    raise BaoError(f"OpenBao did not become ready in {timeout}s: {last_error}")


def seal_status(bao: Bao) -> dict:
    return bao.request("GET", "sys/seal-status")


def wait_for_static_unseal(bao: Bao, timeout: int = 60) -> dict:
    deadline = time.monotonic() + timeout
    last_error: BaoError | None = None
    last_value: dict | None = None
    while time.monotonic() < deadline:
        try:
            last_value = seal_status(bao)
            if (
                last_value.get("initialized")
                and not last_value.get("sealed", True)
                and last_value.get("type") == "static"
            ):
                return last_value
        except BaoError as error:
            last_error = error
        time.sleep(1)
    if last_value is not None:
        raise BaoError(
            "OpenBao static auto-unseal did not complete in "
            f"{timeout}s: initialized={last_value.get('initialized', False)} "
            f"sealed={last_value.get('sealed', True)} type={last_value.get('type')}"
        )
    raise BaoError(f"OpenBao did not become ready in {timeout}s: {last_error}")


def prompt(label: str) -> str:
    value = getpass.getpass(f"{label}: ").strip()
    if not value:
        raise BaoError(f"{label} must not be empty")
    return value


def read_custody(path: Path, label: str) -> str:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as error:
        raise BaoError(f"{label} custody is unavailable: {path}: {error}") from error
    try:
        metadata = os.fstat(descriptor)
        if not stat.S_ISREG(metadata.st_mode):
            raise BaoError(f"{label} custody is not a regular file: {path}")
        if strict_posix_custody():
            if metadata.st_uid != os.geteuid():
                raise BaoError(f"{label} custody is not owned by the current service user: {path}")
            if stat.S_IMODE(metadata.st_mode) != 0o400:
                raise BaoError(f"{label} custody must be mode 0400: {path}")
        with os.fdopen(descriptor, "r", encoding="utf-8") as stream:
            descriptor = -1
            value = stream.read().strip()
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    if not value:
        raise BaoError(f"{label} custody must not be empty: {path}")
    return value


def atomic_custody(path: Path, value: str) -> None:
    if not value:
        raise BaoError(f"custody value must not be empty: {path}")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    handle, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        if strict_posix_custody():
            os.fchmod(handle, stat.S_IRUSR)
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            handle = -1
            stream.write(value + "\n")
        os.replace(temporary, path)
    finally:
        if handle >= 0:
            os.close(handle)
        if os.path.exists(temporary):
            os.unlink(temporary)


def env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if "=" not in stripped:
            raise BaoError(f"{path}:{number}: expected KEY=value")
        key, value = stripped.split("=", 1)
        if key in values:
            raise BaoError(f"{path}:{number}: duplicate key {key}")
        values[key] = value
    return values


def generate(metadata: dict) -> str:
    profile = metadata.get("developmentProfile")
    if profile:
        command = (
            f'source "{ROOT}/tools/sekmet-access-profiles.sh"; '
            'sekmet_profile_username "$1"'
        )
        try:
            username = subprocess.check_output(
                ["bash", "-c", command, "srx-openbao-profile", profile],
                text=True,
            ).strip()
        except subprocess.CalledProcessError as error:
            raise BaoError(f"invalid managed development profile: {profile}") from error
        if not username:
            raise BaoError(f"managed development profile has no username: {profile}")
        return username
    if metadata["kind"] == "identifier":
        return str(uuid.uuid4())
    length = int(metadata.get("length", 40))
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


def document_from_legacy(spec: dict, legacy: dict[str, str]) -> dict[str, str]:
    result: dict[str, str] = {}
    for key, metadata in spec["generated"].items():
        result[key] = legacy.get(key) or generate(metadata)
    for key in spec["external"]:
        result[key] = legacy.get(key, "")
    return result


def validate_document(spec: dict, values: dict[str, str]) -> None:
    expected = set(spec["generated"]) | set(spec["external"])
    actual = set(values)
    missing = expected - actual
    extra = actual - expected
    if missing or extra:
        raise BaoError(
            "secret document contract mismatch; "
            f"missing={','.join(sorted(missing)) or '-'} "
            f"extra={','.join(sorted(extra)) or '-'}"
        )
    empty_generated = [key for key in spec["generated"] if not values[key]]
    if empty_generated:
        raise BaoError(f"generated values are empty: {', '.join(empty_generated)}")


def extend_generated_document(
    spec: dict, values: dict[str, str], *, converge_demo: bool = True
) -> tuple[dict[str, str], list[str], list[str], list[str]]:
    generated = set(spec["generated"])
    external = set(spec["external"])
    actual = set(values)
    extra = actual - generated - external
    unknown_extra = extra - RETIRED_KEYS
    retired = sorted(extra & RETIRED_KEYS)
    missing_external = external - actual
    if unknown_extra or missing_external:
        raise BaoError(
            "secret document cannot be extended; "
            f"missing_external={','.join(sorted(missing_external)) or '-'} "
            f"extra={','.join(sorted(unknown_extra)) or '-'}"
        )
    empty_existing = sorted(key for key in generated & actual if not values[key])
    if empty_existing:
        raise BaoError(
            f"existing generated values are empty: {', '.join(empty_existing)}"
        )
    updated = {key: value for key, value in values.items() if key not in RETIRED_KEYS}
    added = sorted(generated - actual)
    for key in added:
        updated[key] = generate(spec["generated"][key])
    converged: list[str] = []
    if converge_demo:
        for key, metadata in spec["generated"].items():
            if not metadata.get("developmentProfile"):
                continue
            expected = generate(metadata)
            if updated.get(key) != expected:
                updated[key] = expected
                converged.append(key)
    validate_document(spec, updated)
    return updated, added, sorted(converged), retired


def kv_api(spec: dict, path: str) -> str:
    return f'{spec["mount"]}/data/{path}'


def read_kv_raw(bao: Bao, spec: dict, path: str) -> tuple[dict[str, str], int]:
    response = bao.request("GET", kv_api(spec, path))
    data = response["data"]
    return data["data"], int(data["metadata"]["version"])


def read_kv(bao: Bao, spec: dict, path: str) -> tuple[dict[str, str], int]:
    values, version = read_kv_raw(bao, spec, path)
    validate_document(spec, values)
    return values, version


def write_kv(bao: Bao, spec: dict, path: str, values: dict[str, str], cas: int) -> int:
    validate_document(spec, values)
    response = bao.request(
        "POST", kv_api(spec, path), {"options": {"cas": cas}, "data": values}
    )
    return int(response["data"]["version"])


def authenticate(address: str, role_id_path: Path, secret_id_path: Path) -> Bao:
    if not role_id_path.is_file():
        raise BaoError(f"OpenBao role ID is absent: {role_id_path}; import legacy first")
    role_id = role_id_path.read_text(encoding="utf-8").strip()
    secret_id = read_custody(secret_id_path, "OpenBao AppRole secret ID")
    anonymous = Bao(address)
    response = anonymous.request(
        "POST", "auth/approle/login", {"role_id": role_id, "secret_id": secret_id}
    )
    return Bao(address, response["auth"]["client_token"])


def atomic_env(path: Path, values: dict[str, str]) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    handle, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        if strict_posix_custody():
            os.fchmod(handle, stat.S_IRUSR | stat.S_IWUSR)
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            handle = -1
            stream.write("# transient materialization from OpenBao; do not copy\n")
            for key in sorted(values):
                stream.write(f"{key}={values[key]}\n")
        os.replace(temporary, path)
    finally:
        if handle >= 0:
            os.close(handle)
        if os.path.exists(temporary):
            os.unlink(temporary)


def canonical_digest(values: dict[str, str]) -> str:
    payload = "".join(f"{key}={values[key]}\n" for key in sorted(values))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_setup_manifest(path: Path) -> dict:
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise BaoError(f"OpenBao setup-state manifest is unreadable: {path}: {error}") from error
    required = {"documentSha256", "documentVersion", "documentKeys", "files", "sealType", "raftNodeId"}
    missing = required - manifest.keys()
    if missing or set(manifest["files"]) != set(SETUP_FILES):
        raise BaoError(f"OpenBao setup-state manifest is incomplete: {path}")
    return manifest


def verify_setup_files(directory: Path, manifest: dict) -> None:
    for name in SETUP_FILES:
        path = directory / name
        if not path.is_file():
            raise BaoError(f"OpenBao setup-state file is absent: {path}")
        if file_sha256(path) != manifest["files"][name]:
            raise BaoError(f"OpenBao setup-state file does not match its manifest: {name}")


def cmd_document_digest(args: argparse.Namespace) -> None:
    spec = contract()
    bao = authenticate(args.address, Path(args.role_id_file), Path(args.secret_id_file))
    values, version = read_kv(bao, spec, spec["currentPath"])
    print(json.dumps(
        {"version": version, "keys": len(values), "sha256": canonical_digest(values)},
        sort_keys=True,
    ))


def cmd_capture_manifest(args: argparse.Namespace) -> None:
    spec = contract()
    directory = Path(args.dir)
    document = json.loads(Path(args.document).read_text(encoding="utf-8"))
    seal = seal_status(Bao(args.address))
    manifest = {
        "schemaVersion": 1,
        "capturedAt": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "sourceRevision": args.source,
        "openbaoVersion": seal.get("version"),
        "sealType": seal.get("type"),
        "raftNodeId": RAFT_NODE_ID,
        "documentPath": f'{spec["mount"]}/{spec["currentPath"]}',
        "documentVersion": int(document["version"]),
        "documentKeys": int(document["keys"]),
        "documentSha256": document["sha256"],
        "files": {name: file_sha256(directory / name) for name in SETUP_FILES},
    }
    (directory / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(
        f"OPENBAO_SETUP_CAPTURE_MANIFEST=PASS version={manifest['documentVersion']} "
        f"keys={manifest['documentKeys']} sha256={manifest['documentSha256']}"
    )


def cmd_verify_setup_files(args: argparse.Namespace) -> None:
    manifest_path = Path(args.manifest)
    verify_setup_files(manifest_path.parent, load_setup_manifest(manifest_path))
    print(f"OPENBAO_SETUP_FILES=PASS files={len(SETUP_FILES)}")


def cmd_verify_setup_state(args: argparse.Namespace) -> None:
    """Prove the running OpenBao is exactly the tracked setup state (D216)."""
    manifest = load_setup_manifest(Path(args.manifest))
    spec = contract()
    wait_for_static_unseal(Bao(args.address), args.timeout)
    bao = authenticate(args.address, Path(args.role_id_file), Path(args.secret_id_file))
    values, version = read_kv_raw(bao, spec, spec["currentPath"])
    drift = (
        "OpenBao setup state drift: {}; update only through extend-generated "
        "and capture-setup-state to an offline directory outside the repository"
    )
    try:
        validate_document(spec, values)
    except BaoError as error:
        raise BaoError(drift.format(error)) from error
    digest = canonical_digest(values)
    if version != manifest["documentVersion"] or digest != manifest["documentSha256"]:
        raise BaoError(drift.format(
            f"document version {version} sha256 {digest} expected version "
            f"{manifest['documentVersion']} sha256 {manifest['documentSha256']}"
        ))
    atomic_env(Path(args.output or spec["materialization"]), values)
    print(f"OPENBAO_SETUP_STATE=MATCH version={version} keys={len(values)} sha256={digest}")


def cmd_status(args: argparse.Namespace) -> None:
    bao = Bao(args.address)
    health_value = health(bao)
    seal_value = seal_status(bao)
    print(json.dumps({
        "initialized": seal_value.get("initialized", False),
        "sealed": seal_value.get("sealed", True),
        "seal_type": seal_value.get("type"),
        "migration": seal_value.get("migration", False),
        "standby": health_value.get("standby", False),
        "version": seal_value.get("version"),
    }, sort_keys=True))


def cmd_init(args: argparse.Namespace) -> None:
    if args.confirm != "INITIALIZE-SRX-HIS-OPENBAO":
        raise BaoError("exact confirmation INITIALIZE-SRX-HIS-OPENBAO is required")
    bao = Bao(args.address)
    if wait_for_health(bao).get("initialized"):
        raise BaoError("OpenBao is already initialized")
    response = bao.request(
        "POST", "sys/init", {"recovery_shares": 1, "recovery_threshold": 1}
    )
    print("OPENBAO_INITIALIZED=PASS seal=static recovery_shares=1 recovery_threshold=1")
    print("Store the recovery key and initial root token off the VPS now; they will not be printed again.")
    print(f'RECOVERY_KEY={response["recovery_keys_base64"][0]}')
    print(f'INITIAL_ROOT_TOKEN={response["root_token"]}')


def cmd_wait_unsealed(args: argparse.Namespace) -> None:
    bao = Bao(args.address)
    wait_for_static_unseal(bao, args.timeout)
    print("OPENBAO_AUTO_UNSEAL=PASS seal=static sealed=false")


def cmd_store_approle_custody(args: argparse.Namespace) -> None:
    secret_id = os.environ.get("SRX_OPENBAO_SECRET_ID") or prompt(
        "OpenBao AppRole secret ID"
    )
    if not Path(args.role_id_file).is_file():
        raise BaoError(f"OpenBao role ID is absent: {args.role_id_file}")
    role_id = Path(args.role_id_file).read_text(encoding="utf-8").strip()
    login = Bao(args.address).request(
        "POST", "auth/approle/login", {"role_id": role_id, "secret_id": secret_id}
    )
    Bao(args.address, login["auth"]["client_token"]).request(
        "POST", "auth/token/revoke-self"
    )
    atomic_custody(Path(args.secret_id_file), secret_id)
    print(
        f"OPENBAO_APPROLE_CUSTODY=PASS output={args.secret_id_file} "
        "validation_token_revoked=true"
    )


def cmd_migrate_static(args: argparse.Namespace) -> None:
    if args.confirm != "MIGRATE-SRX-HIS-OPENBAO-STATIC":
        raise BaoError("exact confirmation MIGRATE-SRX-HIS-OPENBAO-STATIC is required")
    bao = Bao(args.address)
    wait_for_health(bao, args.timeout)
    value = seal_status(bao)
    if not value.get("initialized"):
        raise BaoError("OpenBao is not initialized")
    if not value.get("sealed"):
        if value.get("type") == "static":
            print("OPENBAO_SEAL_MIGRATION=PASS already_migrated=true seal=static")
            return
        raise BaoError("OpenBao must be sealed at the Shamir-to-static migration boundary")
    key = os.environ.get("SRX_OPENBAO_UNSEAL_KEY") or prompt(
        "Existing OpenBao Shamir unseal key"
    )
    value = bao.request("POST", "sys/unseal", {"key": key, "migrate": True})
    if value.get("sealed"):
        raise BaoError("OpenBao remains sealed after migration")
    current = seal_status(bao)
    if current.get("type") != "static":
        raise BaoError(f'OpenBao migration did not select static seal: {current.get("type")}')
    print("OPENBAO_SEAL_MIGRATION=PASS already_migrated=false seal=static")


def ignore_already_exists(callable_) -> None:
    try:
        callable_()
    except BaoError as error:
        if "path is already in use" not in str(error) and "existing mount" not in str(error):
            raise


def cmd_import(args: argparse.Namespace) -> None:
    if args.confirm != "IMPORT-LEGACY-SRX-HIS-SECRETS":
        raise BaoError("exact confirmation IMPORT-LEGACY-SRX-HIS-SECRETS is required")
    spec = contract()
    legacy_path = Path(args.legacy)
    if not legacy_path.is_file():
        raise BaoError(f"legacy deployment environment is absent: {legacy_path}")
    if strict_posix_custody() and stat.S_IMODE(legacy_path.stat().st_mode) != 0o600:
        raise BaoError(f"legacy deployment environment must be mode 0600: {legacy_path}")
    value = health(Bao(args.address))
    if value.get("sealed") or not value.get("initialized"):
        raise BaoError("OpenBao must be initialized and unsealed")
    token = os.environ.get("BAO_TOKEN") or prompt("OpenBao initial root token")
    bao = Bao(args.address, token)
    ignore_already_exists(lambda: bao.request(
        "POST", f'sys/mounts/{spec["mount"]}', {"type": "kv", "options": {"version": "2"}}
    ))
    ignore_already_exists(lambda: bao.request("POST", "sys/auth/approle", {"type": "approle"}))
    policy = "\n".join([
        f'path "{spec["mount"]}/data/{spec["currentPath"]}" {{ capabilities = ["create", "read", "update"] }}',
        f'path "{spec["mount"]}/data/{spec["stagedPath"]}" {{ capabilities = ["create", "read", "update", "delete"] }}',
        f'path "{spec["mount"]}/metadata/{spec["stagedPath"]}" {{ capabilities = ["read", "delete"] }}',
    ])
    bao.request("PUT", f"sys/policies/acl/{POLICY}", {"policy": policy})
    bao.request("POST", f"auth/approle/role/{ROLE}", {
        "token_policies": [POLICY], "token_ttl": "20m", "token_max_ttl": "30m",
        "secret_id_ttl": "0", "secret_id_num_uses": 0,
    })
    legacy = env_file(legacy_path)
    for key in spec["external"]:
        if os.environ.get(key):
            legacy[key] = os.environ[key]
    values = document_from_legacy(spec, legacy)
    try:
        read_kv(bao, spec, spec["currentPath"])
    except BaoError as error:
        if "HTTP 404" not in str(error):
            raise
    else:
        raise BaoError("current OpenBao deployment document already exists; import is one-time")
    version = write_kv(bao, spec, spec["currentPath"], values, 0)
    role_id = bao.request("GET", f"auth/approle/role/{ROLE}/role-id")["data"]["role_id"]
    secret_id = bao.request("POST", f"auth/approle/role/{ROLE}/secret-id")["data"]["secret_id"]
    role_path = Path(args.role_id_file)
    role_path.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
    role_path.write_text(role_id + "\n", encoding="utf-8")
    os.chmod(role_path, 0o644)
    atomic_custody(Path(args.secret_id_file), secret_id)
    login = Bao(args.address).request(
        "POST", "auth/approle/login", {"role_id": role_id, "secret_id": secret_id}
    )
    deployer = Bao(args.address, login["auth"]["client_token"])
    imported, verified_version = read_kv(deployer, spec, spec["currentPath"])
    if verified_version != version:
        raise BaoError("post-import AppRole read returned a different KV version")
    atomic_env(Path(args.output or spec["materialization"]), imported)
    bao.request("POST", "auth/token/revoke-self")
    legacy_path.unlink()
    print(
        f"OPENBAO_LEGACY_IMPORT=PASS version={version} keys={len(values)} "
        "root_token_revoked=true legacy_file_removed=true"
    )
    print(f"APPROLE_CUSTODY=PASS output={args.secret_id_file}")


def cmd_bootstrap_fresh(args: argparse.Namespace) -> None:
    """Idempotently initialize OpenBao on a fresh host with static auto-unseal."""
    if args.confirm != "BOOTSTRAP-FRESH-SRX-HIS-OPENBAO":
        raise BaoError("exact confirmation BOOTSTRAP-FRESH-SRX-HIS-OPENBAO is required")
    spec = contract()
    role_path = Path(args.role_id_file)
    secret_path = Path(args.secret_id_file)
    output_path = Path(args.output or spec["materialization"])
    bao_anon = Bao(args.address)
    state = wait_for_health(bao_anon, args.timeout)
    if state.get("initialized"):
        if not role_path.is_file() or not secret_path.is_file():
            raise BaoError(
                "OpenBao is already initialized without AppRole custody files; "
                "restore custody files or reset the OpenBao volume before bootstrapping"
            )
        wait_for_static_unseal(bao_anon, args.timeout)
        deployer = authenticate(args.address, role_path, secret_path)
        demo_mode = str(args.demo).strip().lower() != "false"
        current, current_version = read_kv_raw(deployer, spec, spec["currentPath"])
        updated, added, converged, retired = extend_generated_document(
            spec, current, converge_demo=demo_mode
        )
        version = current_version
        if added or converged or retired:
            version = write_kv(deployer, spec, spec["currentPath"], updated, current_version)
        verified, verified_version = read_kv(deployer, spec, spec["currentPath"])
        if verified_version != version:
            raise BaoError("post-bootstrap AppRole read returned a different KV version")
        atomic_env(output_path, verified)
        print(
            f"OPENBAO_BOOTSTRAP_FRESH=PASS already_initialized=true "
            f"version={verified_version} keys={len(verified)} output={output_path}"
        )
        return

    init_resp = bao_anon.request(
        "POST", "sys/init", {"recovery_shares": 1, "recovery_threshold": 1}
    )
    root_token = init_resp["root_token"]
    recovery_key = init_resp["recovery_keys_base64"][0]
    bao = Bao(args.address, root_token)
    try:
        if args.recovery_key_file:
            atomic_custody(Path(args.recovery_key_file), recovery_key)
        wait_for_static_unseal(bao_anon, args.timeout)
        ignore_already_exists(lambda: bao.request(
            "POST", f'sys/mounts/{spec["mount"]}', {"type": "kv", "options": {"version": "2"}}
        ))
        ignore_already_exists(lambda: bao.request("POST", "sys/auth/approle", {"type": "approle"}))
        policy = "\n".join([
            f'path "{spec["mount"]}/data/{spec["currentPath"]}" {{ capabilities = ["create", "read", "update"] }}',
            f'path "{spec["mount"]}/data/{spec["stagedPath"]}" {{ capabilities = ["create", "read", "update", "delete"] }}',
            f'path "{spec["mount"]}/metadata/{spec["stagedPath"]}" {{ capabilities = ["read", "delete"] }}',
        ])
        bao.request("PUT", f"sys/policies/acl/{POLICY}", {"policy": policy})
        bao.request("POST", f"auth/approle/role/{ROLE}", {
            "token_policies": [POLICY], "token_ttl": "20m", "token_max_ttl": "30m",
            "secret_id_ttl": "0", "secret_id_num_uses": 0,
        })
        demo_mode = str(args.demo).strip().lower() != "false"
        values = document_from_legacy(spec, {})
        if not demo_mode:
            for key, metadata in spec["generated"].items():
                if metadata.get("developmentProfile"):
                    values[key] = generate({"kind": "password", "length": 40})
        version = write_kv(bao, spec, spec["currentPath"], values, 0)
        role_id = bao.request("GET", f"auth/approle/role/{ROLE}/role-id")["data"]["role_id"]
        secret_id = bao.request("POST", f"auth/approle/role/{ROLE}/secret-id")["data"]["secret_id"]
        role_path.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
        role_path.write_text(role_id + "\n", encoding="utf-8")
        os.chmod(role_path, 0o644)
        atomic_custody(secret_path, secret_id)
        login = bao_anon.request(
            "POST", "auth/approle/login", {"role_id": role_id, "secret_id": secret_id}
        )
        deployer = Bao(args.address, login["auth"]["client_token"])
        verified, verified_version = read_kv(deployer, spec, spec["currentPath"])
        if verified_version != version:
            raise BaoError("post-bootstrap AppRole read returned a different KV version")
        atomic_env(output_path, verified)
    finally:
        try:
            bao.request("POST", "auth/token/revoke-self")
        except BaoError:
            pass
    print(
        f"OPENBAO_BOOTSTRAP_FRESH=PASS already_initialized=false "
        f"demo={str(demo_mode).lower()} version={verified_version} "
        f"keys={len(verified)} root_token_revoked=true output={output_path}"
    )


def cmd_render(args: argparse.Namespace) -> None:
    spec = contract()
    bao = authenticate(
        args.address, Path(args.role_id_file), Path(args.secret_id_file)
    )
    values, version = read_kv(bao, spec, spec["currentPath"])
    output = Path(args.output or spec["materialization"])
    atomic_env(output, values)
    print(f"OPENBAO_MATERIALIZE=PASS version={version} keys={len(values)} output={output}")


def cmd_extend_generated(args: argparse.Namespace) -> None:
    spec = contract()
    bao = authenticate(
        args.address, Path(args.role_id_file), Path(args.secret_id_file)
    )
    demo_mode = str(getattr(args, "demo", os.environ.get("DEMO", "true"))).strip().lower() != "false"
    current, current_version = read_kv_raw(bao, spec, spec["currentPath"])
    updated, added, converged, retired = extend_generated_document(
        spec, current, converge_demo=demo_mode
    )
    promoted_version = current_version
    if added or converged or retired:
        promoted_version = write_kv(
            bao, spec, spec["currentPath"], updated, current_version
        )
    verified, verified_version = read_kv(bao, spec, spec["currentPath"])
    if verified_version != promoted_version:
        raise BaoError("post-extension AppRole read returned a different KV version")
    output = Path(args.output or spec["materialization"])
    atomic_env(output, verified)
    print(
        f"OPENBAO_EXTEND_GENERATED=PASS old_version={current_version} "
        f"current_version={verified_version} added={len(added)} "
        f"retired={len(retired)} "
        f"development_logins_converged={len(converged)} keys={len(verified)} "
        f"output={output}"
    )


def cmd_rotate(args: argparse.Namespace) -> None:
    if args.confirm != "ROTATE-ALL-SRX-HIS-SECRETS":
        raise BaoError("exact confirmation ROTATE-ALL-SRX-HIS-SECRETS is required")
    spec = contract()
    bao = authenticate(
        args.address, Path(args.role_id_file), Path(args.secret_id_file)
    )
    current, current_version = read_kv(bao, spec, spec["currentPath"])
    subprocess.run(
        ["bash", str(ROOT / "tools/verify-empty-secret-bootstrap.sh")],
        cwd=ROOT,
        check=True,
    )
    staged = dict(current)
    for key, metadata in spec["generated"].items():
        if metadata["kind"] != "identifier":
            staged[key] = generate(metadata)
    try:
        _, staged_version = read_kv(bao, spec, spec["stagedPath"])
    except BaoError as error:
        if "HTTP 404" not in str(error):
            raise
        staged_version = 0
    new_staged_version = write_kv(bao, spec, spec["stagedPath"], staged, staged_version)
    promoted = write_kv(bao, spec, spec["currentPath"], staged, current_version)
    bao.request("DELETE", f'{spec["mount"]}/metadata/{spec["stagedPath"]}')
    atomic_env(Path(args.output or spec["materialization"]), staged)
    print(
        f"OPENBAO_ROTATE=PASS old_version={current_version} staged_version={new_staged_version} "
        f"current_version={promoted} mode=empty-state-bootstrap stack=down"
    )


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser()
    result.add_argument("--address", default=os.environ.get("BAO_ADDR", DEFAULT_ADDR))
    result.add_argument("--role-id-file", default=os.environ.get("SRX_OPENBAO_ROLE_ID_FILE", str(DEFAULT_ROLE_ID)))
    result.add_argument(
        "--secret-id-file",
        default=os.environ.get("SRX_OPENBAO_SECRET_ID_FILE", str(DEFAULT_SECRET_ID)),
    )
    commands = result.add_subparsers(dest="command", required=True)
    commands.add_parser("status").set_defaults(handler=cmd_status)
    init = commands.add_parser("init")
    init.add_argument("--confirm", required=True)
    init.set_defaults(handler=cmd_init)
    wait_unsealed = commands.add_parser("wait-unsealed")
    wait_unsealed.add_argument("--timeout", type=int, default=60)
    wait_unsealed.set_defaults(handler=cmd_wait_unsealed)
    store_approle = commands.add_parser("store-approle-custody")
    store_approle.set_defaults(handler=cmd_store_approle_custody)
    migrate = commands.add_parser("migrate-static")
    migrate.add_argument("--confirm", required=True)
    migrate.add_argument("--timeout", type=int, default=60)
    migrate.set_defaults(handler=cmd_migrate_static)
    legacy = commands.add_parser("import-legacy")
    legacy.add_argument("--confirm", required=True)
    legacy.add_argument("--legacy", default=str(ROOT / "deploy/.env.local"))
    legacy.add_argument("--output")
    legacy.set_defaults(handler=cmd_import)
    bootstrap = commands.add_parser("bootstrap-fresh")
    bootstrap.add_argument("--confirm", required=True)
    bootstrap.add_argument("--timeout", type=int, default=60)
    bootstrap.add_argument("--output")
    bootstrap.add_argument("--recovery-key-file")
    bootstrap.add_argument("--demo", default=os.environ.get("DEMO", "true"))
    bootstrap.set_defaults(handler=cmd_bootstrap_fresh)
    render = commands.add_parser("materialize")
    render.add_argument("--output")
    render.set_defaults(handler=cmd_render)
    document_digest = commands.add_parser("document-digest")
    document_digest.set_defaults(handler=cmd_document_digest)
    capture_manifest = commands.add_parser("capture-manifest")
    capture_manifest.add_argument("--dir", required=True)
    capture_manifest.add_argument("--document", required=True)
    capture_manifest.add_argument("--source", required=True)
    capture_manifest.set_defaults(handler=cmd_capture_manifest)
    verify_files = commands.add_parser("verify-setup-files")
    verify_files.add_argument("--manifest", default=str(DEFAULT_SETUP_MANIFEST))
    verify_files.set_defaults(handler=cmd_verify_setup_files)
    verify_state = commands.add_parser("verify-setup-state")
    verify_state.add_argument("--manifest", default=str(DEFAULT_SETUP_MANIFEST))
    verify_state.add_argument("--output")
    verify_state.add_argument("--timeout", type=int, default=60)
    verify_state.set_defaults(handler=cmd_verify_setup_state)
    extend_generated = commands.add_parser("extend-generated")
    extend_generated.add_argument("--output")
    extend_generated.add_argument("--demo", default=os.environ.get("DEMO", "true"))
    extend_generated.set_defaults(handler=cmd_extend_generated)
    rotate = commands.add_parser("rotate")
    rotate.add_argument("--confirm", required=True)
    rotate.add_argument("--output")
    rotate.set_defaults(handler=cmd_rotate)
    return result


def main() -> int:
    args = parser().parse_args()
    try:
        args.handler(args)
    except (BaoError, subprocess.CalledProcessError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
