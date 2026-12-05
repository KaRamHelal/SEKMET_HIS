#!/usr/bin/env python3
"""Offline fixtures for dependency-complete release planning and activation."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock


ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location("release_state", ROOT / "tools/release-state.py")
assert SPEC and SPEC.loader
release_state = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(release_state)


class ReleasePlanTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="srx-release-state-test-")
        self.root = Path(self.temporary.name)
        self.output = self.root / "plan.json"
        self.config = {
            "schemaVersion": 2,
            "topology": {"composeFileList": "deploy/compose/docker-compose-files.txt"},
            "buildUnits": {
                "producer": {"executor": "bake", "target": "producer", "inputs": ["producer"]},
                "consumer": {
                    "executor": "compose",
                    "target": "consumer",
                    "dependsOn": ["producer"],
                    "inputs": ["consumer"],
                },
                "selective-consumer": {
                    "executor": "compose",
                    "target": "selective-consumer",
                    "dependsOn": ["producer"],
                    "dependencyInputs": {
                        "producer": ["@maven-production:module"],
                    },
                    "inputs": ["selective-consumer"],
                },
                "unrelated": {"executor": "compose", "target": "unrelated", "inputs": ["unrelated"]},
            },
        }
        self.previous = {
            "releaseId": "old-release",
            "buildUnits": {
                name: {
                    "inputDigest": "old-producer" if name == "producer" else f"new-{name}",
                    "imageId": f"sha256:{name}",
                    "originRevision": f"origin-{name}",
                }
                for name in self.config["buildUnits"]
            },
        }

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_windows_batch_helper_is_invoked_through_cmd_shell(self) -> None:
        with (
            mock.patch.object(release_state.os, "name", "nt"),
            mock.patch.object(
                release_state.shutil, "which", return_value=r"C:\fixture\docker.cmd"
            ),
            mock.patch.object(
                release_state.subprocess,
                "check_output",
                return_value="sha256:test|source-revision\n",
            ) as execute,
        ):
            result = release_state.run("docker", "image", "inspect", "fixture")

        self.assertEqual(result, "sha256:test|source-revision")
        invocation = execute.call_args.args[0]
        self.assertIsInstance(invocation, str)
        self.assertIn(r"C:\fixture\docker.cmd", invocation)
        self.assertTrue(execute.call_args.kwargs["shell"])

    def test_changed_producer_expands_only_consumers_without_selective_inputs(self) -> None:
        args = SimpleNamespace(
            repo=str(self.root),
            state=str(self.root / "state"),
            release="new-release",
            source="source-revision",
            output=str(self.output),
            requested=[],
        )
        digests = {name: f"new-{name}" for name in self.config["buildUnits"]}
        with (
            mock.patch.object(release_state, "contract", return_value=self.config),
            mock.patch.object(release_state, "calculate_digests", return_value=digests),
            mock.patch.object(release_state, "active_manifest", return_value=self.previous),
        ):
            release_state.command_plan(args)

        plan = json.loads(self.output.read_text(encoding="utf-8"))
        self.assertEqual(plan["changed"], ["producer"])
        self.assertEqual(plan["buildUnits"]["producer"]["action"], "build")
        self.assertEqual(plan["buildUnits"]["consumer"]["action"], "build")
        self.assertEqual(plan["buildUnits"]["selective-consumer"]["action"], "reuse")
        self.assertEqual(plan["buildUnits"]["unrelated"]["action"], "reuse")
        self.assertEqual(plan["buildUnits"]["unrelated"]["imageId"], "sha256:unrelated")
        self.assertEqual(plan["buildUnits"]["unrelated"]["fromRelease"], "old-release")

    def test_selective_dependency_digest_uses_declared_output_inputs(self) -> None:
        first = json.loads(json.dumps(self.config))
        second = json.loads(json.dumps(self.config))
        first["buildUnits"]["producer"]["inputs"] = ["producer-v1"]
        second["buildUnits"]["producer"]["inputs"] = ["producer-v2"]

        def digest_inputs(_repo: Path, paths: list[str]) -> str:
            return hashlib.sha256("\0".join(paths).encode()).hexdigest()

        with mock.patch.object(release_state, "git_input", side_effect=digest_inputs):
            first_digests = release_state.calculate_digests(self.root, first)
            second_digests = release_state.calculate_digests(self.root, second)

        self.assertNotEqual(first_digests["producer"], second_digests["producer"])
        self.assertNotEqual(first_digests["consumer"], second_digests["consumer"])
        self.assertEqual(
            first_digests["selective-consumer"],
            second_digests["selective-consumer"],
        )

    def test_maven_production_input_uses_existing_lineage_owner(self) -> None:
        with mock.patch.object(
            release_state,
            "maven_production_fingerprint",
            return_value="module-production-final",
        ) as fingerprint:
            value = release_state.git_input(
                self.root,
                ["@maven-production:integration/example/app"],
            )

        fingerprint.assert_called_once_with(self.root, "integration/example/app")
        self.assertEqual(len(value), 64)

    def test_ordinary_input_must_match_a_tracked_file(self) -> None:
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        tracked = self.root / "tracked/owner.txt"
        tracked.parent.mkdir(parents=True)
        tracked.write_text("owner\n", encoding="utf-8")
        sibling = self.root / "tracked-sibling/owner.txt"
        sibling.parent.mkdir(parents=True)
        sibling.write_text("sibling\n", encoding="utf-8")
        subprocess.run(
            ["git", "add", "tracked/owner.txt", "tracked-sibling/owner.txt"],
            cwd=self.root,
            check=True,
        )

        release_state._TRACKED_FILES.pop(str(self.root), None)
        # A dash-suffixed sibling sorts before the directory's first child.
        # Directory matching must search from the slash-qualified prefix.
        self.assertEqual(len(release_state.git_input(self.root, ["tracked"])), 64)
        with self.assertRaisesRegex(SystemExit, "matches no tracked file"):
            release_state.git_input(self.root, ["tracked/typo"])

class ReleaseActivationTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="srx-release-activate-test-")
        self.state = Path(self.temporary.name)
        self.internal_environment = mock.patch.dict(
            os.environ, {"SRX_RELEASE_CONVERGENCE_INTERNAL": "1"}
        )
        self.internal_environment.start()

    def tearDown(self) -> None:
        self.internal_environment.stop()
        self.temporary.cleanup()

    def manifest(self, release: str, image_id: str, status: str) -> dict[str, object]:
        distro = self.state / "releases" / release / "distro"
        distro.mkdir(parents=True)
        value: dict[str, object] = {
            "schemaVersion": 1,
            "releaseId": release,
            "sourceRevision": f"source-{release}",
            "status": status,
            "contract": "deploy/stack-contract.json",
            "topology": {},
            "distroPath": str(distro),
            "buildUnits": {
                "unit": {
                    "image": f"srx-his/unit:{release}",
                    "imageId": image_id,
                    "inputDigest": f"digest-{release}",
                    "originRevision": f"source-{release}",
                    "originRelease": release,
                    "action": "build",
                }
            },
        }
        release_state.atomic_json(self.state / "releases" / release / "manifest.json", value)
        return value

    def test_activation_atomically_selects_new_release_and_supersedes_previous(self) -> None:
        old = self.manifest("old", "sha256:old", "active")
        new = self.manifest("new", "sha256:new", "candidate")
        release_state.atomic_json(
            self.state / "live-stack.json",
            {
                "activeRelease": "old",
                "manifestPath": str(self.state / "releases/old/manifest.json"),
                "runtimeDistroPath": str(self.state / "runtime-distros/old"),
                "serviceFingerprints": {"service": "fingerprint"},
                "services": {"service": {"containerId": "container"}},
            },
        )
        (self.state / "active-release.env").write_text("SRX_RELEASE_TAG=old\n", encoding="utf-8")
        image_ids = {
            old["buildUnits"]["unit"]["image"]: "sha256:old",  # type: ignore[index]
            new["buildUnits"]["unit"]["image"]: "sha256:new",  # type: ignore[index]
        }

        with mock.patch.object(
            release_state,
            "inspect_image",
            side_effect=lambda reference: (image_ids[reference], ""),
        ), mock.patch.object(
            release_state, "source_has_clinical_request_boundary", return_value=False
        ):
            release_state.command_activate(SimpleNamespace(state=str(self.state), release="new"))

        live = release_state.read_json(self.state / "live-stack.json")
        old_after = release_state.read_json(self.state / "releases/old/manifest.json")
        new_after = release_state.read_json(self.state / "releases/new/manifest.json")
        self.assertEqual(live["activeRelease"], "new")
        self.assertEqual(new_after["status"], "active")
        self.assertEqual(old_after["status"], "superseded")
        self.assertEqual(old_after["supersededBy"], "new")
        self.assertIn("SRX_RELEASE_TAG=new", (self.state / "active-release.env").read_text())
        self.assertIn(
            f"DISTRO_PATH={self.state / 'runtime-distros/new'}",
            (self.state / "active-release.env").read_text(),
        )
        self.assertEqual(live["runtimeDistroPath"], str(self.state / "runtime-distros/new"))
        self.assertEqual(live["schemaVersion"], 2)
        self.assertEqual(live["previousRuntime"]["releaseId"], "old")
        self.assertEqual(
            live["previousRuntime"]["serviceFingerprints"],
            {"service": "fingerprint"},
        )
        self.assertEqual(
            live["previousRuntime"]["runtimeDistroPath"],
            str(self.state / "runtime-distros/old"),
        )
        self.assertTrue((self.state / "runtime-distros/new").is_dir())

    def test_direct_activation_is_rejected_before_state_mutation(self) -> None:
        self.manifest("candidate", "sha256:expected", "candidate")
        with mock.patch.dict(os.environ, {"SRX_RELEASE_CONVERGENCE_INTERNAL": ""}):
            with self.assertRaisesRegex(SystemExit, "direct release activation is prohibited"):
                release_state.command_activate(
                    SimpleNamespace(state=str(self.state), release="candidate")
                )
        self.assertFalse((self.state / "live-stack.json").exists())

    def test_image_drift_rejects_activation_without_writing_live_receipt(self) -> None:
        self.manifest("candidate", "sha256:expected", "candidate")
        with mock.patch.object(release_state, "inspect_image", return_value=("sha256:actual", "")):
            with self.assertRaisesRegex(SystemExit, "image drift"):
                release_state.command_activate(SimpleNamespace(state=str(self.state), release="candidate"))
        self.assertFalse((self.state / "live-stack.json").exists())

    def test_activation_rejects_a_pre_boundary_target_after_boundary_activation(self) -> None:
        old = self.manifest("old", "sha256:old", "active")
        candidate = self.manifest("candidate", "sha256:candidate", "candidate")
        release_state.atomic_json(
            self.state / "live-stack.json",
            {
                "activeRelease": "old",
                "manifestPath": str(self.state / "releases/old/manifest.json"),
            },
        )
        with (
            mock.patch.object(
                release_state,
                "source_has_clinical_request_boundary",
                side_effect=lambda source: source == old["sourceRevision"],
            ),
            self.assertRaisesRegex(SystemExit, "clinical-request boundary"),
        ):
            release_state.command_activate(
                SimpleNamespace(state=str(self.state), release="candidate")
            )

        self.assertEqual(candidate["status"], "candidate")


class ReleaseLifecycleTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="srx-release-lifecycle-test-")
        self.state = Path(self.temporary.name)
        self.release = "candidate"
        self.manifest_path = self.state / "releases" / self.release / "manifest.json"
        release_state.atomic_json(
            self.manifest_path,
            {
                "releaseId": self.release,
                "status": "candidate",
                "buildUnits": {},
            },
        )

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def record(self, status: str, **values: object) -> None:
        release_state.command_lifecycle(
            SimpleNamespace(
                state=str(self.state),
                release=self.release,
                status=status,
                source_head=values.get("source_head"),
                gate=values.get("gate"),
                exit_code=values.get("exit_code"),
            )
        )

    def test_build_only_records_an_inert_candidate(self) -> None:
        self.record("build_only", source_head="source")
        manifest = release_state.read_json(self.manifest_path)
        self.assertEqual(manifest["status"], "candidate")
        self.assertEqual(manifest["lifecycle"]["status"], "build_only")
        self.assertEqual(manifest["lifecycleHistory"][0]["sourceHead"], "source")

    def test_ready_requires_active_release_and_preserves_history(self) -> None:
        self.record("deploying", source_head="source")
        with self.assertRaisesRegex(SystemExit, "requires an active release"):
            self.record("ready", source_head="source")
        manifest = release_state.read_json(self.manifest_path)
        manifest["status"] = "active"
        release_state.atomic_json(self.manifest_path, manifest)
        self.record("ready", source_head="source")
        manifest = release_state.read_json(self.manifest_path)
        self.assertEqual(
            [event["status"] for event in manifest["lifecycleHistory"]],
            ["deploying", "ready"],
        )

    def test_failure_records_exact_gate_and_exit(self) -> None:
        self.record("failed", gate="provenance", exit_code=23)
        lifecycle = release_state.read_json(self.manifest_path)["lifecycle"]
        self.assertEqual(lifecycle["gate"], "provenance")
        self.assertEqual(lifecycle["exitCode"], 23)


class ReleaseObservationTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="srx-release-observe-test-")
        self.root = Path(self.temporary.name)
        self.state = self.root / "state"
        self.manifest_path = self.state / "releases/current/manifest.json"
        release_state.atomic_json(
            self.manifest_path,
            {
                "releaseId": "current",
                "sourceRevision": "source",
                "buildUnits": {
                    "frontend": {
                        "image": "srx-his/frontend:current",
                        "imageId": "sha256:frontend",
                        "originRelease": "previous",
                        "action": "reuse",
                    }
                },
            },
        )
        release_state.atomic_json(
            self.state / "live-stack.json",
            {
                "activeRelease": "current",
                "sourceRevision": "source",
                "manifestPath": str(self.manifest_path),
            },
        )
        self.args = SimpleNamespace(
            state=str(self.state),
            compose_config=None,
            container=["frontend-id"],
            repo=str(self.root),
            fail_on_drift=True,
        )

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def observe(self, image_id: str) -> None:
        services = {
            "frontend": {
                "containerId": "frontend-id",
                "image": "srx-his/frontend:previous",
                "imageId": image_id,
                "status": "running",
                "health": "healthy",
                "exitCode": 0,
                "restartCount": 0,
            }
        }
        with (
            mock.patch.object(release_state, "observed_services", return_value=services),
            mock.patch.object(release_state, "run", return_value="source"),
        ):
            release_state.command_observe(self.args)

    def test_reused_origin_tag_with_active_manifest_image_id_is_current(self) -> None:
        self.observe("sha256:frontend")

    def test_reused_origin_tag_with_different_image_id_is_drift(self) -> None:
        with self.assertRaises(SystemExit):
            self.observe("sha256:other")


class DeploymentSelectionTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="srx-deployment-plan-test-")
        self.state = Path(self.temporary.name)
        self.runtime = self.state / "runtime-distros/candidate"
        self.runtime.mkdir(parents=True)
        (self.runtime / "a.conf").write_text("one\n", encoding="utf-8")
        self.manifest_path = self.state / "releases/candidate/manifest.json"
        self.manifest = {
            "releaseId": "candidate",
            "sourceRevision": "source",
            "status": "active",
            "runtimeDistroPath": str(self.runtime),
            "distroPath": str(self.runtime),
            "buildUnits": {
                "unit": {"imageId": "sha256:unit"},
            },
        }
        self.config_path = self.state / "compose.json"
        self.config = {
            "services": {
                "a": {
                    "image": "srx-his/unit:candidate",
                    "build": {"context": "/changing/build/context"},
                    "environment": {"PASSWORD": "first", "MODE": "one"},
                    "volumes": [
                        {"type": "bind", "source": str(self.runtime / "a.conf"), "target": "/a"}
                    ],
                },
                "b": {"image": "postgres:17", "environment": {"MODE": "one"}},
            }
        }
        release_state.atomic_json(self.manifest_path, self.manifest)
        release_state.atomic_json(self.config_path, self.config)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def plan(
        self,
        previous: dict[str, object],
        current: dict[str, dict[str, object]] | None = None,
    ) -> dict[str, object]:
        release_state.atomic_json(
            self.state / "live-stack.json",
            {
                "activeRelease": "candidate",
                "manifestPath": str(self.manifest_path),
                "runtimeDistroPath": str(self.runtime),
                "previousRuntime": previous,
            },
        )
        output = self.state / "deployment-plan.json"
        current = current or {
            "a": {"containerId": "a-id", "status": "running", "health": None},
            "b": {"containerId": "b-id", "status": "running", "health": None},
        }
        with mock.patch.object(release_state, "observed_services", return_value=current):
            release_state.command_deployment_plan(
                SimpleNamespace(
                    state=str(self.state),
                    compose_config=str(self.config_path),
                    output=str(output),
                    container=["a-id", "b-id"],
                )
            )
        return release_state.read_json(output)

    def test_healthy_container_on_a_stale_image_is_recreated(self) -> None:
        """A container left on an older release's image must not be reused.

        An earlier deployment can fail before recreating a service. Its
        fingerprint is unchanged and the container is healthy, so neither the
        fingerprint comparison nor the unusable test sees it, and the drift
        survives every later release until the running image is compared.
        """
        fingerprints = release_state.service_fingerprints(self.manifest, self.config)
        plan = self.plan(
            {
                "releaseId": "previous",
                "serviceFingerprints": fingerprints,
                "services": {
                    "a": {"containerId": "a-id"},
                    "b": {"containerId": "b-id"},
                },
            },
            {
                "a": {
                    "containerId": "a-id",
                    "status": "running",
                    "health": None,
                    "image": "srx-his/unit:an-older-release",
                },
                "b": {
                    "containerId": "b-id",
                    "status": "running",
                    "health": None,
                    "image": "postgres:17",
                },
            },
        )
        self.assertEqual(plan["mode"], "selective")
        self.assertIn("a", plan["recreate"])
        self.assertNotIn("a", plan["reuse"])
        self.assertIn("b", plan["reuse"])
        self.assertEqual(plan["reason"], "image-drift")

    def test_exact_runtime_selects_zero_recreation_and_excludes_build_metadata(self) -> None:
        fingerprints = release_state.service_fingerprints(self.manifest, self.config)
        changed_secret = json.loads(json.dumps(self.config))
        changed_secret["services"]["a"]["build"]["context"] = "/another/context"
        self.assertEqual(
            fingerprints,
            release_state.service_fingerprints(self.manifest, changed_secret),
        )
        plan = self.plan(
            {
                "releaseId": "previous",
                "serviceFingerprints": fingerprints,
                "services": {
                    "a": {"containerId": "a-id"},
                    "b": {"containerId": "b-id"},
                },
            }
        )
        self.assertEqual(plan["mode"], "selective")
        self.assertEqual(plan["recreate"], [])
        self.assertEqual(plan["reuse"], ["a", "b"])

        changed_secret["services"]["a"]["environment"]["PASSWORD"] = "second"
        self.assertNotEqual(
            fingerprints["a"],
            release_state.service_fingerprints(self.manifest, changed_secret)["a"],
        )

    def test_one_mounted_input_change_selects_only_its_service(self) -> None:
        fingerprints = release_state.service_fingerprints(self.manifest, self.config)
        (self.runtime / "a.conf").write_text("two\n", encoding="utf-8")
        plan = self.plan(
            {
                "releaseId": "previous",
                "serviceFingerprints": fingerprints,
                "services": {
                    "a": {"containerId": "a-id"},
                    "b": {"containerId": "b-id"},
                },
            }
        )
        self.assertEqual(plan["mode"], "selective")
        self.assertEqual(plan["recreate"], ["a"])
        self.assertEqual(plan["reuse"], ["b"])

    def test_reselected_release_recreates_services_bound_into_its_replaced_tree(self) -> None:
        """Activation replaces the runtime tree even for the running release.

        A reused container would keep its bind mount on the deleted tree and
        see empty directories, although its fingerprint is unchanged.
        """
        fingerprints = release_state.service_fingerprints(self.manifest, self.config)
        previous = {
            "releaseId": "candidate",
            "serviceFingerprints": fingerprints,
            "services": {
                "a": {"containerId": "a-id"},
                "b": {"containerId": "b-id"},
            },
        }
        other_tree = self.plan({**previous, "runtimeDistroPath": str(self.state / "runtime-distros/old")})
        self.assertEqual(other_tree["recreate"], [])
        replaced = self.plan({**previous, "runtimeDistroPath": str(self.runtime)})
        self.assertEqual(replaced["mode"], "selective")
        self.assertEqual(replaced["reason"], "runtime-tree-replaced")
        self.assertEqual(replaced["recreate"], ["a"])
        self.assertEqual(replaced["reuse"], ["b"])

    def test_stopped_long_runner_is_recreated_while_completed_one_shot_is_reused(self) -> None:
        self.config["services"]["a"]["restart"] = "unless-stopped"
        self.config["services"]["b"]["restart"] = "no"
        release_state.atomic_json(self.config_path, self.config)
        fingerprints = release_state.service_fingerprints(self.manifest, self.config)
        plan = self.plan(
            {
                "releaseId": "previous",
                "serviceFingerprints": fingerprints,
                "services": {
                    "a": {"containerId": "a-id"},
                    "b": {"containerId": "b-id"},
                },
            },
            {
                "a": {
                    "containerId": "a-id",
                    "status": "exited",
                    "health": None,
                    "exitCode": 137,
                },
                "b": {
                    "containerId": "b-id",
                    "status": "exited",
                    "health": None,
                    "exitCode": 0,
                },
            },
        )
        self.assertEqual(plan["mode"], "selective")
        self.assertEqual(plan["recreate"], ["a"])
        self.assertEqual(plan["reuse"], ["b"])

    def test_running_healthy_service_with_restart_history_is_reused(self) -> None:
        fingerprints = release_state.service_fingerprints(self.manifest, self.config)
        plan = self.plan(
            {
                "releaseId": "previous",
                "serviceFingerprints": fingerprints,
                "services": {
                    "a": {"containerId": "a-id"},
                    "b": {"containerId": "b-id"},
                },
            },
            {
                "a": {
                    "containerId": "a-id",
                    "status": "running",
                    "health": "healthy",
                    "restartCount": 1,
                },
                "b": {
                    "containerId": "b-id",
                    "status": "running",
                    "health": "healthy",
                    "restartCount": 0,
                },
            },
        )
        self.assertEqual(plan["mode"], "selective")
        self.assertEqual(plan["reason"], "exact-fingerprints")
        self.assertEqual(plan["recreate"], [])
        self.assertEqual(plan["reuse"], ["a", "b"])

    def test_legacy_or_drifted_runtime_falls_back_to_full(self) -> None:
        legacy = self.plan({"releaseId": "previous"})
        self.assertEqual(legacy["mode"], "full")
        self.assertEqual(legacy["reason"], "legacy-or-unobserved-runtime")
        self.assertEqual(legacy["recreate"], ["a", "b"])

    def test_reused_runtime_artifacts_copy_verified_release_distro_without_docker(self) -> None:
        source = self.state / "releases/old/distro"
        destination = self.state / "releases/new/distro"
        modules = source / "binaries/openmrs/modules"
        modules.mkdir(parents=True)
        module = modules / "fixture.omod"
        module.write_bytes(b"fixture-omod")
        digest = hashlib.sha256(module.read_bytes()).hexdigest()
        (modules / "OMOD_SHA256SUMS").write_bytes(
            f"{digest}  fixture.omod\n".encode("ascii")
        )
        (source / "reuse-sentinel").write_text("preserved\n", encoding="utf-8")
        environment = dict(os.environ)
        environment["SRX_STATE_ROOT"] = self.state.as_posix()
        if os.name == "nt":
            helper_bin = Path(self.temporary.name) / "bin"
            helper_bin.mkdir(exist_ok=True)
            rsync = helper_bin / "rsync"
            rsync.write_text(
                "#!/usr/bin/env bash\n"
                "set -euo pipefail\n"
                "while [ \"$#\" -gt 2 ]; do shift; done\n"
                "source=${1%/}\n"
                "destination=${2%/}\n"
                "cp -a \"$source/.\" \"$destination/\"\n"
                "rm -rf \"$destination/openmrs/initializer_config\"\n",
                encoding="utf-8",
                newline="\n",
            )
            rsync.chmod(0o755)
            environment["PATH"] = str(helper_bin) + os.pathsep + environment.get("PATH", "")

        result = subprocess.run(
            [
                os.environ.get("SRX_BASH_BIN", "bash"),
                (ROOT / "tools/export-runtime-artifacts.sh").as_posix(),
                "image-must-not-be-used",
                destination.as_posix(),
                source.as_posix(),
            ],
            cwd=ROOT,
            env=environment,
            check=True,
            text=True,
            capture_output=True,
        )

        self.assertIn("reused release distro: 1 OMODs", result.stdout)
        self.assertEqual((destination / "reuse-sentinel").read_text(), "preserved\n")
        self.assertEqual((source / "reuse-sentinel").read_text(), "preserved\n")
        self.assertEqual(
            (destination / "binaries/openmrs/modules/fixture.omod").read_bytes(),
            b"fixture-omod",
        )
        ozone_initializer = (
            ROOT / "ozone/ozone/distro/configs/openmrs/initializer_config"
        )
        final_initializer = destination / "configs/openmrs/initializer_config"
        for source_file in ozone_initializer.rglob("*"):
            if not source_file.is_file() or source_file.name == ".gitkeep":
                continue
            relative = source_file.relative_to(ozone_initializer)
            component, *component_relative = relative.parts
            packaged = final_initializer / component / "02_ozone-distro"
            packaged = packaged.joinpath(*component_relative)
            unprefixed = final_initializer / relative
            if component == "ocl":
                # Merged into the canonical bundle; a raw copy would import twice.
                self.assertFalse(
                    packaged.exists(),
                    f"raw Ozone OCL archive exported: {relative}",
                )
            else:
                self.assertEqual(packaged.read_bytes(), source_file.read_bytes())
            self.assertFalse(
                unprefixed.exists(),
                f"unprefixed Ozone Initializer shadow: {relative}",
            )

    def test_egyptian_hierarchy_preflight_preserves_unlinked_patients_and_refuses_links(self) -> None:
        wrapper = (ROOT / "deploy/srx-compose.sh").read_text(encoding="utf-8")
        start = wrapper.index("  native_address_hierarchy_target() {\n")
        end = wrapper.index("  converge_release_compose() {\n", start)
        functions = wrapper[start:end]
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "deploy").mkdir()
            (root / "deploy/srx-compose.sh").write_text(
                '#!/usr/bin/env bash\ncase "$1" in ps) echo mysql ;; exec) echo "-- native backup" ;; esac\n',
                encoding="utf-8",
            )
            script = (
                "set -euo pipefail\n"
                f"{functions}"
                'native_address_hierarchy_target() { echo "$SRX_TARGET_ROOT"; }\n'
                'native_address_hierarchy_state() { echo "$SRX_STATE"; }\n'
                'release_service_recreate() { return 0; }\n'
                'REPO_ROOT=$1 STATE_ROOT=$1 SRX_COLD_START=0\n'
                'verify_native_address_hierarchy_transition\n'
            )
            for target, state, reason in (
                ("مصر", "3|1|0|0|1|406", "retained-address-state"),
                ("مصر", "3|0|1|0|1|406", "retained-address-state"),
                ("Cambodia", "0|0|0|1|0|393", "incompatible-cambodian-rollback"),
            ):
                result = subprocess.run(
                    ["bash", "-c", script, "fixture", str(root)],
                    env={**os.environ, "SRX_TARGET_ROOT": target, "SRX_STATE": state},
                    text=True, capture_output=True, check=False,
                )
                self.assertNotEqual(0, result.returncode)
                self.assertIn(reason, result.stderr)
                self.assertFalse((root / "manual-backups").exists())

            allowed = subprocess.run(
                ["bash", "-c", script, "fixture", str(root)],
                env={**os.environ, "SRX_TARGET_ROOT": "مصر", "SRX_STATE": "3|0|0|0|1|406"},
                text=True, capture_output=True, check=False,
            )
            self.assertEqual(0, allowed.returncode, allowed.stderr)
            self.assertIn("SRX_ADDRESS_HIERARCHY=BACKED_UP", allowed.stdout)
            self.assertEqual(1, len(list((root / "manual-backups").glob("*.sql.gz"))))

    def test_openmrs_readiness_restarts_once_to_register_first_start_servlets(self) -> None:
        # OpenMRS's first start on an empty database cannot register module
        # servlets (OAuth2 login); one restart registers them (HIS-0020 D209).
        wrapper = (ROOT / "deploy/srx-compose.sh").read_text(encoding="utf-8")
        start = wrapper.index("  openmrs_oauth2login_status() {\n")
        ready = wrapper.index("  ensure_openmrs_ready() {\n")
        end = wrapper.index("\n  }\n", ready) + len("\n  }\n")
        function = wrapper[start:end]

        def run(probe_codes: list[str], cold: str = "1") -> subprocess.CompletedProcess:
            with tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                (root / "deploy").mkdir()
                (root / "tools").mkdir()
                (root / "probes").write_text("\n".join(probe_codes) + "\n", encoding="utf-8")
                (root / "tools/wait-openmrs-initialization.sh").write_text(
                    'echo WAIT >> "$(dirname "$0")/../calls"\n', encoding="utf-8"
                )
                (root / "deploy/srx-compose.sh").write_text(
                    'root="$(dirname "$0")/.."\n'
                    'case "$1" in\n'
                    '  restart) echo "RESTART $2" >> "$root/calls" ;;\n'
                    '  exec) code="$(head -n1 "$root/probes")"; sed -i 1d "$root/probes"; printf %s "$code" ;;\n'
                    'esac\n',
                    encoding="utf-8",
                )
                script = (
                    "set -euo pipefail\n"
                    "verify_native_address_hierarchy_ready() { :; }\n"
                    f"{function}"
                    f"REPO_ROOT=$1 SRX_COLD_START={cold}\n"
                    "set +e\n"
                    "ensure_openmrs_ready\n"
                    "status=$?\n"
                    "set -e\n"
                    'echo "GATE_STATUS=$status"\n'
                    'cat "$1/calls"\n'
                )
                return subprocess.run(
                    ["bash", "-c", script, "fixture", str(root)],
                    text=True, capture_output=True, check=False,
                )

        registered = run(["302"])
        self.assertIn("GATE_STATUS=0", registered.stdout, registered.stderr)
        self.assertNotIn("RESTART", registered.stdout)

        first_start = run(["404", "302"])
        self.assertIn("GATE_STATUS=0", first_start.stdout, first_start.stderr)
        self.assertEqual(first_start.stdout.count("RESTART openmrs"), 1)
        self.assertEqual(first_start.stdout.count("WAIT"), 2)

        never = run(["404", "404"])
        self.assertNotIn("GATE_STATUS=0", never.stdout)
        self.assertIn("OPENMRS_WEB_REGISTRATION=FAIL", never.stderr)

        # A normal build keeps pre-D209 behaviour: wait, never restart.
        normal = run(["404"], cold="0")
        self.assertIn("GATE_STATUS=0", normal.stdout, normal.stderr)
        self.assertNotIn("RESTART", normal.stdout)
        self.assertEqual(normal.stdout.count("WAIT"), 1)

    def test_cold_flag_matches_the_application_state(self) -> None:
        # A first start on an empty database takes hours and needs the cold
        # accommodations; a live system must keep normal behaviour. The wrapper
        # refuses a mismatch before any build work (HIS-0020 D210).
        wrapper = (ROOT / "deploy/srx-compose.sh").read_text(encoding="utf-8")
        start = wrapper.index("cold_start_precondition() {\n")
        end = wrapper.index("\n}\n", start) + len("\n}\n")
        function = wrapper[start:end]

        def check(cold: str, volumes: int) -> subprocess.CompletedProcess:
            with tempfile.TemporaryDirectory() as temporary:
                bin_dir = Path(temporary)
                docker = bin_dir / "docker"
                docker.write_text(
                    "#!/usr/bin/env bash\n"
                    f'[ "$1 $2" = "volume ls" ] && seq 1 {volumes} | sed "s/^/volume/"\n',
                    encoding="utf-8",
                )
                docker.chmod(0o755)
                script = (
                    "set -euo pipefail\n"
                    f"{function}"
                    f"COMPOSE_PROJECT_NAME=fixture cold_start={cold}\n"
                    "cold_start_precondition\n"
                )
                return subprocess.run(
                    ["bash", "-c", script],
                    text=True, capture_output=True, check=False,
                    env=dict(os.environ, PATH=f"{bin_dir}:{os.environ['PATH']}"),
                )

        live_cold = check("true", 3)
        self.assertNotEqual(live_cold.returncode, 0)
        self.assertIn("build --cold requires an empty application state", live_cold.stderr)
        empty_normal = check("false", 0)
        self.assertNotEqual(empty_normal.returncode, 0)
        self.assertIn("the application state is empty; a first start needs build --cold", empty_normal.stderr)
        self.assertEqual(check("true", 0).returncode, 0)
        self.assertEqual(check("false", 3).returncode, 0)

        for misuse in (["build", "--build-only", "--cold"], ["build", "--cold", "--build-only"],
                       ["deploy-release", "--cold"], ["up", "--cold"]):
            result = subprocess.run(
                ["bash", str(ROOT / "deploy/srx-compose.sh"), *misuse],
                text=True, capture_output=True, check=False,
            )
            self.assertEqual(result.returncode, 2, (misuse, result.stderr))
            self.assertIn("--cold", result.stderr, misuse)

    def test_sekmet_iam_owns_the_sign_in_autofill(self) -> None:
        # The SEKMET sign-in page pre-fills one protected profile. SEKMET IAM
        # chooses it; the wrapper resolves its username and OpenBao password; the
        # Keycloak theme only renders them on the canonical auth host.
        profiles = ROOT / "tools/sekmet-access-profiles.sh"
        resolved = subprocess.run(
            ["bash", "-c", f'source "{profiles}"; p="$(sekmet_signin_autofill_profile)"; '
                          'printf "%s %s %s" "$p" "$(sekmet_profile_username "$p")" '
                          '"$(sekmet_profile_password_variable "$p")"'],
            text=True, capture_output=True, check=True,
        )
        self.assertEqual(resolved.stdout, "hospital-admin sekmet-50 SEKMET_HOSPITAL_ADMIN_PASSWORD")

        wrapper = (ROOT / "deploy/srx-compose.sh").read_text(encoding="utf-8")
        start = wrapper.index("resolve_signin_autofill() {\n")
        function = wrapper[start:wrapper.index("\n}\n", start) + len("\n}\n")]
        with tempfile.TemporaryDirectory() as temporary:
            secrets = Path(temporary) / "application.env"
            secrets.write_text("SEKMET_TEST_PASSWORD=other\nSEKMET_HOSPITAL_ADMIN_PASSWORD=admin-value\n")
            script = (f'set -euo pipefail\nREPO_ROOT="{ROOT}"\n{function}'
                      f'resolve_signin_autofill "{secrets}"\n'
                      'printf "%s|%s" "$SEKMET_DEMO_LOGIN_USERNAME" "$SEKMET_DEMO_LOGIN_PASSWORD"')
            result = subprocess.run(["bash", "-c", script], text=True, capture_output=True, check=True)
            self.assertEqual(result.stdout, "sekmet-50|admin-value")
            absent = subprocess.run(["bash", "-c", script.replace(str(secrets), f"{temporary}/absent")],
                                    text=True, capture_output=True, check=True)
            self.assertEqual(absent.stdout, "sekmet-50|")
        self.assertIn('resolve_signin_autofill "$local_env_file"', wrapper)

        keycloak = (ROOT / "ozone/ozone-docker-compose/docker-compose-keycloak.yml").read_text(encoding="utf-8")
        for line in ("SEKMET_DEMO_LOGIN_HOST: ${KEYCLOAK_HOSTNAME}",
                     "SEKMET_DEMO_LOGIN_USERNAME: ${SEKMET_DEMO_LOGIN_USERNAME:-}",
                     "SEKMET_DEMO_LOGIN_PASSWORD: ${SEKMET_DEMO_LOGIN_PASSWORD:-}"):
            self.assertIn(line, keycloak)

    def test_skip_content_mode_skips_only_the_dictionary_and_drugs(self) -> None:
        # HIS-0020 D215: `build --skip-content` tests the build without the OCL
        # bundle and the Egyptian drug catalogue. It relaxes the Initializer gates
        # for that mode only and never produces acceptance evidence.
        wrapper = (ROOT / "deploy/srx-compose.sh").read_text(encoding="utf-8")
        start = wrapper.index("apply_content_mode() {\n")
        function = wrapper[start:wrapper.index("\n}\n", start) + len("\n}\n")]
        names = ("SRX_INITIALIZER_DOMAINS", "SRX_INITIALIZER_EXCLUDE_CONCEPTS", "SRX_INITIALIZER_EXCLUDE_DRUGS",
                 "SRX_INITIALIZER_STARTUP_LOAD", "SRX_ODOO_INITIALIZER_EXCLUDE_FILES",
                 "SRX_RELEASE_ACCEPTANCE_ELIGIBLE", "SRX_RELEASE_DEVELOPMENT_MODE")

        def mode(skip: str, **inherited: str) -> dict:
            script = "set -euo pipefail\n" + function + f"skip_content={skip}\napply_content_mode\n" + "".join(
                f'printf "%s=%s\\n" {name} "${{{name}-<unset>}}"\n' for name in names)
            result = subprocess.run(["bash", "-c", script], text=True, capture_output=True, check=True,
                                    env=dict(os.environ, **inherited))
            return dict(line.split("=", 1) for line in result.stdout.splitlines())

        self.assertEqual(mode("true"), {
            "SRX_INITIALIZER_DOMAINS": "!ocl",
            "SRX_INITIALIZER_EXCLUDE_CONCEPTS": "concepts-egyptian-drugs*",
            "SRX_INITIALIZER_EXCLUDE_DRUGS": "drugs-egyptian*",
            "SRX_INITIALIZER_STARTUP_LOAD": "continue_on_error",
            "SRX_ODOO_INITIALIZER_EXCLUDE_FILES": "product_variant/egyptian_drugs.csv",
            "SRX_RELEASE_ACCEPTANCE_ELIGIBLE": "false",
            "SRX_RELEASE_DEVELOPMENT_MODE": "skip-content",
        })
        # A normal build never inherits a skip from its caller's environment.
        leaked = mode("false", SRX_INITIALIZER_DOMAINS="!ocl", SRX_INITIALIZER_STARTUP_LOAD="continue_on_error",
                      SRX_ODOO_INITIALIZER_EXCLUDE_FILES="product_variant/egyptian_drugs.csv",
                      SRX_RELEASE_DEVELOPMENT_MODE="skip-content")
        for name in names[:6]:
            self.assertEqual(leaked[name], "<unset>", name)
        self.assertEqual(leaked["SRX_RELEASE_DEVELOPMENT_MODE"], "<unset>")

        for misuse in (["up", "--skip-content"], ["deploy-release", "--skip-content"],
                       ["build", "--build-only", "--skip-content"], ["build", "--skip-content", "--cold"]):
            result = subprocess.run(["bash", str(ROOT / "deploy/srx-compose.sh"), *misuse],
                                    text=True, capture_output=True, check=False)
            self.assertEqual(result.returncode, 2, (misuse, result.stderr))
            self.assertIn("--skip-content", result.stderr, misuse)

        # The mode reaches OpenMRS through Initializer's native runtime properties
        # and Odoo through its initializer; unset, both load everything.
        openmrs = (ROOT / "ozone/ozone-docker-compose/docker-compose-openmrs.yml").read_text(encoding="utf-8")
        for line in ('OMRS_EXTRA_INITIALIZER_STARTUP_LOAD: "${SRX_INITIALIZER_STARTUP_LOAD:-fail_on_error}"',
                     'OMRS_EXTRA_INITIALIZER_DOMAINS: "${SRX_INITIALIZER_DOMAINS:-}"',
                     'OMRS_EXTRA_INITIALIZER_EXCLUDE_CONCEPTS: "${SRX_INITIALIZER_EXCLUDE_CONCEPTS:-}"',
                     'OMRS_EXTRA_INITIALIZER_EXCLUDE_DRUGS: "${SRX_INITIALIZER_EXCLUDE_DRUGS:-}"'):
            self.assertIn(line, openmrs)
        odoo = (ROOT / "ozone/ozone-docker-compose/docker-compose-odoo.yml").read_text(encoding="utf-8")
        self.assertIn("- INITIALIZER_EXCLUDE_FILES=${SRX_ODOO_INITIALIZER_EXCLUDE_FILES:-}", odoo)
        conf = (ROOT / "erp/odoo-docker/resources/odoo.conf").read_text(encoding="utf-8")
        self.assertIn("initializer_exclude_files = ${INITIALIZER_EXCLUDE_FILES}", conf)

        import ast
        source = (ROOT / "erp/odoo-initializer/odoo_initializer/utils/data_files_utils.py").read_text(encoding="utf-8")
        node = next(item for item in ast.parse(source).body
                    if isinstance(item, ast.FunctionDef) and item.name == "excluded_file")
        namespace: dict = {}
        exec(compile(ast.fix_missing_locations(ast.Module(body=[ast.Import(names=[ast.alias(name="fnmatch"), ast.alias(name="os")]), node], type_ignores=[])),
                     "excluded_file", "exec"), namespace)
        excluded = namespace["excluded_file"]
        self.assertTrue(excluded("/mnt/odoo_config", "/mnt/odoo_config/product_variant/egyptian_drugs.csv",
                                 ["product_variant/egyptian_drugs.csv"]))
        self.assertFalse(excluded("/mnt/odoo_config", "/mnt/odoo_config/product_variant/drugs.csv",
                                  ["product_variant/egyptian_drugs.csv"]))
        self.assertFalse(excluded("/mnt/odoo_config", "/mnt/odoo_config/product_variant/egyptian_drugs.csv", []))

    def test_skip_content_wait_tolerates_csv_errors_but_not_module_failures(self) -> None:
        # HIS-0020 D215: in skip-content mode content that references a skipped
        # concept is reported, not fatal; a module start failure still is.
        waiter = (ROOT / "tools/wait-openmrs-initialization.sh").read_text(encoding="utf-8")
        start = waiter.index("has_module_startup_error() {\n")
        function = waiter[start:waiter.index("\n}\n", start) + len("\n}\n")]
        self.assertIn('"${SRX_INITIALIZER_STARTUP_LOAD:-fail_on_error}"', waiter)

        def error(log: str, skip: str) -> int:
            with tempfile.TemporaryDirectory() as temporary:
                docker = Path(temporary) / "docker"
                docker.write_text("#!/usr/bin/env bash\nprintf '%s\\n' \"$SRX_FAKE_LOG\"\n", encoding="utf-8")
                docker.chmod(0o755)
                env = dict(os.environ, PATH=f"{temporary}:{os.environ['PATH']}", SRX_FAKE_LOG=log)
                if skip:
                    env["SRX_INITIALIZER_STARTUP_LOAD"] = skip
                return subprocess.run(["bash", "-c", function + "cid=fixture\nhas_module_startup_error\n"],
                                      env=env, check=False).returncode

        csv_error = "BEGINNING OF CSV FILE ERROR SUMMARY"
        module_error = "Error while trying to start module: initializer"
        self.assertEqual(error(csv_error, ""), 0)
        self.assertNotEqual(error(csv_error, "continue_on_error"), 0)
        self.assertEqual(error(module_error, "continue_on_error"), 0)
        self.assertEqual(error(module_error, ""), 0)

    def test_cold_convergence_leaves_held_eips_out_of_compose(self) -> None:
        # A held EIP depends on a healthy OpenMRS. Scaled to zero it is still
        # part of `up`, which fails once a first start's long import marks
        # OpenMRS unhealthy. Under build --cold it is left out; a normal build
        # keeps scaling it to zero (HIS-0020 D210).
        wrapper = (ROOT / "deploy/srx-compose.sh").read_text(encoding="utf-8")
        start = wrapper.index("  converge_release_compose() {\n")
        end = wrapper.index("\n  }\n", start) + len("\n  }\n")
        function = wrapper[start:end]

        def first_up(cold: str) -> str:
            with tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                (root / "deploy").mkdir()
                (root / "deploy/srx-compose.sh").write_text(
                    'case "$1" in\n'
                    '  config) printf "%s\\n" openmrs eip-odoo-openmrs odoo ;;\n'
                    '  up) echo "UP $*" >> "$(dirname "$0")/../calls" ;;\n'
                    'esac\n',
                    encoding="utf-8",
                )
                script = (
                    "set -euo pipefail\n"
                    "verify_native_address_hierarchy_transition() { :; }\n"
                    f"{function}"
                    f"REPO_ROOT=$1 deployment_plan_mode=full release_tag=fixture SRX_COLD_START={cold}\n"
                    "eip_hold_args=(--scale eip-odoo-openmrs=0)\n"
                    "converge_release_compose\n"
                    'cat "$1/calls"\n'
                )
                result = subprocess.run(
                    ["bash", "-c", script, "fixture", str(root)],
                    text=True, capture_output=True, check=False,
                )
            return next(line for line in result.stdout.splitlines() if line.startswith("UP "))

        cold = first_up("1")
        self.assertIn(" openmrs", cold)
        self.assertIn(" odoo", cold)
        self.assertNotIn("eip-odoo-openmrs", cold)
        self.assertNotIn("--scale", cold)
        normal = first_up("0")
        self.assertIn("--scale eip-odoo-openmrs=0", normal)
        self.assertNotIn(" odoo", normal.replace("eip-odoo-openmrs", ""))

    def test_authority_readback_runs_after_the_managed_profiles_exist(self) -> None:
        # The Authority verifier reads a role back from an ordinary user; on an
        # empty realm the first ordinary users are the managed profiles, which
        # themselves need the reconciled Authority organization (attempt eight).
        wrapper = (ROOT / "deploy/srx-compose.sh").read_text(encoding="utf-8")
        sequence = wrapper[wrapper.index("run_deploy_release_step authority-organization-reconciliation"):]
        self.assertLess(
            sequence.index("run_deploy_release_step managed-profile-reconciliation"),
            sequence.index("run_deploy_release_step authority-organization-readback"),
        )
        start = wrapper.index("reconcile_release_authority_organization() {\n")
        reconcile = wrapper[start:wrapper.index("\n}\n", start)]
        self.assertNotIn("verify-sekmet-authority.py", reconcile)
        self.assertIn(
            "authority-organization-readback) printf 'managed-profile-reconciliation' ;;", wrapper
        )

    def test_both_profiles_sign_into_odoo_before_the_cash_desk_opens(self) -> None:
        # Odoo creates an SSO user only at the first sign-in, through the public
        # proxy; the cash desk opens as hospital-admin's Odoo user (D181, D211).
        wrapper = (ROOT / "deploy/srx-compose.sh").read_text(encoding="utf-8")
        sequence = wrapper[wrapper.index("run_deploy_release_step managed-profile-reconciliation"):]
        self.assertLess(
            sequence.index("run_deploy_release_step proxy-restart"),
            sequence.index("run_deploy_release_step managed-profile-sso-signin"),
        )
        self.assertLess(
            sequence.index("run_deploy_release_step managed-profile-sso-signin"),
            sequence.index("run_deploy_release_step odoo-outpatient-cash-reconciliation"),
        )
        start = wrapper.index("signin_release_managed_profiles() {\n")
        signin = wrapper[start:wrapper.index("\n}\n", start)]
        # D217: every SSO application creates its user only at the first
        # sign-in, so both profiles sign into all four of them.
        self.assertIn('seed-sekmet-user.sh" golden-test --sso-signin', signin)
        self.assertIn('seed-sekmet-user.sh" hospital-admin --sso-signin', signin)
        self.assertIn(
            "managed-profile-sso-signin) printf 'managed-profile-reconciliation proxy-restart odoo-state-readback' ;;",
            wrapper,
        )
        self.assertIn(
            "odoo-outpatient-cash-reconciliation) printf 'managed-profile-sso-signin odoo-state-readback' ;;",
            wrapper,
        )
        self.assertIn("managed-profile-sso-signin:mutation", wrapper)
        # READY requires both profiles' native access in every application.
        self.assertIn("managed-profile-access-readback:readback", wrapper)
        self.assertIn(
            "managed-profile-access-readback) printf 'managed-profile-sso-signin' ;;", wrapper
        )
        self.assertLess(
            sequence.index("run_deploy_release_step managed-profile-sso-signin"),
            sequence.index("run_deploy_release_step managed-profile-access-readback"),
        )
        self.assertIn('verify-sekmet-access-profiles.sh" --scope', wrapper)
        self.assertNotIn("odoo-signin", wrapper)

    def test_openbao_setup_state_is_ensured_before_the_environment_loads(self) -> None:
        # HIS-0020 D216: every build and deploy-release restores or verifies
        # OpenBao's tracked setup state before anything reads its secrets.
        wrapper = (ROOT / "deploy/srx-compose.sh").read_text(encoding="utf-8")
        ensure = wrapper.index('deploy/secrets-control.sh" ensure')
        self.assertLess(ensure, wrapper.index('if [ "$command" = secrets ]; then'))
        self.assertLess(ensure, wrapper.index('env_args=('))
        guard = wrapper[wrapper.rindex("\nif ", 0, ensure):ensure]
        self.assertIn('"$command" = build', guard)
        self.assertIn('"$command" = deploy-release', guard)
        self.assertIn('SRX_BUILD_SNAPSHOT:-0}" != 1', guard)

    def test_release_status_never_rewrites_release_fingerprints(self) -> None:
        # HIS-0020 D214: a status query from a newer checkout rewrote the active
        # manifest's fingerprints, failing the golden reset's evidence check.
        wrapper = (ROOT / "deploy/srx-compose.sh").read_text(encoding="utf-8")
        start = wrapper.index('if [ "$command" = release-status ]; then')
        block = wrapper[start:wrapper.index("\nfi\n", start)]
        self.assertIn("release-state.py\" observe", block)
        self.assertNotIn("--compose-config", block)

    def _missing_addons(self, psql_script: str, requested: str) -> subprocess.CompletedProcess:
        entrypoint = (ROOT / "erp/odoo-docker/resources/entrypoint.sh").read_text(encoding="utf-8")
        start = entrypoint.index("missing_addons() {")
        function = entrypoint[start:entrypoint.index("\n}\n", start) + 3]
        with tempfile.TemporaryDirectory() as directory:
            psql = Path(directory) / "psql"
            psql.write_text("#!/usr/bin/env bash\n" + psql_script, encoding="utf-8")
            psql.chmod(0o755)
            script = (
                "set -e\nHOST=db PORT=5432 USER=odoo PASSWORD=x ODOO_DB_NAME=odoo\n"
                + function + '\nmissing_addons "$1"\n'
            )
            return subprocess.run(
                ["bash", "-c", script, "entrypoint", requested],
                env={**os.environ, "PATH": f"{directory}:{os.environ['PATH']}"},
                capture_output=True, text=True,
            )

    def test_odoo_start_installs_only_addons_the_database_lacks(self) -> None:
        # HIS-0020 D222: -i on an installed module re-initializes it and
        # reloads its noupdate data, so every start reset the seeded company
        # to "My Company" in USD and deactivated EGP.
        installed = self._missing_addons(
            'case "$*" in\n'
            '  *"FROM pg_database"*) echo 1 ;;\n'
            '  *to_regclass*) echo t ;;\n'
            '  *ir_module_module*) printf "base\\naccount\\n" ;;\n'
            "esac\n",
            "base,account,srx_hospital_finance",
        )
        self.assertEqual(0, installed.returncode, installed.stderr)
        self.assertEqual("srx_hospital_finance", installed.stdout.strip())
        cold = self._missing_addons('case "$*" in *"FROM pg_database"*) echo "" ;; esac\n', "base,account")
        self.assertEqual(0, cold.returncode, cold.stderr)
        self.assertEqual("base,account", cold.stdout.strip())
        failed = self._missing_addons("exit 2\n", "base")
        self.assertNotEqual(0, failed.returncode)

    def test_odoo_upgrade_reapplies_the_initializer_state_it_overwrites(self) -> None:
        # HIS-0020 D222: an addon upgrade deleted the odoo_initializer-owned
        # OdooBot default and reloaded hr_expense's ad, and checksums kept the
        # Initializer from reapplying them. The receipt write invalidates them.
        wrapper = (ROOT / "deploy/srx-compose.sh").read_text(encoding="utf-8")
        start = wrapper.index('if [ "$odoo_reconciliation_performed" = true ]; then\n    fingerprint=')
        block = wrapper[start:wrapper.index("SRX_ODOO_RECONCILIATION_RECEIPT=PASS", start)]
        for folder in ("setting", "company", "currency", "partner"):
            self.assertIn(f"/mnt/checksums/{folder}/*.checksum", block)
        self.assertLess(block.index("rm -f"), block.index("srx-release-odoo-modules-v2.sha256"))
        readback = wrapper[wrapper.index("verify_release_odoo_setup() {"):]
        readback = readback[:readback.index("\nPY\n")]
        for invariant in ('env.ref("base.EGP")', '"odoobot_state"', "ir_cron_module_update_notification"):
            self.assertIn(invariant, readback)

    def test_release_lifecycle_records_its_service_fingerprints(self) -> None:
        # HIS-0020: once release-status became read-only (D214, landed with
        # D216), no lifecycle step recorded fingerprints, so every later build
        # planned "legacy-or-unobserved-runtime" and recreated all services.
        wrapper = (ROOT / "deploy/srx-compose.sh").read_text(encoding="utf-8")
        step = wrapper.index("run_deploy_release_step runtime-observation")
        self.assertGreater(step, wrapper.index("run_deploy_release_step senaite-current-state"))
        self.assertLess(step, wrapper.index("run_deploy_release_step release-status"))
        start = wrapper.index("observe_release_runtime() {")
        body = wrapper[start:wrapper.index("\n  }\n", start)]
        self.assertIn('release-state.py" observe', body)
        self.assertIn("--compose-config -", body)

    def test_failed_compose_convergence_returns_to_its_gate(self) -> None:
        # run_deploy_release_step runs a gate under set +e and records any
        # non-zero status as a failed lifecycle. A gate that re-enables
        # errexit kills the deployment instead: no SRX_RELEASE_FAILED and a
        # lifecycle left "deploying".
        wrapper = (ROOT / "deploy/srx-compose.sh").read_text(encoding="utf-8")
        start = wrapper.index("  converge_release_compose() {\n")
        end = wrapper.index("\n  }\n", start) + len("\n  }\n")
        function = wrapper[start:end]
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "deploy").mkdir()
            (root / "deploy/srx-compose.sh").write_text(
                'case "$1" in up) exit 1 ;; *) exit 0 ;; esac\n', encoding="utf-8"
            )
            script = (
                "set -euo pipefail\n"
                "verify_native_address_hierarchy_transition() { :; }\n"
                f"{function}"
                "REPO_ROOT=$1 deployment_plan_mode=full release_tag=fixture\n"
                "eip_hold_args=()\n"
                "set +e\n"
                "converge_release_compose\n"
                "status=$?\n"
                "set -e\n"
                'echo "GATE_STATUS=$status"\n'
            )
            result = subprocess.run(
                ["bash", "-c", script, "fixture", str(root)],
                text=True,
                capture_output=True,
                check=False,
            )
        self.assertIn("SRX_FIRST_UP_INCOMPLETE", result.stderr)
        self.assertIn("GATE_STATUS=1", result.stdout, result.stderr)

    def test_wrapper_owns_default_build_to_ready_sequence(self) -> None:
        wrapper = (Path(__file__).resolve().parents[1] / "deploy/srx-compose.sh").read_text(
            encoding="utf-8"
        )
        self.assertIn(
            'grep -Fxq "$service" || return 1',
            wrapper,
        )
        build_deploy_dispatch = wrapper.index(
            'bash "$snapshot/deploy/srx-compose.sh" deploy-release-internal "$release_tag"'
        )
        self.assertGreater(
            wrapper.index("run_release_step snapshot-cleanliness", build_deploy_dispatch),
            build_deploy_dispatch,
        )
        self.assertIn('if [ "${2:-}" = --build-only ]', wrapper)
        self.assertIn("--status build_only", wrapper)
        self.assertIn('deploy_lifecycle --status deploying --source-head', wrapper)
        self.assertIn('deploy_lifecycle --status ready --source-head', wrapper)
        self.assertNotIn("SRX_BUILD_SOURCE_ADVANCED", wrapper)
        self.assertNotIn("SRX_RELEASE_READY_SOURCE_ADVANCED", wrapper)
        self.assertNotIn("source-advanced-before-activation", wrapper)
        self.assertNotIn("source-advanced-after-activation", wrapper)
        git_trust_start = wrapper.index('git_config_index="${GIT_CONFIG_COUNT:-0}"')
        self.assertIn(
            'printf -v "GIT_CONFIG_KEY_${git_config_index}" \'%s\' safe.directory',
            wrapper,
        )
        self.assertIn(
            'printf -v "GIT_CONFIG_VALUE_${git_config_index}" \'%s\' "$REPO_ROOT"',
            wrapper,
        )
        self.assertIn('GIT_CONFIG_COUNT=$((10#$git_config_index + 1))', wrapper)
        self.assertLess(git_trust_start, wrapper.index('git -C "$REPO_ROOT"'))
        self.assertNotIn("git config --global", wrapper)
        self.assertNotIn("safe.directory=*", wrapper)
        self.assertNotIn("HOME=/root", wrapper)
        self.assertIn("ps -a --status created --services", wrapper)
        self.assertIn("sed -e '/^[[:space:]]*$/d'", wrapper)
        self.assertIn("SRX_COMPOSE_CONVERGENCE=SKIP reason=no-created-services", wrapper)
        self.assertIn("SRX_COMPOSE_CONVERGENCE=TARGETED services=", wrapper)
        self.assertIn('print("\\n".join', wrapper)
        self.assertNotIn('print("\\\\n".join', wrapper)
        self.assertEqual(
            wrapper.count("up -d --pull never --force-recreate --remove-orphans"),
            1,
        )
        self.assertIn("run_deploy_release_step managed-profile-reconciliation", wrapper)
        self.assertIn("reconcile_release_odoo_outpatient_cash()", wrapper)
        self.assertIn("SRX_OUTPATIENT_CASH_ACTIVATION=PASS", wrapper)
        self.assertIn("config.with_user(actor).open_ui()", wrapper)
        self.assertIn("env.cr.commit()", wrapper)
        self.assertIn("--deployment-test", wrapper)
        self.assertIn("deployment_test_gate_dependencies()", wrapper)
        self.assertIn("record_deployment_test_gate()", wrapper)
        self.assertIn("SRX_DEPLOYMENT_TEST_GATE=", wrapper)
        self.assertIn("BLOCKED_BY=", wrapper)
        self.assertIn("SRX_DEPLOYMENT_TEST_LEDGER", wrapper)
        self.assertIn("backup-lifecycle-resume", wrapper)
        ledger_start = wrapper.index("initialize_deployment_test_ledger()")
        ledger_end = wrapper.index("\n}\n\nfinalize_deployment_test_ledger()", ledger_start)
        ledger_body = wrapper[ledger_start:ledger_end]
        self.assertIn("  (\n    umask 077", ledger_body)
        self.assertNotIn("\n  umask 077", ledger_body)
        self.assertIn('deploy_lifecycle --status failed --source-head', wrapper)
        self.assertIn('deploy_lifecycle --status ready --source-head', wrapper)
        self.assertIn('exit "$status"', wrapper)
        for profile in ("golden-test", "hospital-admin"):
            calls = wrapper.count(f'seed-sekmet-user.sh" {profile}')
            signins = wrapper.count(f'seed-sekmet-user.sh" {profile} --sso-signin')
            self.assertEqual((calls - signins, signins), (1, 1))
        self.assertIn("run --rm --no-deps", wrapper)
        self.assertIn(
            '-e "ADDONS_LIST=$addons" odoo -u "$addons" --stop-after-init', wrapper
        )
        entrypoint = (
            Path(__file__).resolve().parents[1]
            / "erp/odoo-docker/resources/entrypoint.sh"
        ).read_text(encoding="utf-8")
        self.assertIn('ADDON_ARGS=(-i "$MISSING_ADDONS")', entrypoint)
        self.assertIn('odoo_reconcile_log="$(mktemp', wrapper)
        self.assertIn("SRX_ODOO_RECONCILIATION_FATAL", wrapper)
        self.assertIn("Failed to load registry", wrapper)
        self.assertIn("Failed to initialize database", wrapper)
        self.assertIn('"schemaVersion": 2', wrapper)
        self.assertNotIn("SRX_PREPARE_ODOO_INITIALIZER", wrapper)
        self.assertNotIn("from odoo.addons.odoo_initializer.activator import start_init", wrapper)
        self.assertNotIn("start_init(env.cr)", wrapper)
        self.assertIn("verify_release_odoo_modules_installed()", wrapper)
        self.assertIn("SRX_ODOO_SELECTED_MODULES=PASS", wrapper)
        self.assertIn("missing or non-installed selected Odoo addons", wrapper)
        self.assertIn("SRX_ODOO_OAUTH_PROVIDER=PASS", wrapper)
        self.assertIn("canonical Keycloak OAuth provider endpoints are not converged", wrapper)
        self.assertIn("run_release_odoo_shell()", wrapper)
        self.assertIn("--entrypoint /bin/bash", wrapper)
        self.assertIn("envsubst < /etc/properties/odoo.conf > /etc/odoo/odoo.conf", wrapper)
        self.assertIn('initializer_files=("$INITIALIZER_DATA_FILES_PATH"/**/*.csv)', wrapper)
        self.assertIn('envsubst < "$initializer_file" | sponge "$initializer_file"', wrapper)
        self.assertLess(
            wrapper.index('initializer_files=("$INITIALIZER_DATA_FILES_PATH"/**/*.csv)'),
            wrapper.index("exec python3 /opt/odoo/odoo-bin shell"),
        )
        self.assertIn("exec python3 /opt/odoo/odoo-bin shell", wrapper)
        self.assertNotIn('ODOO_DB_NAME=$ODOO_DATABASE', wrapper)
        self.assertIn('tools/reconcile-sekmet-authority.py', wrapper)
        self.assertIn('--apply --accept-digest "$authority_digest"', wrapper)
        self.assertIn('tools/verify-sekmet-authority.py', wrapper)
        self.assertIn('reconcile_release_managed_profiles "$REPO_ROOT"', wrapper)
        self.assertEqual(
            release_state.LIFECYCLE_STATUSES,
            ("build_only", "deploying", "failed", "ready"),
        )
        self.assertIn('bash "$REPO_ROOT/tools/srx-gc.sh" post-build --lock-held', wrapper)
        self.assertNotIn('bash "$snapshot/tools/srx-gc.sh" post-build --lock-held', wrapper)
        self.assertNotIn('current-units', wrapper)
        self.assertIn("--set '*.output=type=cacheonly'", wrapper)
        self.assertNotIn("cache-mark", wrapper)
        self.assertIn('cache-capture --lock-held', wrapper)
        self.assertIn('cache-finalize --lock-held', wrapper)
        self.assertIn('bake_cache_targets+=("$target")', wrapper)
        self.assertIn('compose_cache_targets+=("$target")', wrapper)
        self.assertIn('for planned_action in build reuse', wrapper)
        self.assertIn('build|build-check|config)', wrapper)
        self.assertIn('--action reuse', wrapper)
        self.assertIn('runtime_artifacts_reuse_distro="$STATE_ROOT/releases/', wrapper)
        self.assertIn('"$runtime_artifacts_reuse_distro"', wrapper)
        artifact_export = (
            Path(__file__).resolve().parents[1] / "tools/export-runtime-artifacts.sh"
        ).read_text(encoding="utf-8")
        self.assertIn('reuse_from="${3:-}"', artifact_export)
        self.assertIn('cp -a "$reuse_from/." "$staging/"', artifact_export)
        self.assertIn("reused release distro:", artifact_export)
        snapshot_marker_export = wrapper.index("export SRX_BUILD_SNAPSHOT=1")
        primary_root_export = wrapper.index('export SRX_PRIMARY_ROOT="$REPO_ROOT"')
        snapshot_build = wrapper.index('bash "$snapshot/deploy/srx-compose.sh" "${build_args[@]}"')
        snapshot_deploy = wrapper.index(
            'bash "$snapshot/deploy/srx-compose.sh" deploy-release-internal "$release_tag"'
        )
        self.assertLess(snapshot_marker_export, snapshot_build)
        exact_cache_capture = wrapper.index('cache-capture --lock-held')
        exact_build_submission = wrapper.index('docker buildx bake \\')
        exact_candidate = wrapper.index('mv "$candidate_tmp" "$candidate"')
        exact_cache_finalize = wrapper.index('cache-finalize --lock-held')
        self.assertLess(exact_cache_capture, exact_build_submission)
        self.assertLess(exact_build_submission, exact_candidate)
        self.assertLess(exact_candidate, exact_cache_finalize)
        deploy_release_ordered = [
            "if [ \"$command\" = deploy-release-internal ]",
            "deploy_lifecycle --status deploying",
            "run_deploy_release_step deployment-selection",
            "run_deploy_release_step odoo-database-readiness",
            "run_deploy_release_step odoo-eip-hold",
            "run_deploy_release_step senaite-eip-hold",
            "run_deploy_release_step odoo-module-reconciliation",
            "run_deploy_release_step odoo-state-readback",
            "run_deploy_release_step doctor-fee-route-readback",
            "run_deploy_release_step compose-convergence",
            "run_deploy_release_step analytics-connector-reconciliation",
            "run_deploy_release_step openmrs-readiness",
            "run_deploy_release_step bed-occupancy-openmrs-readback",
            "run_deploy_release_step odoo-eip-exact-release",
            "run_deploy_release_step d20-reconciliation",
            "run_deploy_release_step senaite-profile-reconciliation",
            "run_deploy_release_step identity-reconciliation",
            "run_deploy_release_step authority-organization-reconciliation",
            "run_deploy_release_step managed-profile-reconciliation",
            "run_deploy_release_step proxy-restart",
            "run_deploy_release_step managed-profile-sso-signin",
            "run_deploy_release_step managed-profile-access-readback",
            "run_deploy_release_step odoo-outpatient-cash-reconciliation",
            "run_deploy_release_step odoo-setup-readback",
            "run_deploy_release_step o3-readiness",
            "run_deploy_release_step senaite-route-readback",
            "run_deploy_release_step senaite-eip-exact-release",
            "run_deploy_release_step senaite-current-state",
            "run_deploy_release_step runtime-observation",
            "run_deploy_release_step release-status",
            "run_deploy_release_step provenance",
            "run_deploy_release_step d20-runtime",
            "deploy_lifecycle --status ready",
        ]
        deploy_release_start = wrapper.index(deploy_release_ordered[0])
        internal_observation_boundary = wrapper.index(
            "export SRX_RELEASE_CONVERGENCE_INTERNAL=1", deploy_release_start
        )
        self.assertLess(
            internal_observation_boundary,
            wrapper.index("deploy_lifecycle --status deploying", deploy_release_start),
        )
        deploy_release_offsets = [
            wrapper.index(marker, deploy_release_start) for marker in deploy_release_ordered
        ]
        self.assertEqual(deploy_release_offsets, sorted(deploy_release_offsets))
        for marker in deploy_release_ordered[2:-1]:
            self.assertEqual(wrapper.count(marker), 1)
        self.assertIn(
            "senaite-eip-exact-release) printf 'senaite-eip-hold openmrs-readiness "
            "senaite-readiness d20-reconciliation senaite-profile-reconciliation "
            "identity-reconciliation senaite-route-readback'",
            wrapper,
        )
        self.assertIn("provenance) printf 'senaite-current-state'", wrapper)
        self.assertIn(
            "d20-runtime) printf 'compose-convergence "
            "analytics-connector-reconciliation senaite-current-state'",
            wrapper,
        )
        self.assertIn(
            "compose-convergence:mutation "
            "analytics-connector-reconciliation:reconciliation",
            wrapper,
        )
        for boundary_marker in (
            'finance.latest_version != "17.0.2.1.18"',
            'getattr(lines, "srx_apply_doctor_fee", None)',
            '"srx_openmrs_provider_uuid"',
            '"srx_doctor_fee_expense_account_id"',
            '"srx_completion_source_version"',
            '"srx_doctor_fee_completion_version"',
            'SRX_DOCTOR_FEE_ODOO_BOUNDARY=PASS',
            'binaries/eip-odoo-openmrs',
            'SRX_DOCTOR_FEE_ROUTE_BOUNDARY=PASS',
            '[("name", "=", "srx_hospital_claims")], limit=1',
            'claims.latest_version != "17.0.1.3.0"',
            'env["srx.bed.occupancy"]',
            '"srx_apply_bed_occupancy"',
            '"srx.bed.occupancy.cutover_at"',
            'SRX_BED_OCCUPANCY_ODOO_BOUNDARY=PASS',
            'SRX_20260912_6',
            'bed_patient_assignment_map',
            'bed_uuid_snapshot',
            'bed_type_uuid_snapshot',
            'ward_location_uuid_snapshot',
            'SRX_BED_OCCUPANCY_OPENMRS_BOUNDARY=PASS',
            'binaries/eip-openmrs-senaite',
            'SRX_SENAITE_ROUTE_BOUNDARY=PASS',
            'SENAITE_CURRENT_STATE_CONVERGENCE=PASS',
            'SRX_SENAITE_CURRENT_STATE=PASS',
        ):
            self.assertIn(boundary_marker, wrapper)
        repo_root = Path(__file__).resolve().parents[1]
        senaite_eip_compose = (
            repo_root
            / "ozone/ozone-docker-compose/docker-compose-eip-openmrs-senaite.yml"
        ).read_text(encoding="utf-8")
        senaite_compose = (
            repo_root / "ozone/ozone-docker-compose/docker-compose-senaite.yml"
        ).read_text(encoding="utf-8")
        odoo_eip_compose = (
            repo_root
            / "ozone/ozone-docker-compose/docker-compose-eip-odoo-openmrs.yml"
        ).read_text(encoding="utf-8")
        self.assertIn(
            'restic-compose-backup.volumes.include: "eip-home-senaite"',
            senaite_eip_compose,
        )
        self.assertIn('restic-compose-backup.quiesce-order: 10', senaite_eip_compose)
        self.assertIn(
            'restic-compose-backup.volumes.include=${SENAITE_BLOBSTORAGE_PATH:-senaite-blobstorage}',
            senaite_compose,
        )
        self.assertIn('restic-compose-backup.quiesce-order=20', senaite_compose)
        self.assertIn(
            'restic-compose-backup.volumes.include: "eip-home-odoo"',
            odoo_eip_compose,
        )
        self.assertIn('restic-compose-backup.volumes: true', odoo_eip_compose)
        self.assertIn("usage: srx-compose.sh deploy-release <release-id>", wrapper)
        self.assertIn("direct release activation is prohibited", wrapper)
        self.assertIn(
            'SRX_RELEASE_CONVERGENCE_INTERNAL=1 \\\n      python3 "$REPO_ROOT/tools/release-state.py" activate',
            wrapper,
        )
        self.assertIn("exact-source convergence is required", wrapper)
        self.assertIn('command=deploy-release-schedule', wrapper)
        self.assertIn("CLINICAL_REQUEST_BOUNDARY_COMMIT=4dcd32bf9117e749998bc4363631af10915d2e8c", wrapper)
        self.assertIn(
            "DOCTOR_FEE_BOUNDARY_COMMIT=da4782316409694851234dd433f5888ca279494c",
            wrapper,
        )
        self.assertIn("SRX_CLINICAL_REQUEST_BOUNDARY_COMPATIBILITY=FAIL", wrapper)
        self.assertIn("source_has_doctor_fee_boundary", wrapper)
        self.assertIn("active_doctor_fee_completion_count", wrapper)
        self.assertIn("SRX_DOCTOR_FEE_BOUNDARY_COMPATIBILITY=FAIL", wrapper)
        self.assertIn("--scale eip-odoo-openmrs=0", wrapper)
        self.assertIn('env["srx.clinical.request"]', wrapper)
        self.assertIn('getattr(requests, "srx_apply_clinical_request", None)', wrapper)
        odoo_eip_gate = wrapper[
            wrapper.index("run_deploy_release_step odoo-eip-exact-release") :
            wrapper.index("run_deploy_release_step senaite-readiness")
        ]
        self.assertIn("converge_release_service --no-deps", odoo_eip_gate)
        self.assertIn("eip-odoo-openmrs", odoo_eip_gate)
        senaite_gate = wrapper[
            wrapper.index("run_deploy_release_step senaite-readiness") :
            wrapper.index("run_deploy_release_step d20-reconciliation")
        ]
        self.assertIn("converge_release_service --no-deps", senaite_gate)
        self.assertIn("--wait-timeout 600 senaite", senaite_gate)
        self.assertIn("SRX_ODOO_RECONCILIATION=REUSE", wrapper)
        self.assertIn("srx-release-odoo-modules-v2.sha256", wrapper)
        self.assertLess(
            wrapper.index("run_deploy_release_step odoo-eip-hold"),
            wrapper.index("run_deploy_release_step odoo-module-reconciliation"),
        )
        self.assertLess(
            wrapper.index("run_deploy_release_step odoo-state-readback"),
            wrapper.index("run_deploy_release_step odoo-eip-exact-release"),
        )
        self.assertLess(
            wrapper.index("run_deploy_release_step doctor-fee-route-readback"),
            wrapper.index("run_deploy_release_step odoo-eip-exact-release"),
        )
        self.assertLess(
            wrapper.index("SRX_CLINICAL_REQUEST_BOUNDARY_COMPATIBILITY=FAIL"),
            wrapper.index('worktree add --detach "$deploy_snapshot" "$deploy_source_revision"'),
        )
        self.assertLess(
            wrapper.index("SRX_DOCTOR_FEE_BOUNDARY_COMPATIBILITY=FAIL"),
            wrapper.index('worktree add --detach "$deploy_snapshot" "$deploy_source_revision"'),
        )
        self.assertIn('SRX_DEPLOY_SNAPSHOT=1', wrapper)
        self.assertIn('SRX_RELEASE_CONVERGENCE_INTERNAL=1', wrapper)
        self.assertIn('worktree add --detach "$deploy_snapshot" "$deploy_source_revision"', wrapper)
        self.assertIn('switch --detach "$deploy_source_revision"', wrapper)
        self.assertIn(
            'bash "$deploy_snapshot/deploy/srx-compose.sh" deploy-release-internal "$deploy_release_id"',
            wrapper,
        )
        self.assertLess(
            wrapper.index('if [ "$command" = deploy-release-schedule ]'),
            deploy_release_start,
        )
        self.assertLess(snapshot_marker_export, snapshot_deploy)
        self.assertLess(primary_root_export, snapshot_build)
        self.assertLess(primary_root_export, snapshot_deploy)

    def test_provenance_batches_compose_model_and_container_lookup(self) -> None:
        provenance = (
            Path(__file__).resolve().parents[1] / "tools/check-provenance.sh"
        ).read_text(encoding="utf-8")
        self.assertEqual(provenance.count("config --format json"), 1)
        self.assertIn(
            '--filter "label=com.docker.compose.project=$COMPOSE_PROJECT"', provenance
        )
        self.assertNotIn("deploy/srx-compose.sh ps -a", provenance)
        self.assertNotIn("deploy/srx-compose.sh ps -aq", provenance)
        self.assertEqual(provenance.count("git grep -l -E"), 2)
        self.assertNotIn("grep -rlE", provenance)


if __name__ == "__main__":
    unittest.main(verbosity=2)
