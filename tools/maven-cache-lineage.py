#!/usr/bin/env python3
"""Dependency-aware Maven module cache fingerprints for the persistent worktree."""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from pathlib import Path


MAVEN_NAMESPACE = "http://maven.apache.org/POM/4.0.0"
NS = {"m": MAVEN_NAMESPACE}
PROPERTY = re.compile(r"\$\{([^}]+)}")
# 3: invalidation also removes dependency-unpack markers; records written by 2
# certify target trees that may hold stale markers, so they reseed once.
SCHEMA = 3
STABLE = ".srx-input-v2.json"
PENDING = f"{STABLE}.pending"
LEGACY = ".srx-compile-input.sha256"
TEST_ROOTS = {"test", "tests", "it", "integration-test", "testfixtures"}
RESET_OWNED_PACKAGING_MODELS = {
    "ozone/ozone/maven-archetype",
    "ozone/ozone/samples/ozone-with-distro-properties",
    "ozone/ozone-demo-data",
}
POLICY_PATHS = (
    ".mvn",
    "deploy/build/maven-artifacts.Dockerfile",
    "tools/collect-runtime-artifacts.sh",
    "tools/maven-cache-lineage.py",
    "tools/prepare-maven-incremental-outputs.sh",
    "tools/verify-openmrs-distro-provenance.sh",
    "tools/verify-openmrs-omod-outputs.sh",
)
POLICY_VERSION = "maven-package-distro-frontend-v3"


def fail(message: str) -> None:
    print(f"MAVEN_CACHE_LINEAGE=FAIL {message}", file=sys.stderr)
    raise SystemExit(1)


def text(node: ET.Element | None, path: str) -> str | None:
    if node is None:
        return None
    child = node.find(path, NS)
    return child.text.strip() if child is not None and child.text else None


def parse_pom(path: Path) -> ET.Element:
    """Accept Maven's namespaced and legacy namespace-less project forms."""
    root = ET.parse(path).getroot()
    if root.tag == "project":
        for element in root.iter():
            if isinstance(element.tag, str) and not element.tag.startswith("{"):
                element.tag = f"{{{MAVEN_NAMESPACE}}}{element.tag}"
    if root.tag != f"{{{MAVEN_NAMESPACE}}}project":
        fail(f"unsupported-pom-namespace pom={path}")
    return root


def files_below(path: Path) -> list[Path]:
    if path.is_file() or path.is_symlink():
        return [path]
    if not path.is_dir():
        return []
    return sorted(
        candidate
        for candidate in path.rglob("*")
        if candidate.is_file() or candidate.is_symlink()
    )


def hash_paths(root: Path, paths: list[Path]) -> str:
    digest = hashlib.sha256()
    for path in sorted(set(paths)):
        relative = path.relative_to(root).as_posix().encode()
        digest.update(relative)
        digest.update(b"\0")
        if path.is_symlink():
            digest.update(b"SYMLINK\0" + os.readlink(path).encode())
        else:
            data = path.read_bytes()
            if b"\0" not in data[:8000]:
                data = data.replace(b"\r\n", b"\n")
            digest.update(data)
        digest.update(b"\0")
    return digest.hexdigest()


def atomic_json(path: Path, value: dict[str, object]) -> None:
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


def resolve(value: str | None, values: dict[str, str]) -> str:
    result = value or ""
    for _ in range(20):
        updated = PROPERTY.sub(lambda match: values.get(match.group(1), match.group(0)), result)
        if updated == result:
            return result
        result = updated
    fail(f"property-cycle value={value}")
    return ""


@dataclass(eq=False)
class Model:
    pom: Path
    root: ET.Element
    parent: "Model | None" = None
    values: dict[str, str] | None = None
    coordinate: tuple[str, str] = ("", "")

    @property
    def directory(self) -> Path:
        return self.pom.parent

    @property
    def relative(self) -> str:
        return self.directory.as_posix()


