#!/usr/bin/env python3
"""Enforce the immutable Maven/Resolver and Shade parallel-build baseline."""

from __future__ import annotations

import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


PINNED_SHADE_VERSION = "3.6.2"
PINNED_MAVEN_IMAGE = (
    "maven:3.9.16-eclipse-temurin-17@"
    "sha256:a8746f15d5bb26b5b8bacb056cc76211553850f4c71d16aff845cfa004cbc197"
)
PINNED_DOCKER_CLI_IMAGE = (
    "docker:27.5.1-cli@"
    "sha256:851f91d241214e7c6db86513b270d58776379aacc5eb9c4a87e5b47115e3065c"
)
PINNED_RESOLVER_VERSION = "1.9.27"
PROPERTY_RE = re.compile(r"^\$\{([^}]+)}$")
FORBIDDEN_RESOLVER_OVERRIDES = (
    "aether.syncContext.named.time",
    "aether.syncContext.named.factory",
    "aether.syncContext.named.nameMapper",
)
FORBIDDEN_REPOSITORY_URLS = (
    "https://nexus.mekomsolutions.net/repository/maven-private",
    "https://repo.spring.io/release",
)


def fail(message: str) -> None:
    print(f"MAVEN_PARALLEL_SAFETY=FAIL {message}", file=sys.stderr)
    raise SystemExit(1)


def child_text(element: ET.Element, name: str) -> str | None:
    child = next(
        (item for item in element if item.tag.rsplit("}", 1)[-1] == name),
        None,
    )
    return child.text.strip() if child is not None and child.text else None


def repository_poms(root: Path) -> list[Path]:
    result = subprocess.run(
        [
            "git",
            "-C",
            str(root),
            "ls-files",
            "-z",
            "--cached",
            "--others",
            "--exclude-standard",
            "--",
            "**/pom.xml",
            "pom.xml",
        ],
        check=True,
        capture_output=True,
    )
    paths = (Path(path.decode()) for path in result.stdout.split(b"\0") if path)
    return sorted(root / path for path in paths if path.parts[0] != "source-material")


def check_dockerfile(root: Path) -> None:
    path = root / "deploy/build/maven-artifacts.Dockerfile"
    content = path.read_text(encoding="utf-8")
    operational = "\n".join(
        line for line in content.splitlines() if not line.lstrip().startswith("#")
    )
    from_lines = [line for line in content.splitlines() if line.startswith("FROM ")]
    expected = [
        f"FROM {PINNED_DOCKER_CLI_IMAGE} AS docker-cli",
        f"FROM {PINNED_MAVEN_IMAGE} AS maven-test-toolchain",
        "FROM maven-test-toolchain AS reactor",
        "FROM scratch AS runtime-artifacts",
    ]
    if from_lines != expected:
        fail(f"dockerfile-stage-bases expected={expected!r} actual={from_lines!r}")
    for required in (
        "COPY --from=docker-cli /usr/local/bin/docker /usr/local/bin/docker",
        "run) echo 'ERROR: Maven test mode runs through deploy/srx-compose.sh outside BuildKit'",
    ):
        if required not in operational:
            fail(f"dockerfile-missing-test-execution-boundary={required}")
    if "-Daether.named.diagnostic.enabled=true" not in content:
        fail("dockerfile-missing-parallel-named-lock-diagnostics")
    if 'if [ "$srx_threads" -gt 1 ]; then' not in content:
        fail("dockerfile-named-lock-diagnostics-not-parallel-only")
    if "maven-resolver-*.jar" not in content:
        fail("dockerfile-missing-resolver-version-receipt")
    if "-Dmaven.jar.forceCreation" in operational:
        fail("dockerfile-global-jar-force-prohibited")
    if "-Dmaven.test.skip=true" in operational:
        fail("dockerfile-prohibits-required-test-jar-publication")
    for required in (
        "ARG SRX_MAVEN_TEST_MODE=package",
        "package) srx_test_flags='-DskipTests'",
        "SRX_MAVEN_TEST_MODE must be package or run",
    ):
        if required not in operational:
            fail(f"dockerfile-missing-test-jar-policy={required}")
    if "--fail-at-end" not in operational:
        fail("dockerfile-missing-fail-at-end")
    for removed_mode in ("skip)", "compile)"):
        if removed_mode in operational:
            fail(f"dockerfile-noncanonical-test-mode={removed_mode[:-1]}")
    for setting in FORBIDDEN_RESOLVER_OVERRIDES:
        if f"-D{setting}=" in content:
            fail(f"dockerfile-forbidden-resolver-override={setting}")

    wrapper = (root / "deploy/srx-compose.sh").read_text(encoding="utf-8")
    for required in (
        '[ "${SRX_MAVEN_TEST_MODE:-package}" = run ]',
        "--target maven-test-toolchain",
        '--volume "$REPO_ROOT:$REPO_ROOT"',
        '--workdir "$REPO_ROOT"',
        '--volume /var/run/docker.sock:/var/run/docker.sock',
        '--network host',
        "JDK_JAVA_OPTIONS=--add-opens java.base/java.lang=ALL-UNNAMED "
        "--add-opens java.base/java.lang.invoke=ALL-UNNAMED "
        "--add-opens java.base/java.lang.reflect=ALL-UNNAMED "
        "--add-opens java.base/java.io=ALL-UNNAMED "
        "--add-opens java.base/java.util=ALL-UNNAMED "
        "--add-opens java.base/java.util.concurrent=ALL-UNNAMED "
        "--add-opens java.rmi/sun.rmi.transport=ALL-UNNAMED",
        "run_maven_phase openmrs-eip -pl :openmrs-eip -am",
        "run_maven_phase flink-jobs -pl :flink-jobs -am",
        "MAVEN_QUALIFICATION_PHASE=BLOCKED owner=root-reactor",
        "run_maven_phase root-reactor -pl \"$root_exclusions\" -Dmaven.test.failure.ignore=true",
        "integration/openmrs-eip analytics/ozone-flink-jobs)",
        "-Dsurefire.timeout=1800",
        "-Dimpsort.skip=true",
        "MAVEN_QUALIFICATION_PHASE=FAIL owner=root-reactor-tests",
        '[ -z "$failed_reports" ] || exit 1',
        "trap cleanup_qualification EXIT\n"
        '        trap "exit 130" INT\n'
        '        trap "exit 143" TERM',
        "MAVEN_QUALIFICATION_SIBLING_CLEANUP=PASS",
        "MAVEN_QUALIFICATION_CLEANUP=PASS",
        "MAVEN_QUALIFICATION_SOURCE=PASS",
    ):
        if required not in wrapper:
            fail(f"wrapper-missing-docker-test-boundary={required}")
    for forbidden in ("docker:dind", "dockerd", "--privileged"):
        if forbidden in wrapper or forbidden in operational:
            fail(f"docker-test-boundary-forbidden={forbidden}")


