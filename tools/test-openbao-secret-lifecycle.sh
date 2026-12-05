#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

python3 -m py_compile tools/openbao-secrets.py tools/check-deployment-secrets.py
python3 tools/check-deployment-secrets.py

grep -Fq 'DEFAULT_LOCAL_ENV_FILE="/run/srx-his/secrets/application.env"' deploy/srx-compose.sh
grep -Fq 'sample credentials are never a live fallback' deploy/srx-compose.sh
grep -Fq 'ODOO_MASTER_PASSWORD=${ODOO_MASTER_PASSWORD}' ozone/ozone-docker-compose/docker-compose-odoo.yml
grep -A12 '^  odoo:' ozone/ozone-docker-compose/docker-compose-odoo.yml | grep -Fq 'ODOO_USER=${ODOO_USER}'
grep -A12 '^  odoo:' ozone/ozone-docker-compose/docker-compose-odoo.yml | grep -Fq 'ODOO_PASSWORD=${ODOO_PASSWORD}'
grep -Fq 'admin_passwd = ${ODOO_MASTER_PASSWORD}' ozone/ozone/distro/configs/odoo/config/odoo.conf
! grep -Fq 'admin_passwd = ${MASTER_PASSWORD}' ozone/ozone/distro/configs/odoo/config/odoo.conf
grep -Fq 'registry.env.ref("base.user_admin", raise_if_not_found=False)' \
  erp/odoo-initializer/odoo_initializer/activator.py
grep -Fq 'user.sudo().write({"login": login, "password": password})' \
  erp/odoo-initializer/odoo_initializer/activator.py
grep -Fq 'ODOO_USER and ODOO_PASSWORD must be configured together' \
  erp/odoo-initializer/odoo_initializer/activator.py
! grep -Eq 'randomUUID|randomBytes' deploy/env-substitution/cmd.js
! test -e deploy/secrets-init.sh
! test -e tools/set-odoo-admin-password.sh
! test -e tools/set-openmrs-admin-password.sh
! test -e tools/rotate-deployment-secret-owners.sh
test -e tools/verify-empty-secret-bootstrap.sh
grep -Fq '/opt/srx-his-secrets-state/openbao-role-id' tools/openbao-secrets.py
grep -Fq '/opt/srx-his-secrets-state/openbao-approle-secret-id' tools/openbao-secrets.py
grep -Fq 'seal "static"' deploy/secrets/openbao.hcl
grep -Fq 'file:///run/srx-his-openbao-seal/static-seal.key' deploy/secrets/openbao.hcl
grep -Fq '/opt/srx-his-secrets-state/openbao-static-seal.key:' deploy/secrets/docker-compose.yml
grep -Fq 'openbao-entrypoint.sh' deploy/secrets/Dockerfile
grep -Fq 'static-seal.key' deploy/secrets/entrypoint.sh
awk '
  /chmod 0400 "\$runtime_key"/ { mode_line = NR }
  /chown openbao:openbao "\$runtime_key"/ { owner_line = NR }
  /chown openbao:openbao "\$\(dirname "\$runtime_key"\)"/ { directory_line = NR }
  END { exit !(mode_line && owner_line && directory_line && mode_line < owner_line && owner_line < directory_line) }
' deploy/secrets/entrypoint.sh
grep -Fq 'ExecStart=/usr/bin/bash /opt/srx-his/deploy/srx-compose.sh secrets boot' \
  deploy/systemd/srx-his-openbao.service
grep -Fq 'systemctl enable --now srx-his-openbao.service' tools/install-srx-openbao-boot.sh
grep -Fq 'enable-auto-boot|rotate)' deploy/secrets-control.sh
grep -Fq 'BUILDX_BUILDER="$builder" "${COMPOSE[@]}" build --pull=false openbao' \
  deploy/secrets-control.sh