class Lineage:
    def __init__(self, root: Path, profiles: set[str], test_mode: str):
        self.root = root
        self.profiles = profiles
        self.test_mode = test_mode
        self.models = self._load_models()
        self.reactor_models = self._active_reactor_models()
        self.policy_hash = hash_paths(
            root,
            [path for item in POLICY_PATHS for path in files_below(root / item)],
        )
        self.policy_hash = hashlib.sha256(
            f"{POLICY_VERSION}\0{self.policy_hash}".encode()
        ).hexdigest()
        self.production_sources: dict[Model, str] = {}
        self.test_sources: dict[Model, str] = {}
        self.pom_hashes: dict[Model, str] = {}
        self.base_hashes: dict[Model, str] = {}
        self.test_base_hashes: dict[Model, str] = {}
        self.production_edges: dict[Model, set[Model]] = {}
        self.test_edges: dict[Model, set[Model]] = {}
        self._initialize_hashes_and_edges()

    def _pom_files(self) -> list[Path]:
        ignored = {".git", "target", "node_modules", "node"}
        result = []
        for directory, names, files in os.walk(self.root):
            names[:] = sorted(name for name in names if name not in ignored)
            relative = Path(directory).relative_to(self.root)
            if "src" in relative.parts:
                names[:] = []
                continue
            if "pom.xml" in files:
                result.append(Path(directory) / "pom.xml")
        return sorted(result)

    def _load_models(self) -> list[Model]:
        models = [Model(path, parse_pom(path)) for path in self._pom_files()]
        by_path = {model.pom.resolve(): model for model in models}
        for model in models:
            parent_node = model.root.find("m:parent", NS)
            if parent_node is None:
                continue
            relative_node = parent_node.find("m:relativePath", NS)
            if relative_node is not None and not (relative_node.text or "").strip():
                continue
            relative = text(parent_node, "m:relativePath") or "../pom.xml"
            model.parent = by_path.get((model.directory / relative).resolve())

        resolving: set[Model] = set()

        def values_for(model: Model) -> dict[str, str]:
            if model.values is not None:
                return model.values
            if model in resolving:
                fail(f"parent-cycle pom={model.pom.relative_to(self.root)}")
            resolving.add(model)
            values = dict(values_for(model.parent)) if model.parent else {}
            parent_node = model.root.find("m:parent", NS)
            group = text(model.root, "m:groupId") or text(parent_node, "m:groupId") or values.get("project.groupId", "")
            artifact = text(model.root, "m:artifactId") or ""
            version = text(model.root, "m:version") or text(parent_node, "m:version") or values.get("project.version", "")
            if parent_node is not None:
                # OpenMRS modules declare their own api as
                # ${project.parent.artifactId}-api; dropping it loses a producer.
                values.update(
                    {
                        "project.parent.groupId": text(parent_node, "m:groupId") or "",
                        "project.parent.artifactId": text(parent_node, "m:artifactId") or "",
                        "project.parent.version": text(parent_node, "m:version") or "",
                    }
                )
            values.update(
                {
                    "project.groupId": group,
                    "pom.groupId": group,
                    "project.artifactId": artifact,
                    "pom.artifactId": artifact,
                    "project.version": version,
                    "pom.version": version,
                    "project.basedir": str(model.directory),
                    "basedir": str(model.directory),
                }
            )
            properties = model.root.find("m:properties", NS)
            if properties is not None:
                for child in properties:
                    values[child.tag.rsplit("}", 1)[-1]] = (child.text or "").strip()
            for key in list(values):
                values[key] = resolve(values[key], values)
            model.values = values
            model.coordinate = (resolve(group, values), resolve(artifact, values))
            resolving.remove(model)
            return values

        for model in models:
            values_for(model)
            if not all(model.coordinate):
                fail(
                    "unresolved-coordinate pom="
                    f"{model.pom.relative_to(self.root)} coordinate={model.coordinate}"
                )
        return models

    def _source_files(self, model: Model) -> tuple[list[Path], list[Path]]:
        source_root = model.directory / "src"
        production: list[Path] = []
        tests: list[Path] = []
        for path in files_below(source_root):
            relative = path.relative_to(source_root)
            first = relative.parts[0].lower() if relative.parts else ""
            (tests if first in TEST_ROOTS else production).append(path)
        production.extend(self._declared_resource_files(model, source_root))
        return production, tests

    def _declared_resource_files(self, model: Model, source_root: Path) -> list[Path]:
        """Files of POM-declared resource directories outside the module sources.

        They are packaged into the artifact, so they are production inputs: the
        SEKMET Authority API bundles the distro roles.csv this way.
        """
        files: list[Path] = []
        for resource in model.root.findall("m:build/m:resources/m:resource", NS):
            declared = resolve(text(resource, "m:directory"), model.values or {})
            if not declared:
                continue
            directory = Path(os.path.normpath(model.directory / declared))
            if directory == source_root or source_root in directory.parents:
                continue
            if directory != self.root and self.root not in directory.parents:
                fail(f"resource-outside-repository pom={model.pom.relative_to(self.root)} directory={declared}")
            includes = [(item.text or "").strip() for item in resource.findall("m:includes/m:include", NS)]
            for candidate in files_below(directory):
                relative = candidate.relative_to(directory).as_posix()
                if includes and not any(fnmatch.fnmatch(relative, pattern) for pattern in includes):
                    continue
                files.append(candidate)
        return files

    def _pom_lineage(self, model: Model) -> list[Path]:
        lineage: list[Path] = []
        current: Model | None = model
        while current is not None:
            lineage.append(current.pom)
            current = current.parent
        return lineage

    def _active_profiles(self, model: Model) -> list[ET.Element]:
        profiles = model.root.findall("m:profiles/m:profile", NS)
        explicit = [
            profile for profile in profiles if text(profile, "m:id") in self.profiles
        ]
        if explicit:
            return explicit
        return [
            profile
            for profile in profiles
            if text(profile, "m:activation/m:activeByDefault") == "true"
        ]

    def _active_reactor_models(self) -> set[Model]:
        by_pom = {model.pom.resolve(): model for model in self.models}
        root_model = by_pom.get((self.root / "pom.xml").resolve())
        if root_model is None:
            fail("active-reactor-root-missing")

        active: set[Model] = set()
        visiting: set[Model] = set()

        def visit(model: Model) -> None:
            if model in active:
                return
            if model in visiting:
                fail(f"active-reactor-cycle pom={model.pom.relative_to(self.root)}")
            visiting.add(model)
            module_nodes = list(model.root.findall("m:modules/m:module", NS))
            for profile in self._active_profiles(model):
                module_nodes.extend(profile.findall("m:modules/m:module", NS))
            for module_node in module_nodes:
                module_path = resolve((module_node.text or "").strip(), model.values or {})
                if not module_path:
                    fail(f"active-reactor-module-empty pom={model.pom.relative_to(self.root)}")
                candidate = (model.directory / module_path).resolve()
                child_pom = candidate if candidate.name == "pom.xml" else candidate / "pom.xml"
                child = by_pom.get(child_pom)
                if child is None:
                    fail(
                        "active-reactor-module-missing "
                        f"owner={model.pom.relative_to(self.root)} module={module_path}"
                    )
                visit(child)
            visiting.remove(model)
            active.add(model)

        visit(root_model)
        return active

    def _dependency_coordinates(self, model: Model) -> list[tuple[str, str, str]]:
        nodes = []
        owner: Model | None = model
        while owner is not None:
            nodes.extend(owner.root.findall("m:dependencies/m:dependency", NS))
            nodes.extend(owner.root.findall("m:build/m:plugins/m:plugin", NS))
            nodes.extend(owner.root.findall("m:build/m:extensions/m:extension", NS))
            for profile in self._active_profiles(owner):
                nodes.extend(profile.findall("m:dependencies/m:dependency", NS))
                nodes.extend(profile.findall("m:build/m:plugins/m:plugin", NS))
                nodes.extend(profile.findall("m:build/m:extensions/m:extension", NS))
            owner = owner.parent
        result = []
        values = model.values or {}
        for node in nodes:
            group = resolve(text(node, "m:groupId") or "org.apache.maven.plugins", values)
            artifact = resolve(text(node, "m:artifactId"), values)
            scope = resolve(text(node, "m:scope") or "compile", values)
            if group and artifact:
                result.append((group, artifact, scope))
        return result

    def _initialize_hashes_and_edges(self) -> None:
        by_coordinate: dict[tuple[str, str], set[Model]] = {}
        for model in self.models:
            by_coordinate.setdefault(model.coordinate, set()).add(model)
            production, tests = self._source_files(model)
            self.production_sources[model] = hash_paths(self.root, production)
            self.test_sources[model] = hash_paths(self.root, tests)
            pom_digest = hashlib.sha256()
            pom_digest.update(hash_paths(self.root, self._pom_lineage(model)).encode())
            pom_digest.update(b"\0policy\0" + self.policy_hash.encode())
            pom_digest.update(b"\0profiles\0" + ",".join(sorted(self.profiles)).encode())
            self.pom_hashes[model] = pom_digest.hexdigest()
            base = hashlib.sha256()
            base.update("\0".join(model.coordinate).encode())
            base.update(b"\0" + self.production_sources[model].encode())
            base.update(b"\0" + self.pom_hashes[model].encode())
            self.base_hashes[model] = base.hexdigest()
            test_base = hashlib.sha256()
            test_base.update(self.base_hashes[model].encode())
            test_base.update(b"\0" + self.test_sources[model].encode())
            self.test_base_hashes[model] = test_base.hexdigest()

        for model in self.models:
            production: set[Model] = set()
            tests: set[Model] = set()
            for group, artifact, scope in self._dependency_coordinates(model):
                candidates = by_coordinate.get((group, artifact), set()) - {model}
                tests.update(candidates)
                if scope != "test":
                    production.update(candidates)
            self.production_edges[model] = production
            self.test_edges[model] = tests

    def _closure(self, model: Model, include_tests: bool) -> set[Model]:
        edges = self.test_edges if include_tests else self.production_edges
        result: set[Model] = set()
        visiting: set[Model] = set()

        def visit(current: Model) -> None:
            if current in visiting:
                fail(f"local-dependency-cycle pom={current.pom.relative_to(self.root)}")
            visiting.add(current)
            for producer in edges[current]:
                if producer not in result:
                    result.add(producer)
                    visit(producer)
            visiting.remove(current)

        visit(model)
        result.discard(model)
        return result

    def metadata(self, model: Model) -> dict[str, object]:
        production_producers = {
            producer.pom.relative_to(self.root).as_posix(): self.base_hashes[producer]
            for producer in sorted(self._closure(model, False), key=lambda item: item.pom)
        }
        test_producers = {
            producer.pom.relative_to(self.root).as_posix(): self.test_base_hashes[producer]
            for producer in sorted(self._closure(model, True), key=lambda item: item.pom)
        }
        production_final = hashlib.sha256(
            json.dumps(
                {
                    "base": self.base_hashes[model],
                    "producers": production_producers,
                },
                sort_keys=True,
            ).encode()
        ).hexdigest()
        test_final = hashlib.sha256(
            json.dumps(
                {
                    "production": production_final,
                    "source": self.test_sources[model],
                    "producers": test_producers,
                },
                sort_keys=True,
            ).encode()
        ).hexdigest()
        return {
            "schemaVersion": SCHEMA,
            "module": model.pom.parent.relative_to(self.root).as_posix(),
            "coordinate": ":".join(model.coordinate),
            "production": {
                "source": self.production_sources[model],
                "pomLineage": self.pom_hashes[model],
                "producers": production_producers,
                "final": production_final,
            },
            "test": {
                "source": self.test_sources[model],
                "producers": test_producers,
                "final": test_final,
                "built": True,
            },
        }

    def source_models(self) -> list[Model]:
        candidates = [
            model
            for model in self.models
            if model in self.reactor_models
            and (model.directory / "src").is_dir()
        ]
        excluded = {
            model
            for model in candidates
            if model.directory.relative_to(self.root).as_posix()
            in RESET_OWNED_PACKAGING_MODELS
        }
        for model in excluded:
            consumers = sorted(
                consumer.directory.relative_to(self.root).as_posix()
                for consumer, producers in self.production_edges.items()
                if model in producers
            )
            if consumers:
                fail(
                    "reset-owned-packaging-has-consumers "
                    f"module={model.directory.relative_to(self.root).as_posix()} "
                    f"consumers={','.join(consumers)}"
                )
        return [model for model in candidates if model not in excluded]