def check_pom_policies(root: Path) -> tuple[int, int, int, int]:
    owners = 0
    force_creation_owners = 0
    standard_test_skip_mappings = 0
    test_jar_dependencies = 0
    for pom in repository_poms(root):
        pom_content = pom.read_text(encoding="utf-8")
        for repository_url in FORBIDDEN_REPOSITORY_URLS:
            if repository_url in pom_content:
                fail(
                    f"pom={pom.relative_to(root)} "
                    f"inaccessible-repository={repository_url}"
                )
        project = ET.parse(pom).getroot()
        properties = next(
            (
                child
                for child in project
                if child.tag.rsplit("}", 1)[-1] == "properties"
            ),
            None,
        )
        values = {
            child.tag.rsplit("}", 1)[-1]: (child.text or "").strip()
            for child in (properties if properties is not None else [])
        }
        plugins = [
            item for item in project.iter() if item.tag.rsplit("}", 1)[-1] == "plugin"
        ]
        shade_plugins = []
        for plugin in plugins:
            artifact_id = child_text(plugin, "artifactId")
            if artifact_id in {"maven-surefire-plugin", "maven-failsafe-plugin"}:
                configuration = next(
                    (
                        child
                        for child in plugin
                        if child.tag.rsplit("}", 1)[-1] == "configuration"
                    ),
                    None,
                )
                skip_value = (
                    child_text(configuration, "skipTests")
                    if configuration is not None
                    else None
                )
                skip_property = PROPERTY_RE.fullmatch(skip_value or "")
                if skip_property and skip_property.group(1) != "skipTests":
                    property_name = skip_property.group(1)
                    if values.get(property_name) != "${skipTests}":
                        fail(
                            f"pom={pom.relative_to(root)} test-skip-property="
                            f"{property_name} must-map-to=${{skipTests}}"
                        )
                    standard_test_skip_mappings += 1
            if artifact_id != "maven-shade-plugin":
                continue
            shade_plugins.append(plugin)
            owners += 1
            version = child_text(plugin, "version")
            if version is None:
                fail(f"pom={pom.relative_to(root)} missing-explicit-shade-version")
            prop = PROPERTY_RE.fullmatch(version)
            if prop:
                version = values.get(prop.group(1), "")
                if not version:
                    fail(
                        f"pom={pom.relative_to(root)} "
                        f"unresolved-property={prop.group(1)}"
                    )
            if version != PINNED_SHADE_VERSION:
                fail(
                    f"pom={pom.relative_to(root)} shade-version={version} "
                    f"pinned={PINNED_SHADE_VERSION}"
                )
        if shade_plugins:
            jar_forced = False
            for plugin in plugins:
                if child_text(plugin, "artifactId") != "maven-jar-plugin":
                    continue
                configuration = next(
                    (
                        child
                        for child in plugin
                        if child.tag.rsplit("}", 1)[-1] == "configuration"
                    ),
                    None,
                )
                if configuration is not None and child_text(
                    configuration, "forceCreation"
                ) == "true":
                    jar_forced = True
                    break
            if not jar_forced:
                fail(f"pom={pom.relative_to(root)} shade-owner-missing-forceCreation")
            force_creation_owners += 1
        for dependency in (
            item
            for item in project.iter()
            if item.tag.rsplit("}", 1)[-1] == "dependency"
        ):
            if child_text(dependency, "type") == "test-jar" or child_text(
                dependency, "classifier"
            ) == "tests":
                test_jar_dependencies += 1
    if owners == 0:
        fail("no-reactor-shade-owners")
    if test_jar_dependencies == 0:
        fail("no-reactor-test-jar-dependencies")
    return (
        owners,
        force_creation_owners,
        test_jar_dependencies,
        standard_test_skip_mappings,
    )


