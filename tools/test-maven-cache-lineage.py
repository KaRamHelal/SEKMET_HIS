#!/usr/bin/env python3
"""Fail-closed fixtures for the persistent Maven cache lineage."""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import re
import shutil
import sys
import tempfile
import zipfile
from io import BytesIO
from pathlib import Path


TOOLS = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location(
    "srx_maven_cache_lineage", TOOLS / "maven-cache-lineage.py"
)
assert SPEC and SPEC.loader
LINEAGE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = LINEAGE
SPEC.loader.exec_module(LINEAGE)

POM_OPEN = """<project xmlns="http://maven.apache.org/POM/4.0.0">
  <modelVersion>4.0.0</modelVersion>
"""
VOLATILE_PACKAGING = (
    "ozone/ozone/maven-archetype",
    "ozone/ozone/samples/ozone-with-distro-properties",
    "ozone/ozone-demo-data",
)
REQUIRED_PACKAGING = (
    "platform/openmrs-content-referenceapplication",
    "platform/openmrs-content-referenceapplication-demo",
    "platform/openmrs-distro-referenceapplication/distro",
    "platform/openmrs-distro-referenceapplication/frontend",
    "ozone/ozone/distro/configs/openmrs",
    "ozone/ozone/distro/configs/superset",
    "ozone/ozone/distro",
    "ozone/ozone-demo-data",
    "ozone/ozone-docker-compose",
    "ozone/ozone-docker-embedded",
    "ozone/ozone/maven-archetype",
    "ozone/ozone/samples/ozone-with-distro-properties",
)


def write(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value, encoding="utf-8")


def fixture() -> Path:
    root = Path(tempfile.mkdtemp(prefix="srx-maven-lineage-"))
    write(
        root / "pom.xml",
        POM_OPEN
        + """  <groupId>fixture</groupId><artifactId>root</artifactId><version>1</version>
  <packaging>pom</packaging><modules><module>a</module><module>b</module><module>c</module></modules>
</project>
""",
    )
    parent = """  <parent><groupId>fixture</groupId><artifactId>root</artifactId><version>1</version></parent>
"""
    for module in ("a", "b", "c"):
        dependency = ""
        if module == "c":
            dependency = """  <dependencies><dependency><groupId>fixture</groupId><artifactId>a</artifactId><version>1</version></dependency></dependencies>
"""
        write(
            root / module / "pom.xml",
            POM_OPEN + parent + f"  <artifactId>{module}</artifactId>\n" + dependency + "</project>\n",
        )
        write(root / module / "src/main/java" / f"{module.upper()}.java", f"class {module.upper()} {{}}\n")
        write(root / module / "src/test/java" / f"{module.upper()}Test.java", f"class {module.upper()}Test {{}}\n")
    return root


def add_root_module(root: Path, relative: str) -> None:
    pom = root / "pom.xml"
    value = pom.read_text().replace(
        "</modules>", f"<module>{relative}</module></modules>", 1
    )
    write(pom, value)


def add_profile_component(root: Path, profile: str, relative: str) -> None:
    pom = root / "pom.xml"
    profile_xml = (
        f"<profile><id>{profile}</id><modules><module>{relative}</module>"
        "</modules></profile>"
    )
    value = pom.read_text()
    if "</profiles>" in value:
        value = value.replace("</profiles>", f"{profile_xml}</profiles>", 1)
    else:
        value = value.replace("</project>", f"<profiles>{profile_xml}</profiles>\n</project>")
    write(pom, value)
    write(
        root / relative / "pom.xml",
        POM_OPEN
        + f"  <groupId>fixture</groupId><artifactId>{profile}-parent</artifactId><version>1</version>\n"
        + "  <packaging>pom</packaging><modules><module>api</module></modules>\n</project>\n",
    )
    write(
        root / relative / "api/pom.xml",
        POM_OPEN
        + f"  <groupId>fixture</groupId><artifactId>{profile}-api</artifactId><version>1</version>\n"
        + "</project>\n",
    )
    write(root / relative / "api/src/main/java/Api.java", "class Api {}\n")