def changed_producers(old: dict[str, object], new: dict[str, object]) -> list[str]:
    old_producers = old.get("producers", {}) if isinstance(old, dict) else {}
    new_producers = new.get("producers", {}) if isinstance(new, dict) else {}
    keys = set(old_producers) | set(new_producers)
    return sorted(key for key in keys if old_producers.get(key) != new_producers.get(key))


# maven-dependency-plugin records each unpacked archive in this directory and
# skips the unpack while a marker survives, so it is removed with test-classes.
UNPACK_MARKERS = "dependency-maven-plugin-markers"


def invalidate_production(target: Path) -> None:
    for name in ("classes", "test-classes", "generated-sources", "generated-test-sources", UNPACK_MARKERS):
        shutil.rmtree(target / name, ignore_errors=True)
    if target.is_dir():
        for artifact in target.iterdir():
            if artifact.is_file() and artifact.suffix in {".jar", ".war", ".zip", ".omod"}:
                if artifact.suffix == ".omod":
                    shutil.rmtree(target / artifact.stem, ignore_errors=True)
                artifact.unlink()


def invalidate_tests(target: Path) -> None:
    for name in ("test-classes", "generated-test-sources", UNPACK_MARKERS):
        shutil.rmtree(target / name, ignore_errors=True)
    if target.is_dir():
        for artifact in target.iterdir():
            name = artifact.name.lower()
            if artifact.is_file() and artifact.suffix == ".jar" and ("-test" in name or "tests-" in name):
                artifact.unlink()


