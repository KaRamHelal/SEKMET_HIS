#!/usr/bin/env python3
from __future__ import annotations

import importlib.util
import pathlib
import tempfile
import unittest


ROOT = pathlib.Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location(
    "release_runtime_mounts", ROOT / "tools/check-release-runtime-mounts.py"
)
assert SPEC and SPEC.loader
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


class RuntimeMountTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="srx-runtime-mount-test-")
        root = pathlib.Path(self.temporary.name)
        self.repo = root / "repo"
        self.runtime = root / "state/runtime-distros/release"
        (self.repo / "deploy/tls").mkdir(parents=True)
        self.runtime.mkdir(parents=True)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_primary_worktree_and_floating_image_fail(self) -> None:
        config = {
            "services": {
                "odoo": {
                    "image": "postgres:13",
                    "volumes": [
                        {
                            "type": "bind",
                            "source": str(self.repo / "erp"),
                            "target": "/mnt/erp",
                            "read_only": False,
                        }
                    ],
                }
            }
        }
        errors = module.validate(config, self.repo, self.runtime)
        self.assertTrue(any("not digest-pinned" in value for value in errors))
        self.assertTrue(any("primary-worktree" in value for value in errors))

    def test_runtime_copy_and_external_tls_pass(self) -> None:
        config = {
            "services": {
                "proxy": {
                    "image": "nginx@sha256:abc",
                    "volumes": [
                        {
                            "type": "bind",
                            "source": str(self.runtime / "srx-runtime/proxy/nginx.conf"),
                            "target": "/etc/nginx/nginx.conf",
                            "read_only": True,
                        },
                        {
                            "type": "bind",
                            "source": str(self.repo / "deploy/tls"),
                            "target": "/etc/nginx/tls",
                            "read_only": True,
                        },
                    ],
                },
                "env-substitution": {
                    "image": "srx-his/env-substitution:release",
                    "volumes": [
                        {
                            "type": "bind",
                            "source": str(self.runtime),
                            "target": "/opt/env-substitution/files",
                            "read_only": False,
                        }
                    ],
                },
                "initializer": {
                    "image": "srx-his/initializer:release",
                    "volumes": [
                        {
                            "type": "bind",
                            "source": str(self.runtime / "configs"),
                            "target": "/configs",
                            "read_only": False,
                        }
                    ],
                },
                "frontend": {
                    "image": "srx-his/frontend:release",
                    "volumes": [
                        {
                            "type": "bind",
                            "source": str(self.runtime / "configs/openmrs/frontend_config"),
                            "target": "/usr/share/nginx/html/configs",
                            "read_only": False,
                        }
                    ],
                },
            }
        }
        self.assertEqual(module.validate(config, self.repo, self.runtime), [])

    def test_unowned_host_bind_fails(self) -> None:
        config = {
            "services": {
                "app": {
                    "image": "srx-his/app:release",
                    "volumes": ["/srv/ad-hoc-config:/app/config:ro"],
                }
            }
        }
        errors = module.validate(config, self.repo, self.runtime)
        self.assertTrue(any("unowned host bind" in value for value in errors))

    def test_reference_only_bahmni_runtime_copy_fails(self) -> None:
        config = {
            "services": {
                "app": {
                    "image": "srx-his/app:release",
                    "volumes": [
                        {
                            "type": "bind",
                            "source": str(self.runtime / "configs/bahmniemr"),
                            "target": "/app/config",
                            "read_only": True,
                        }
                    ],
                }
            }
        }
        errors = module.validate(config, self.repo, self.runtime)
        self.assertTrue(any("reference-only Bahmni donor bind" in value for value in errors))

    def test_frontend_runtime_configuration_must_be_writable(self) -> None:
        config = {
            "services": {
                "frontend": {
                    "image": "srx-his/frontend:release",
                    "volumes": [
                        {
                            "type": "bind",
                            "source": str(self.runtime / "configs/openmrs/frontend_config"),
                            "target": "/usr/share/nginx/html/configs",
                            "read_only": True,
                        }
                    ],
                }
            }
        }
        errors = module.validate(config, self.repo, self.runtime)
        self.assertTrue(any("startup substitution" in value for value in errors))


if __name__ == "__main__":
    unittest.main(verbosity=2)