def check_dependency_report_ownership(root: Path) -> None:
    for relative in ("ozone/ozone/pom.xml", "ozone/ozone/distro/pom.xml"):
        project = ET.parse(root / relative).getroot()
        build = next(
            (
                child
                for child in project
                if child.tag.rsplit("}", 1)[-1] == "build"
            ),
            None,
        )
        plugins_node = next(
            (
                child
                for child in (build if build is not None else [])
                if child.tag.rsplit("}", 1)[-1] == "plugins"
            ),
            None,
        )
        tracker_goals = []
        duplicate_attachments = []
        for plugin in (
            item
            for item in (plugins_node if plugins_node is not None else [])
            if item.tag.rsplit("}", 1)[-1] == "plugin"
        ):
            artifact_id = child_text(plugin, "artifactId")
            goals = [
                child.text.strip()
                for child in plugin.iter()
                if child.tag.rsplit("}", 1)[-1] == "goal" and child.text
            ]
            if artifact_id == "dependency-tracker-maven-plugin":
                tracker_goals.extend(goal for goal in goals if goal == "track")
            if artifact_id == "build-helper-maven-plugin":
                duplicate_attachments.extend(
                    goal for goal in goals if goal == "attach-artifact"
                )
        if tracker_goals != ["track"]:
            fail(f"pom={relative} dependency-report-tracker-count={len(tracker_goals)}")
        if duplicate_attachments:
            fail(f"pom={relative} duplicate-dependency-report-attachment")


def check_published_pom_noise(root: Path) -> None:
    common_reports = (
        root / "reporting/openmrs-module-commonreports/pom.xml"
    ).read_text(encoding="utf-8")
    if "<emrapiVersion>1.19</emrapiVersion>" not in common_reports:
        fail("commonreports-test-emrapi-version-not-noise-free")


def check_content_resource_copy_goals(root: Path) -> None:
    for relative in (
        "platform/openmrs-content-referenceapplication/pom.xml",
        "platform/openmrs-content-referenceapplication-demo/pom.xml",
    ):
        project = ET.parse(root / relative).getroot()
        executions = []
        for plugin in (
            item
            for item in project.iter()
            if item.tag.rsplit("}", 1)[-1] == "plugin"
            and child_text(item, "artifactId") == "maven-resources-plugin"
        ):
            executions.extend(
                item
                for item in plugin.iter()
                if item.tag.rsplit("}", 1)[-1] == "execution"
                and child_text(item, "id") == "copy-resources"
            )
        if len(executions) != 1:
            fail(f"pom={relative} content-resource-copy-executions={len(executions)}")
        goals = [
            item.text.strip()
            for item in executions[0].iter()
            if item.tag.rsplit("}", 1)[-1] == "goal" and item.text
        ]
        if goals != ["copy-resources"]:
            fail(f"pom={relative} content-resource-copy-goals={goals!r}")


def main() -> None:
    root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    check_dockerfile(root)
    (
        owners,
        force_creation_owners,
        test_jar_dependencies,
        standard_test_skip_mappings,
    ) = check_pom_policies(root)
    check_dependency_report_ownership(root)
    check_published_pom_noise(root)
    check_content_resource_copy_goals(root)
    print(
        f"MAVEN_PARALLEL_SAFETY=PASS maven_image={PINNED_MAVEN_IMAGE} "
        f"docker_cli_image={PINNED_DOCKER_CLI_IMAGE} "
        f"resolver={PINNED_RESOLVER_VERSION} shade_owners={owners} "
        f"shade_force_creation_owners={force_creation_owners} "
        f"shade={PINNED_SHADE_VERSION} test_mode=package "
        f"test_jar_dependencies={test_jar_dependencies} "
        f"standard_test_skip_mappings={standard_test_skip_mappings} "
        "inaccessible_repositories=absent "
        "dependency_reports=tracker-owned "
        "published_pom_noise=absent "
        "content_resources=copy-resources"
    )


if __name__ == "__main__":
    main()