def prepare(lineage: Lineage, selection_output: Path | None = None) -> None:
    production_count = 0
    test_count = 0
    selected: set[str] = set()
    full_reactor = False
    for model in lineage.source_models():
        target = model.directory / "target"
        stable_path = target / STABLE
        pending_path = target / PENDING
        current = lineage.metadata(model)
        old = None
        if stable_path.is_file():
            try:
                old = json.loads(stable_path.read_text())
            except (json.JSONDecodeError, OSError):
                old = None
        atomic_json(pending_path, current)

        causes: list[str] = []
        if old is None or old.get("schemaVersion") != SCHEMA:
            causes.append("unseeded")
            full_reactor = True
        else:
            old_production = old["production"]
            new_production = current["production"]
            if old_production.get("source") != new_production.get("source"):
                causes.append("production-source")
            if old_production.get("pomLineage") != new_production.get("pomLineage"):
                causes.append("pom-lineage")
            causes.extend(
                f"producer:{producer}"
                for producer in changed_producers(old_production, new_production)
            )
        if causes:
            invalidate_production(target)
            production_count += 1
            selected.add(str(current["module"]))
            print(f"MAVEN_INVALIDATE module={current['module']} causes={','.join(causes)}")
            continue

        old_test = old["test"]
        new_test = current["test"]
        test_causes = []
        if old_test.get("source") != new_test.get("source"):
            test_causes.append("test-source")
        test_causes.extend(
            f"test-producer:{producer}"
            for producer in changed_producers(old_test, new_test)
        )
        if not old_test.get("built") or old_test.get("final") != new_test.get("final"):
            test_causes.append("test-mode" if not old_test.get("built") else "test-lineage")
            invalidate_tests(target)
            test_count += 1
            selected.add(str(current["module"]))
            print(
                f"MAVEN_INVALIDATE_TEST module={current['module']} "
                f"causes={','.join(sorted(set(test_causes)))}"
            )
    for module in sorted(selected):
        print(f"MAVEN_SELECTED_PROJECT module={module}")
    if selection_output is not None:
        selection_output.parent.mkdir(parents=True, exist_ok=True)
        temporary = selection_output.with_name(f".{selection_output.name}.{os.getpid()}.new")
        temporary.write_text(
            "@full\n" if full_reactor else "".join(f"{module}\n" for module in sorted(selected))
        )
        os.replace(temporary, selection_output)
    print(
        f"MAVEN_CACHE_PREPARE=PASS modules={len(lineage.source_models())} "
        f"production_invalidated={production_count} test_invalidated={test_count} "
        f"selected={len(selected)} full_reactor={str(full_reactor).lower()}"
    )