def add_unqualified_consumer(root: Path) -> None:
    add_root_module(root, "legacy")
    write(
        root / "legacy" / "pom.xml",
        """<project>
  <modelVersion>4.0.0</modelVersion>
  <parent>
    <groupId>fixture</groupId><artifactId>root</artifactId><version>1</version>
    <relativePath>../pom.xml</relativePath>
  </parent>
  <artifactId>legacy</artifactId>
  <dependencies>
    <dependency><groupId>fixture</groupId><artifactId>a</artifactId><version>1</version></dependency>
  </dependencies>
</project>
""",
    )
    write(
        root / "legacy/src/main/java/Legacy.java",
        "class Legacy {}\n",
    )


def add_volatile_packaging(root: Path) -> None:
    for index, relative in enumerate(VOLATILE_PACKAGING):
        add_root_module(root, relative)
        directory = root / relative
        write(
            directory / "pom.xml",
            POM_OPEN
            + f"  <groupId>volatile</groupId><artifactId>packaging-{index}</artifactId><version>1</version>\n"
            + "</project>\n",
        )
        write(directory / "src/main/resources/payload", f"packaging-{index}\n")


def archive_bytes(timestamp: tuple[int, int, int, int, int, int], source: bytes) -> bytes:
    nested_stream = BytesIO()
    with zipfile.ZipFile(nested_stream, "w") as nested:
        info = zipfile.ZipInfo("META-INF/maven/fixture/module/pom.properties", timestamp)
        nested.writestr(
            info,
            b"#Generated by Maven\n#" + str(timestamp).encode() + b"\n"
            b"groupId=fixture\nartifactId=module\nversion=1\n",
        )
        nested.writestr(zipfile.ZipInfo("fixture/Behavior.class", timestamp), source)
    stream = BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        archive.writestr(zipfile.ZipInfo("config.xml", timestamp), b"<module/>\n")
        archive.writestr(zipfile.ZipInfo("lib/module.jar", timestamp), nested_stream.getvalue())
    return stream.getvalue()


def engine(root: Path, test_mode: str = "package", profiles: set[str] | None = None):
    return LINEAGE.Lineage(root, profiles or {"distro", "frontend"}, test_mode)


def capture(action) -> str:
    stream = io.StringIO()
    with contextlib.redirect_stdout(stream):
        action()
    return stream.getvalue()


def baseline(root: Path) -> None:
    output = capture(lambda: LINEAGE.prepare(engine(root)))
    assert "production_invalidated=3" in output, output
    LINEAGE.finalize(root)


def invalidated(output: str) -> set[str]:
    return {
        line.split("module=", 1)[1].split(" ", 1)[0]
        for line in output.splitlines()
        if line.startswith("MAVEN_INVALIDATE module=")
    }


def test_invalidated(output: str) -> set[str]:
    return {
        line.split("module=", 1)[1].split(" ", 1)[0]
        for line in output.splitlines()
        if line.startswith("MAVEN_INVALIDATE_TEST module=")
    }


def selected(output: str) -> set[str]:
    return {
        line.split("module=", 1)[1].split(" ", 1)[0]
        for line in output.splitlines()
        if line.startswith("MAVEN_SELECTED_PROJECT module=")
    }


def scenario(action, expected: set[str]) -> None:
    root = fixture()
    try:
        baseline(root)
        action(root)
        output = capture(lambda: LINEAGE.prepare(engine(root)))
        assert invalidated(output) == expected, output
        assert selected(output) == expected, output
    finally:
        shutil.rmtree(root)

    root = fixture()
    try:
        first = capture(lambda: LINEAGE.prepare(engine(root, "package")))
        assert invalidated(first) == {"a", "b", "c"}, first
        LINEAGE.finalize(root)
        write(root / "a/src/test/java/ATest.java", "class ATest { int changed; }\n")
        # maven-dependency-plugin skips an unpack whose marker survives, so the
        # markers must go with the test-classes they describe.
        write(root / "a/target/test-classes/distro/data/x.sql", "select 1;\n")
        write(root / "a/target/dependency-maven-plugin-markers/com.ozonehis-ozone-zip.marker", "")
        output = capture(lambda: LINEAGE.prepare(engine(root, "package")))
        assert invalidated(output) == set(), output
        assert test_invalidated(output) == {"a", "c"}, output
        assert not (root / "a/target/test-classes").exists(), output
        assert not (root / "a/target/dependency-maven-plugin-markers").exists(), output
        assert selected(output) == {"a", "c"}, output
    finally:
        shutil.rmtree(root)