[ "$(grep -Fc 'build_openbao_image' deploy/secrets-control.sh)" -ge 3 ]
[ "$(grep -Fc '"${COMPOSE[@]}" build --pull=false openbao' deploy/secrets-control.sh)" -eq 1 ]
grep -Fq 'capture-setup-state)' deploy/secrets-control.sh
[ "$(grep -Fc 'archive_volume "$OPENBAO' deploy/secrets-control.sh)" -eq 2 ]
grep -Fq 'OPENBAO_SETUP_CAPTURE=PASS' deploy/secrets-control.sh
grep -Fq 'verify-setup-state)' deploy/secrets-control.sh
# HIS-0020 D216: every build restores or verifies the tracked setup state
# first, boot verifies instead of generating, and the manual bootstrap
# commands are historical.
grep -Fq 'ensure)' deploy/secrets-control.sh
grep -Fq 'mode=RESTORED' deploy/secrets-control.sh
grep -Fq 'echo "OPENBAO_SETUP_STATE=$mode"' deploy/secrets-control.sh
grep -Fq 'restore_volume "$OPENBAO_VOLUME"' deploy/secrets-control.sh
grep -Fq 'restore_volume "$OPENBAO_AUDIT_VOLUME"' deploy/secrets-control.sh
boot_block="$(sed -n '/^  boot)$/,/^    ;;$/p' deploy/secrets-control.sh)"
grep -Fq 'verify-setup-state' <<<"$boot_block"
! grep -Fq 'extend-generated' <<<"$boot_block"
for historical in import-legacy enable-auto-boot rotate; do
  if bash deploy/secrets-control.sh "$historical" --confirm X >/dev/null 2>"$ROOT/.lifecycle-historical.err"; then
    rm -f "$ROOT/.lifecycle-historical.err"
    echo "historical OpenBao command $historical still runs" >&2
    exit 1
  fi
  grep -Fq 'is historical' "$ROOT/.lifecycle-historical.err" || { cat "$ROOT/.lifecycle-historical.err" >&2; rm -f "$ROOT/.lifecycle-historical.err"; exit 1; }
done
rm -f "$ROOT/.lifecycle-historical.err"
grep -Fq '"setupState"' contracts/deployment-secrets.yaml
grep -Fq 'deploy/secrets/setup-state/** -text' .gitattributes
grep -Fq -- '--read-only --cap-drop ALL' deploy/secrets-control.sh
grep -Fq -- '--cap-add DAC_READ_SEARCH --user 0:0' deploy/secrets-control.sh
grep -Fq 'extend-generated' deploy/secrets-control.sh
! grep -Eq '(^|[|{])unseal([|}]|$)' deploy/secrets-control.sh
grep -Fq 'mode=empty-state-bootstrap' tools/openbao-secrets.py
grep -Fq 'application-state-exists' tools/verify-empty-secret-bootstrap.sh
grep -Fq 'mode=application-and-secret-state build_state=preserved secret_state=removed' tools/reset-live-golden-state.sh
! grep -Eq 'docker buildx rm|docker image rm' tools/reset-live-golden-state.sh
grep -Fq 'git -c "safe.directory=$REPO_ROOT"' deploy/secrets-control.sh
grep -Fq 'invalid OpenBao source revision' deploy/secrets-control.sh
grep -Fq 'COPY --chmod=0755 security/openbao/scripts/docker/docker-entrypoint.sh /usr/local/bin/openbao-entrypoint.sh' deploy/secrets/Dockerfile
grep -Fq 'fullVersion=${OPENBAO_VERSION}' deploy/secrets/Dockerfile
grep -Fq 'def wait_for_health' tools/openbao-secrets.py
! grep -Fq 'def cmd_set_golden_demo_login' tools/openbao-secrets.py
! grep -Fq 'set-golden-demo-login' deploy/secrets-control.sh
! grep -Eq 'secrets (unseal|set-golden-demo-login)' \
  deploy/README.md docs/architecture/deployment-secret-authority.md \
  docs/operations/openbao-deployment-secrets.md \
  docs/operations/persistent-state-seeding-and-recovery.md \
  docs/operations/vps-build-release-deploy.md
! grep -Fq 'unseal OpenBao, then run' deploy/srx-compose.sh
grep -Fq 'extend-generated' deploy/secrets-control.sh
! grep -Fq 'canonicalGoldenDemoLoginCommand' contracts/deployment-secrets.yaml
grep -Fq 'canonicalExtendGeneratedCommand' contracts/deployment-secrets.yaml
grep -Fq 'canonicalBootCommand' contracts/deployment-secrets.yaml
python3 - <<'PY'
import json, pathlib
spec = json.loads(pathlib.Path("contracts/deployment-secrets.yaml").read_text(encoding="utf-8"))
assert spec["valueLifecycle"]["requiredDevelopmentProfiles"] == ["golden-test", "hospital-admin"]
assert spec["generated"]["SEKMET_TEST_PASSWORD"] == {
    "owner": "keycloak", "kind": "password", "developmentProfile": "golden-test"
}
assert spec["generated"]["SEKMET_HOSPITAL_ADMIN_PASSWORD"] == {
    "owner": "keycloak", "kind": "password", "developmentProfile": "hospital-admin"
}
PY
grep -Fq 'bash deploy/srx-compose.sh secrets extend-generated' \
  docs/operations/openbao-deployment-secrets.md
grep -Fq 'bootstrap-fresh' deploy/secrets-control.sh
! grep -Fq 'import-legacy --empty' deploy/secrets-control.sh

python3 - <<'PY'
import importlib.util
import contextlib
import io
import json
import pathlib
import stat
import tempfile
import types
from unittest import mock

root = pathlib.Path.cwd()
spec = importlib.util.spec_from_file_location("openbao_secrets", root / "tools/openbao-secrets.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
checker_spec = importlib.util.spec_from_file_location(
    "check_deployment_secrets", root / "tools/check-deployment-secrets.py"
)
checker = importlib.util.module_from_spec(checker_spec)
checker_spec.loader.exec_module(checker)
contract = module.contract()
assert checker.development_profile_failures(contract) == []
for missing_key in ("SEKMET_TEST_PASSWORD", "SEKMET_HOSPITAL_ADMIN_PASSWORD"):
    drifted_contract = json.loads(json.dumps(contract))
    drifted_contract["generated"].pop(missing_key)
    assert checker.development_profile_failures(drifted_contract)
swapped_contract = json.loads(json.dumps(contract))
swapped_contract["generated"]["SEKMET_TEST_PASSWORD"]["developmentProfile"] = "hospital-admin"
swapped_contract["generated"]["SEKMET_HOSPITAL_ADMIN_PASSWORD"]["developmentProfile"] = "golden-test"
assert checker.development_profile_failures(swapped_contract)
legacy = {"MAIL_PASSWORD": "provider-owned", "OPENMRS_PASSWORD": "legacy"}
document = module.document_from_legacy(contract, legacy)
module.validate_document(contract, document)
assert document["MAIL_PASSWORD"] == "provider-owned"
assert document["OPENMRS_PASSWORD"] == "legacy"
assert document["ODOO_PASSWORD"]
assert len(document["OPENMRS_CLIENT_UUID"]) == 36
assert set(document) == set(contract["generated"]) | set(contract["external"])
assert document["SEKMET_TEST_PASSWORD"] == "sekmettest"
assert document["SEKMET_HOSPITAL_ADMIN_PASSWORD"] == "sekmet-50"

# Verify fresh-host OpenBao bootstrap (DEMO=true keeps fast-test logins,
# DEMO=false randomizes them, and repeated calls are idempotent).
for demo_flag in ("true", "false"):
    with tempfile.TemporaryDirectory() as directory:
        root_dir = pathlib.Path(directory)
        role_file = root_dir / "role-id"
        secret_file = root_dir / "secret-id"
        recovery_file = root_dir / "recovery-key"
        out_env = root_dir / "application.env"
        state = {"initialized": False, "kv": None, "version": 0, "revoked": False}

        def fake_request(self, method, path, body=None):
            if path == "sys/health":
                return {"initialized": state["initialized"], "sealed": False}
            if path == "sys/seal-status":
                return {"initialized": state["initialized"], "sealed": False, "type": "static"}
            if method == "POST" and path == "sys/init":
                state["initialized"] = True
                return {"root_token": "root-tok", "recovery_keys_base64": ["rec-key-1"]}
            if path.startswith("sys/mounts/") or path == "sys/auth/approle" or path.startswith("sys/policies/") or path == f"auth/approle/role/{module.ROLE}":
                return {}
            if method == "POST" and path == module.kv_api(contract, contract["currentPath"]):
                state["kv"] = dict(body["data"])
                state["version"] += 1
                return {"data": {"version": state["version"]}}
            if method == "GET" and path == module.kv_api(contract, contract["currentPath"]):
                return {"data": {"data": dict(state["kv"]), "metadata": {"version": state["version"]}}}
            if method == "GET" and path == f"auth/approle/role/{module.ROLE}/role-id":
                return {"data": {"role_id": "role-123"}}
            if method == "POST" and path == f"auth/approle/role/{module.ROLE}/secret-id":
                return {"data": {"secret_id": "secret-456"}}
            if method == "POST" and path == "auth/approle/login":
                assert body == {"role_id": "role-123", "secret_id": "secret-456"}
                return {"auth": {"client_token": "app-tok"}}
            if method == "POST" and path == "auth/token/revoke-self":
                state["revoked"] = True
                return {}
            raise AssertionError(f"unexpected request {method} {path}")

        args = types.SimpleNamespace(
            address="http://127.0.0.1:8200",
            confirm="BOOTSTRAP-FRESH-SRX-HIS-OPENBAO",
            timeout=5,
            role_id_file=str(role_file),
            secret_id_file=str(secret_file),
            recovery_key_file=str(recovery_file),
            output=str(out_env),
            demo=demo_flag,
        )
        with mock.patch.object(module.Bao, "request", fake_request):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                module.cmd_bootstrap_fresh(args)
            assert "OPENBAO_BOOTSTRAP_FRESH=PASS already_initialized=false" in buf.getvalue()
            assert state["revoked"] is True
            assert recovery_file.read_text(encoding="utf-8").strip() == "rec-key-1"
            rendered = module.env_file(out_env)
            if demo_flag == "true":
                assert rendered["SEKMET_TEST_PASSWORD"] == "sekmettest"
                assert rendered["SEKMET_HOSPITAL_ADMIN_PASSWORD"] == "sekmet-50"
            else:
                assert rendered["SEKMET_TEST_PASSWORD"] != "sekmettest"
                assert rendered["SEKMET_HOSPITAL_ADMIN_PASSWORD"] != "sekmet-50"
                assert len(rendered["SEKMET_TEST_PASSWORD"]) == 40
                assert len(rendered["SEKMET_HOSPITAL_ADMIN_PASSWORD"]) == 40
            # Re-running on an initialized host with custody is idempotent
            buf2 = io.StringIO()
            with contextlib.redirect_stdout(buf2):
                module.cmd_bootstrap_fresh(args)
            assert "OPENBAO_BOOTSTRAP_FRESH=PASS already_initialized=true" in buf2.getvalue()
            # Subsequent extend-generated on a DEMO=false production host must NEVER
            # overwrite randomized admin passwords back to sekmettest / sekmet-50.
            ext_args = types.SimpleNamespace(
                address="http://127.0.0.1:8200",
                role_id_file=str(role_file),
                secret_id_file=str(secret_file),
                output=str(out_env),
                demo=demo_flag,
            )
            buf3 = io.StringIO()
            with contextlib.redirect_stdout(buf3):
                module.cmd_extend_generated(ext_args)
            assert "OPENBAO_EXTEND_GENERATED=PASS" in buf3.getvalue()
            after_ext = module.env_file(out_env)
            assert after_ext["SEKMET_TEST_PASSWORD"] == rendered["SEKMET_TEST_PASSWORD"]
            assert after_ext["SEKMET_HOSPITAL_ADMIN_PASSWORD"] == rendered["SEKMET_HOSPITAL_ADMIN_PASSWORD"]

with tempfile.TemporaryDirectory() as directory:
    custody = pathlib.Path(directory) / "secret-id"
    module.atomic_custody(custody, "fixture-secret-id")
    if module.strict_posix_custody():
        assert stat.S_IMODE(custody.stat().st_mode) == 0o400
    assert module.read_custody(custody, "fixture") == "fixture-secret-id"
    if module.strict_posix_custody():
        custody.chmod(0o600)
        try:
            module.read_custody(custody, "fixture")
        except module.BaoError as error:
            assert "mode 0400" in str(error)
        else:
            raise AssertionError("permissive AppRole custody was accepted")

partial = dict(document)
partial.pop("SEKMET_AUTHORITY_CLIENT_SECRET")
partial.pop("SEKMET_AUTHORITY_CLIENT_UUID")
preserved = dict(partial)

def fixture_generate(metadata):
    if metadata.get("developmentProfile") == "golden-test":
        return "sekmettest"
    if metadata.get("developmentProfile") == "hospital-admin":
        return "sekmet-50"
    if metadata["kind"] == "identifier":
        return "11111111-1111-4111-8111-111111111111"
    return "x" * int(metadata.get("length", 40))

with mock.patch.object(module, "generate", side_effect=fixture_generate) as generated:
    extended, added, converged, retired = module.extend_generated_document(
        contract, partial
    )
assert added == ["SEKMET_AUTHORITY_CLIENT_SECRET", "SEKMET_AUTHORITY_CLIENT_UUID"]
assert converged == []
assert retired == []
assert generated.call_count == 4
assert all(extended[key] == value for key, value in preserved.items())
module.validate_document(contract, extended)

unchanged, added, converged, retired = module.extend_generated_document(
    contract, extended
)
assert added == []
assert converged == []
assert retired == []
assert unchanged == extended

drifted = dict(extended)
drifted["SEKMET_TEST_PASSWORD"] = "wrong-test-password"
drifted["SEKMET_HOSPITAL_ADMIN_PASSWORD"] = "wrong-hospital-password"
converged_document, added, converged, retired = module.extend_generated_document(
    contract, drifted
)
assert added == []
assert converged == ["SEKMET_HOSPITAL_ADMIN_PASSWORD", "SEKMET_TEST_PASSWORD"]
assert retired == []
assert converged_document["SEKMET_TEST_PASSWORD"] == "sekmettest"
assert converged_document["SEKMET_HOSPITAL_ADMIN_PASSWORD"] == "sekmet-50"

retained_with_retired = dict(extended)
for key in module.RETIRED_KEYS:
    retained_with_retired[key] = "retired-value"
retired_document, added, converged, retired = module.extend_generated_document(
    contract, retained_with_retired
)
assert added == []
assert converged == []
assert retired == sorted(module.RETIRED_KEYS)
assert retired_document == extended
module.validate_document(contract, retired_document)

def assert_extension_rejected(values):
    try:
        module.extend_generated_document(contract, values)
    except module.BaoError:
        return
    raise AssertionError("unsafe retained-state extension was accepted")

missing_external = dict(extended)
missing_external.pop("MAIL_PASSWORD")
assert_extension_rejected(missing_external)
with_extra = dict(extended)
with_extra["PARALLEL_SECRET_OWNER"] = "forbidden"
assert_extension_rejected(with_extra)
with_empty_generated = dict(extended)
with_empty_generated["OPENMRS_PASSWORD"] = ""
assert_extension_rejected(with_empty_generated)

args = types.SimpleNamespace(
    address="http://openbao.invalid",
    role_id_file="/tmp/openbao-role-id",
    secret_id_file="/tmp/openbao-secret-id",
    output="/tmp/application.env",
)

seal_calls = []
class FakeBao:
    def request(self, method, path, body=None):
        seal_calls.append((method, path, body))
        assert path == "sys/seal-status"
        return {
            "initialized": True,
            "sealed": False,
            "type": "static",
            "migration": False,
            "version": "2.6.1",
        }

status_output = io.StringIO()
with (
    mock.patch.object(module, "Bao", return_value=FakeBao()),
    mock.patch.object(module, "health", return_value={"standby": False}),
    contextlib.redirect_stdout(status_output),
):
    module.cmd_status(args)
assert json.loads(status_output.getvalue()) == {
    "initialized": True,
    "migration": False,
    "seal_type": "static",
    "sealed": False,
    "standby": False,
    "version": "2.6.1",
}
assert seal_calls == [("GET", "sys/seal-status", None)]

with (
    mock.patch.object(
        module,
        "seal_status",
        side_effect=[
            {"initialized": False, "sealed": True, "type": "static"},
            {"initialized": True, "sealed": False, "type": "static"},
        ],
    ) as polled_status,
    mock.patch.object(module.time, "sleep"),
):
    assert module.wait_for_static_unseal(object(), 1)["sealed"] is False
assert polled_status.call_count == 2

migration_args = types.SimpleNamespace(
    address="http://openbao.invalid",
    confirm="MIGRATE-SRX-HIS-OPENBAO-STATIC",
    timeout=1,
)
migration_output = io.StringIO()
seal_calls.clear()
with (
    mock.patch.object(module, "Bao", return_value=FakeBao()),
    mock.patch.object(module, "wait_for_health", return_value={"sealed": False}),
    contextlib.redirect_stdout(migration_output),
):
    module.cmd_migrate_static(migration_args)
assert "already_migrated=true seal=static" in migration_output.getvalue()
assert seal_calls == [("GET", "sys/seal-status", None)]

fake_bao = object()
authority_added = [
    "SEKMET_AUTHORITY_CLIENT_SECRET",
    "SEKMET_AUTHORITY_CLIENT_UUID",
]
with (
    mock.patch.object(module, "contract", return_value=contract),
    mock.patch.object(module, "authenticate", return_value=fake_bao),
    mock.patch.object(
        module, "read_kv_raw", side_effect=[(partial, 7), (extended, 8)]
    ),
    mock.patch.object(
        module,
        "extend_generated_document",
        return_value=(extended, authority_added, [], []),
    ),
    mock.patch.object(module, "write_kv", return_value=8) as write_kv,
    mock.patch.object(module, "atomic_env") as atomic_env,
):
    module.cmd_extend_generated(args)
write_kv.assert_called_once_with(
    fake_bao, contract, contract["currentPath"], extended, 7
)
atomic_env.assert_called_once_with(pathlib.Path(args.output), extended)

with (
    mock.patch.object(module, "contract", return_value=contract),
    mock.patch.object(module, "authenticate", return_value=fake_bao),
    mock.patch.object(
        module, "read_kv_raw", side_effect=[(extended, 8), (extended, 8)]
    ),
    mock.patch.object(
        module, "extend_generated_document", return_value=(extended, [], [], [])
    ),
    mock.patch.object(module, "write_kv") as write_kv,
    mock.patch.object(module, "atomic_env") as atomic_env,
):
    module.cmd_extend_generated(args)
write_kv.assert_not_called()
atomic_env.assert_called_once_with(pathlib.Path(args.output), extended)

with (
    mock.patch.object(module, "contract", return_value=contract),
    mock.patch.object(module, "authenticate", return_value=fake_bao),
    mock.patch.object(
        module,
        "read_kv_raw",
        side_effect=[(retained_with_retired, 9), (extended, 10)],
    ),
    mock.patch.object(
        module,
        "extend_generated_document",
        return_value=(extended, [], [], sorted(module.RETIRED_KEYS)),
    ),
    mock.patch.object(module, "write_kv", return_value=10) as write_kv,
    mock.patch.object(module, "atomic_env") as atomic_env,
):
    module.cmd_extend_generated(args)
write_kv.assert_called_once_with(
    fake_bao, contract, contract["currentPath"], extended, 9
)
atomic_env.assert_called_once_with(pathlib.Path(args.output), extended)
# D216: the setup state is captured with a digest manifest and verified
# against it; drift fails closed and never generates values.
assert module.canonical_digest({"B": "2", "A": "1"}) == module.canonical_digest({"A": "1", "B": "2"})
assert module.canonical_digest({"A": "1"}) != module.canonical_digest({"A": "2"})
with tempfile.TemporaryDirectory() as directory:
    capture = pathlib.Path(directory)
    for name in module.SETUP_FILES:
        (capture / name).write_bytes(name.encode())
    digest = {"version": 7, "keys": len(extended), "sha256": module.canonical_digest(extended)}
    (capture / "document.json").write_text(json.dumps(digest))
    manifest_args = types.SimpleNamespace(
        address="http://openbao.invalid", dir=str(capture),
        document=str(capture / "document.json"), source="0" * 40,
    )
    with (
        mock.patch.object(module, "seal_status", return_value={"version": "2.6.1", "type": "static"}),
        contextlib.redirect_stdout(io.StringIO()),
    ):
        module.cmd_capture_manifest(manifest_args)
    manifest = json.loads((capture / "manifest.json").read_text())
    assert manifest["documentSha256"] == digest["sha256"]
    assert manifest["documentVersion"] == 7
    assert manifest["sealType"] == "static"
    assert set(manifest["files"]) == set(module.SETUP_FILES)
    module.verify_setup_files(capture, manifest)
    (capture / "openbao-static-seal.key").write_bytes(b"tampered")
    try:
        module.verify_setup_files(capture, manifest)
    except module.BaoError as error:
        assert "openbao-static-seal.key" in str(error)
    else:
        raise AssertionError("a tampered setup-state file was accepted")

    verify_args = types.SimpleNamespace(
        address="http://openbao.invalid", role_id_file="/tmp/r", secret_id_file="/tmp/s",
        output="/tmp/application.env", manifest=str(capture / "manifest.json"), timeout=1,
    )
    def verify(values, version):
        with (
            mock.patch.object(module, "contract", return_value=contract),
            mock.patch.object(module, "wait_for_static_unseal"),
            mock.patch.object(module, "authenticate", return_value=fake_bao),
            mock.patch.object(module, "read_kv_raw", return_value=(values, version)),
            mock.patch.object(module, "write_kv") as write_kv,
            mock.patch.object(module, "atomic_env") as atomic_env,
            contextlib.redirect_stdout(io.StringIO()) as output,
        ):
            module.cmd_verify_setup_state(verify_args)
        write_kv.assert_not_called()
        return atomic_env, output.getvalue()
    atomic_env, output = verify(extended, 7)
    atomic_env.assert_called_once_with(pathlib.Path(verify_args.output), extended)
    assert "OPENBAO_SETUP_STATE=MATCH" in output
    for drifted_values, drifted_version in (
        (dict(extended, OPENMRS_PASSWORD="changed"), 7),
        (extended, 8),
        (partial, 7),
    ):
        try:
            verify(drifted_values, drifted_version)
        except module.BaoError as error:
            assert "setup state drift" in str(error)
        else:
            raise AssertionError("setup-state drift was accepted")
assert checker.setup_state_failures(contract) == [], checker.setup_state_failures(contract)
with tempfile.TemporaryDirectory() as directory:
    (pathlib.Path(directory) / "openbao-static-seal.key").write_bytes(b"leak")
    moved = json.loads(json.dumps(contract))
    moved["setupState"]["path"] = directory
    assert checker.setup_state_failures(moved)
print(f"OPENBAO_CONTRACT_FIXTURE=PASS keys={len(document)}")
PY

echo "OPENBAO_SECRET_LIFECYCLE_FIXTURE=PASS"