def sha_line(path: Path) -> bytes:
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return f"{digest}  {path}\n".encode()


def legacy_hashes(lineage: Lineage) -> dict[Model, str]:
    graph = hashlib.sha256()
    for pom in sorted(model.pom for model in lineage.models):
        graph.update(sha_line(pom))
    mvn = lineage.root / ".mvn"
    for path in files_below(mvn):
        graph.update(sha_line(path))
    graph_hash = graph.hexdigest()
    result = {}
    for model in lineage.source_models():
        digest = hashlib.sha256()
        digest.update(f"{graph_hash}  reactor-pom-graph\n".encode())
        for path in files_below(model.directory / "src"):
            digest.update(sha_line(path))
        result[model] = digest.hexdigest()
    return result


def legacy_migration_candidates(root: Path) -> list[Path]:
    candidates = []
    ignored = {
        ".git",
        "coverage",
        "dist",
        "node",
        "node_modules",
        "src",
    }
    for directory, names, files in os.walk(root):
        path = Path(directory)
        if path.name == "target":
            names[:] = []
            model_dir = path.parent
            if (
                LEGACY in files
                and STABLE not in files
                and (model_dir / "pom.xml").is_file()
                and (model_dir / "src").is_dir()
            ):
                candidates.append(path / LEGACY)
            continue
        names[:] = sorted(name for name in names if name not in ignored)
    return sorted(candidates)