def main() -> None:
    root = fixture()
    try:
        add_volatile_packaging(root)
        lineage = engine(root)
        all_models = {
            model.directory.relative_to(root).as_posix() for model in lineage.models
        }
        source_models = {
            model.directory.relative_to(root).as_posix()
            for model in lineage.source_models()
        }
        assert set(VOLATILE_PACKAGING).issubset(all_models), all_models
        assert set(VOLATILE_PACKAGING).isdisjoint(source_models), source_models
        output = capture(lambda: LINEAGE.prepare(lineage))
        assert "modules=3" in output, output
        assert invalidated(output) == {"a", "b", "c"}, output
        prepare_script = (TOOLS / "prepare-maven-incremental-outputs.sh").read_text()
        for relative in VOLATILE_PACKAGING:
            assert relative in prepare_script, (relative, prepare_script)
        packaging = re.search(
            r"^packaging_projects=\(\n(?P<items>.*?)^\)$",
            prepare_script,
            re.MULTILINE | re.DOTALL,
        )
        assert packaging, prepare_script
        actual_packaging = tuple(
            line.strip()
            for line in packaging.group("items").splitlines()
            if line.strip()
        )
        assert actual_packaging == REQUIRED_PACKAGING, actual_packaging
        artifact_dockerfile = (
            TOOLS.parent / "deploy/build/maven-artifacts.Dockerfile"
        ).read_text(encoding="utf-8")
        assert 'srx_project_args="-pl $srx_projects -am"' in artifact_dockerfile
        assert "srx_project_args=''; echo 'MAVEN_REACTOR_SCOPE=FULL" in artifact_dockerfile
        consumer_pom = root / "a/pom.xml"
        write(
            consumer_pom,
            consumer_pom.read_text().replace(
                "</project>",
                "<dependencies><dependency><groupId>volatile</groupId>"
                "<artifactId>packaging-0</artifactId><version>1</version>"
                "</dependency></dependencies></project>",
            ),
        )
        errors = io.StringIO()
        try:
            with contextlib.redirect_stderr(errors):
                engine(root).source_models()
            raise AssertionError("reset-owned packaging consumer was accepted")
        except SystemExit:
            assert "reset-owned-packaging-has-consumers" in errors.getvalue(), errors.getvalue()
    finally:
        shutil.rmtree(root)

    root = fixture()
    try:
        add_profile_component(root, "deferred", "inactive-component")
        add_profile_component(root, "orthanc", "optional-component")
        inactive_lineage = engine(root)
        all_models = {
            model.directory.relative_to(root).as_posix()
            for model in inactive_lineage.models
        }
        inactive_sources = {
            model.directory.relative_to(root).as_posix()
            for model in inactive_lineage.source_models()
        }
        assert "inactive-component/api" in all_models, all_models
        assert "optional-component/api" in all_models, all_models
        assert "inactive-component/api" not in inactive_sources, inactive_sources
        assert "optional-component/api" not in inactive_sources, inactive_sources

        active_lineage = engine(
            root, profiles={"distro", "frontend", "orthanc"}
        )
        active_sources = {
            model.directory.relative_to(root).as_posix()
            for model in active_lineage.source_models()
        }
        assert "optional-component/api" in active_sources, active_sources
        assert "inactive-component/api" not in active_sources, active_sources
        active_output = capture(lambda: LINEAGE.prepare(active_lineage))
        assert "modules=4" in active_output, active_output
        assert "optional-component/api" in selected(active_output), active_output
    finally:
        shutil.rmtree(root)

    root = fixture()
    try:
        add_profile_component(root, "broken", "missing-component")
        (root / "missing-component/pom.xml").unlink()
        errors = io.StringIO()
        try:
            with contextlib.redirect_stderr(errors):
                engine(root, profiles={"broken"})
            raise AssertionError("missing active reactor module was accepted")
        except SystemExit:
            assert "active-reactor-module-missing" in errors.getvalue(), errors.getvalue()
    finally:
        shutil.rmtree(root)

    scenario(lambda root: None, set())
    scenario(
        lambda root: write(root / "b/pom.xml", (root / "b/pom.xml").read_text() + "\n"),
        {"b"},
    )
    scenario(
        lambda root: write(root / "a/src/main/java/A.java", "class A { int changed; }\n"),
        {"a", "c"},
    )
    scenario(
        lambda root: write(root / "pom.xml", (root / "pom.xml").read_text() + "\n"),
        {"a", "b", "c"},
    )

    root = fixture()
    try:
        selection = root / ".selection"
        first = capture(lambda: LINEAGE.prepare(engine(root), selection))
        assert selection.read_text() == "@full\n", first
        LINEAGE.finalize(root)
        write(root / "a/target/a.omod", "a archive\n")
        write(root / "a/target/a/staged", "a staging\n")
        write(root / "b/target/b.omod", "b archive\n")
        write(root / "b/target/b/staged", "b staging\n")
        write(root / "a/src/main/java/A.java", "class A { int selected; }\n")
        output = capture(lambda: LINEAGE.prepare(engine(root), selection))
        assert selection.read_text().splitlines() == ["a", "c"], output
        assert not (root / "a/target/a.omod").exists()
        assert not (root / "a/target/a").exists()
        assert (root / "b/target/b.omod").is_file()
        assert (root / "b/target/b").is_dir()
    finally:
        shutil.rmtree(root)

    root = fixture()
    try:
        add_unqualified_consumer(root)
        first = capture(lambda: LINEAGE.prepare(engine(root)))
        assert invalidated(first) == {"a", "b", "c", "legacy"}, first
        lineage = engine(root)
        legacy_model = next(
            model
            for model in lineage.models
            if model.directory.relative_to(root).as_posix() == "legacy"
        )
        metadata = lineage.metadata(legacy_model)
        assert metadata["coordinate"] == "fixture:legacy", metadata
        assert "a/pom.xml" in metadata["production"]["producers"], metadata
        LINEAGE.finalize(root)
        write(root / "a/src/main/java/A.java", "class A { int changed; }\n")
        changed = capture(lambda: LINEAGE.prepare(engine(root)))
        assert invalidated(changed) == {"a", "c", "legacy"}, changed
    finally:
        shutil.rmtree(root)

    root = fixture()
    try:
        baseline(root)
        original = (root / "a/src/main/java/A.java").read_text()
        write(root / "a/src/main/java/A.java", "class A { int failed; }\n")
        failed = capture(lambda: LINEAGE.prepare(engine(root)))
        assert invalidated(failed) == {"a", "c"}, failed
        write(root / "a/src/main/java/A.java", original)
        retry = capture(lambda: LINEAGE.prepare(engine(root)))
        assert invalidated(retry) == set(), retry
    finally:
        shutil.rmtree(root)

    root = fixture()
    try:
        old = engine(root)
        for model, digest in LINEAGE.legacy_hashes(old).items():
            target = model.directory / "target"
            target.mkdir(parents=True, exist_ok=True)
            (target / LINEAGE.LEGACY).write_text(digest + "\n")
        assert len(LINEAGE.legacy_migration_candidates(root)) == 3
        migrated = capture(lambda: LINEAGE.migrate(engine(root)))
        assert "verified=3 skipped=0" in migrated, migrated
        assert LINEAGE.legacy_migration_candidates(root) == []
        output = capture(lambda: LINEAGE.prepare(engine(root)))
        assert invalidated(output) == set(), output
        for stable in root.glob(f"*/target/{LINEAGE.STABLE}"):
            assert json.loads(stable.read_text())["schemaVersion"] == LINEAGE.SCHEMA
    finally:
        shutil.rmtree(root)

    first_archive = archive_bytes((2026, 9, 5, 10, 0, 0), b"behavior-v1")
    repackaged_archive = archive_bytes((2026, 9, 5, 11, 0, 0), b"behavior-v1")
    changed_archive = archive_bytes((2026, 9, 5, 11, 0, 0), b"behavior-v2")
    assert (
        LINEAGE.archive_content_fingerprint(first_archive)
        == LINEAGE.archive_content_fingerprint(repackaged_archive)
    )
    assert (
        LINEAGE.archive_content_fingerprint(first_archive)
        != LINEAGE.archive_content_fingerprint(changed_archive)
    )

    # A POM-declared resource directory outside the module is a production
    # input: the SEKMET Authority API bundles the distro roles.csv this way, and
    # a change there must rebuild it and its consumers (HIS-0020 D218).
    root = fixture()
    try:
        pom = root / "a/pom.xml"
        write(pom, pom.read_text().replace(
            "</project>",
            "<build><resources><resource><directory>${project.basedir}/../shared</directory>"
            "<includes><include>roles.csv</include></includes></resource></resources></build></project>",
        ))
        write(root / "shared/roles.csv", "Uuid,Role name\n")
        write(root / "shared/unrelated.txt", "one\n")
        baseline(root)
        write(root / "shared/unrelated.txt", "two\n")
        output = capture(lambda: LINEAGE.prepare(engine(root)))
        assert invalidated(output) == set(), output
        write(root / "shared/roles.csv", "Uuid,Role name\nx,y\n")
        output = capture(lambda: LINEAGE.prepare(engine(root)))
        assert invalidated(output) == {"a", "c"}, output
    finally:
        shutil.rmtree(root)

    # OpenMRS modules name their own api as
    # ${project.parent.groupId}:${project.parent.artifactId}-api. An api-only
    # change must rebuild the omod that packages it into lib/.
    root = fixture()
    try:
        add_root_module(root, "mod")
        write(root / "mod/pom.xml", POM_OPEN
              + "  <parent><groupId>fixture</groupId><artifactId>root</artifactId><version>1</version></parent>\n"
              + "  <artifactId>mod</artifactId><packaging>pom</packaging>"
              + "<modules><module>api</module><module>omod</module></modules>\n</project>\n")
        child = ("  <parent><groupId>fixture</groupId><artifactId>mod</artifactId><version>1</version></parent>\n"
                 "  <artifactId>mod-{name}</artifactId>\n")
        write(root / "mod/api/pom.xml", POM_OPEN + child.format(name="api") + "</project>\n")
        write(root / "mod/omod/pom.xml", POM_OPEN + child.format(name="omod")
              + "  <dependencies><dependency><groupId>${project.parent.groupId}</groupId>"
              + "<artifactId>${project.parent.artifactId}-api</artifactId>"
              + "<version>${project.parent.version}</version></dependency></dependencies>\n</project>\n")
        write(root / "mod/api/src/main/java/Api.java", "class Api {}\n")
        write(root / "mod/omod/src/main/java/Omod.java", "class Omod {}\n")
        capture(lambda: LINEAGE.prepare(engine(root)))
        LINEAGE.finalize(root)
        write(root / "mod/api/src/main/java/Api.java", "class Api { int changed; }\n")
        output = capture(lambda: LINEAGE.prepare(engine(root)))
        assert invalidated(output) == {"mod/api", "mod/omod"}, output
    finally:
        shutil.rmtree(root)

    print("MAVEN_CACHE_LINEAGE_FIXTURES=PASS cases=18")


if __name__ == "__main__":
    main()