def migrate(lineage: Lineage) -> None:
    if not (lineage.root / "pom.xml").is_file():
        print("MAVEN_CACHE_MIGRATE=PASS verified=0 skipped=0 empty=true")
        return
    legacy = legacy_hashes(lineage)
    verified = 0
    skipped = 0
    for model in lineage.source_models():
        target = model.directory / "target"
        stable = target / STABLE
        if stable.is_file():
            continue
        old = target / LEGACY
        if old.is_file() and old.read_text().strip() == legacy[model]:
            atomic_json(stable, lineage.metadata(model))
            verified += 1
        else:
            skipped += 1
    print(f"MAVEN_CACHE_MIGRATE=PASS verified={verified} skipped={skipped}")


def pending_lineages(root: Path) -> list[Path]:
    pending_files = []
    ignored = {".git", "target", "node_modules", "node"}
    for directory, names, files in os.walk(root):
        names[:] = sorted(name for name in names if name not in ignored)
        model_dir = Path(directory)
        if "pom.xml" in files and (model_dir / "src").is_dir():
            pending = model_dir / "target" / PENDING
            if pending.is_file():
                pending_files.append(pending)
    return sorted(pending_files)


def promote_pending(pending: Path) -> None:
    stable = pending.with_name(STABLE)
    os.replace(pending, stable)
    for legacy in (stable.with_name(LEGACY), stable.with_name(f"{LEGACY}.pending")):
        if legacy.is_file():
            legacy.unlink()


def finalize(root: Path) -> None:
    finalized = 0
    for pending in pending_lineages(root):
        promote_pending(pending)
        finalized += 1
    print(f"MAVEN_CACHE_FINALIZE=PASS finalized={finalized}")


def _normalized_archive_payload(name: str, payload: bytes) -> bytes:
    # Maven Archiver writes the current wall clock as a leading comment in
    # pom.properties. It has no runtime meaning and is the only observed byte
    # drift when an unchanged OMOD is repackaged. Preserve and hash every
    # actual coordinate line, class, resource and manifest attribute.
    if name.endswith("/pom.properties") and "/META-INF/maven/" in f"/{name}":
        lines = [line for line in payload.splitlines() if not line.startswith(b"#")]
        return b"\n".join(lines) + (b"\n" if lines else b"")
    return payload


def archive_content_fingerprint(payload: bytes, depth: int = 0) -> bytes:
    """Hash archive behavior recursively while ignoring ZIP container metadata."""
    if depth > 12:
        fail("nested-archive-depth-exceeded")
    try:
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            digest = hashlib.sha256()
            for entry in sorted(archive.infolist(), key=lambda item: item.filename):
                if entry.is_dir():
                    continue
                content = _normalized_archive_payload(entry.filename, archive.read(entry))
                digest.update(entry.filename.encode())
                digest.update(b"\0")
                try:
                    nested = archive_content_fingerprint(content, depth + 1)
                except zipfile.BadZipFile:
                    nested = b"RAW\0" + hashlib.sha256(content).digest()
                digest.update(nested)
                digest.update(b"\0")
            return b"ZIP\0" + digest.digest()
    except zipfile.BadZipFile:
        if depth == 0:
            raise
        raise


def compare_archive_directories(expected: Path, actual: Path, pattern: str) -> bool:
    if not expected.is_dir() or not actual.is_dir():
        fail(f"archive-directory-missing expected={expected} actual={actual}")
    expected_files = {
        path.relative_to(expected).as_posix(): path
        for path in expected.glob(pattern)
        if path.is_file()
    }
    actual_files = {
        path.relative_to(actual).as_posix(): path
        for path in actual.glob(pattern)
        if path.is_file()
    }
    if not expected_files:
        fail(f"archive-reference-empty expected={expected} pattern={pattern}")
    missing = sorted(set(expected_files) - set(actual_files))
    unexpected = sorted(set(actual_files) - set(expected_files))
    changed: list[str] = []
    for name in sorted(set(expected_files) & set(actual_files)):
        try:
            expected_digest = archive_content_fingerprint(expected_files[name].read_bytes())
            actual_digest = archive_content_fingerprint(actual_files[name].read_bytes())
        except (OSError, zipfile.BadZipFile, RuntimeError) as exc:
            fail(f"archive-unreadable name={name} error={exc}")
        if expected_digest != actual_digest:
            changed.append(name)
    if missing or unexpected or changed:
        print(
            "MAVEN_RUNTIME_ARCHIVE_EQUIVALENCE=FAIL "
            f"missing={','.join(missing) or '-'} "
            f"unexpected={','.join(unexpected) or '-'} "
            f"changed={','.join(changed) or '-'}",
            file=sys.stderr,
        )
        return False
    print(
        "MAVEN_RUNTIME_ARCHIVE_EQUIVALENCE=PASS "
        f"archives={len(expected_files)} pattern={pattern}"
    )
    return True


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "operation",
        choices=("migrate", "prepare", "finalize", "compare-archives"),
    )
    parser.add_argument("root", type=Path)
    parser.add_argument("--test-mode", choices=("package", "run"), default="package")
    parser.add_argument("--profiles", default="distro,frontend")
    parser.add_argument("--actual", type=Path)
    parser.add_argument("--pattern", default="*.omod")
    parser.add_argument("--selection-output", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    if not root.is_absolute():
        fail(f"root-not-absolute={root}")
    if args.operation == "compare-archives":
        if args.actual is None:
            fail("compare-archives-requires-actual")
        raise SystemExit(
            0
            if compare_archive_directories(root, args.actual.resolve(), args.pattern)
            else 1
        )
    if args.operation == "finalize":
        finalize(root)
        return
    if not (root / "pom.xml").is_file():
        if args.operation == "migrate":
            print("MAVEN_CACHE_MIGRATE=PASS verified=0 skipped=0 empty=true")
            return
        fail(f"missing-root-pom={root / 'pom.xml'}")
    if args.operation == "migrate" and not legacy_migration_candidates(root):
        print("MAVEN_CACHE_MIGRATE=PASS verified=0 skipped=0 fast=true")
        return
    lineage = Lineage(root, set(filter(None, args.profiles.split(","))), args.test_mode)
    migrate(lineage) if args.operation == "migrate" else prepare(
        lineage,
        args.selection_output.resolve() if args.selection_output else None,
    )


if __name__ == "__main__":
    main()
