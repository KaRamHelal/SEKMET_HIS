#!/usr/bin/env python3
"""Render the exploratory architecture view from the component lock and native manifests.

This is a diagnostic projection, separate from the component-lock guard in
application-component-graph.py. It reuses that owner's constants and native
readers; it never resolves a deployment or reads the process environment.
"""

from __future__ import annotations

import argparse
import ast
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys


def _component_graph():
    path = Path(__file__).resolve().parent / "application-component-graph.py"
    spec = importlib.util.spec_from_file_location("srx_application_component_graph", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


_COMPONENTS = _component_graph()
ROOT = _COMPONENTS.ROOT
LOCK = _COMPONENTS.LOCK
SPA = _COMPONENTS.SPA
DISTRO = _COMPONENTS.DISTRO
REFERENCE_DISTRO_POM = _COMPONENTS.REFERENCE_DISTRO_POM
OZONE_POM = _COMPONENTS.OZONE_POM
odoo_manifest_candidates = _COMPONENTS.odoo_manifest_candidates
safe_odoo_manifest = _COMPONENTS.safe_odoo_manifest
atomic_write_text = _COMPONENTS.atomic_write_text

# Architecture documentation is a projection of the existing graph and manifests.
# It deliberately does not resolve a deployment or read the process environment.
ARCHITECTURE_VIEW = ROOT / "docs/architecture/system-graph.html"


def load_graph_owner(name: str, relative: str):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def architecture_graph(locked: dict[str, object]) -> dict[str, object]:
    """Render declared relationships, reusing the native assembly/lineage owners."""
    import yaml
    nodes: dict[str, dict] = {}
    edges: dict[tuple[str, str, str], set[str]] = {}
    inputs: set[str] = set()
    notes: list[str] = []

    def read(path: str) -> str:
        inputs.add(path)
        return (ROOT / path).read_text(encoding="utf-8")

    def node(key: str, label: str, kind: str, source: str, status="declared", detail="") -> str:
        if key not in nodes:
            nodes[key] = dict(id=key, label=label, kind=kind, sources=[], status=status, detail=detail)
        if source and source not in nodes[key]["sources"]:
            nodes[key]["sources"].append(source)
        return key

    def edge(consumer: str, dependency: str, relationship: str, source: str) -> None:
        if consumer != dependency:
            edges.setdefault((consumer, dependency, relationship), set()).add(source)

    def file_node(path: str, kind="input") -> str:
        if not (ROOT / path).exists():
            raise SystemExit(f"architecture input is absent: {path}")
        return node("file:" + path, path, kind, path)

    source_owners = locked["sourceOwners"]
    for item in source_owners:
        node("owner:" + item["target"], item["target"], "source owner", item["target"],
             "imported", f"{item['repository']} @ {item['commit']} · {item['version']}")
    sources = sorted((item["target"] for item in source_owners), key=len, reverse=True)

    def owning_source(path: str) -> str | None:
        return next((p for p in sources if path == p or path.startswith(p + "/")), None)

    def attach_source(key: str, path: str) -> None:
        owner = owning_source(path)
        if owner:
            edge("owner:" + owner, key, "contains", "import-manifest.csv")

    tracked = subprocess.check_output(
        ["git", "ls-files", "-z"], cwd=ROOT,
    ).decode().split("\0")
    excluded = {"node_modules", "target", ".git", "fixtures", "__fixtures__", "test", "tests", "testdata"}
    manifests = [p for p in tracked if p and not p.startswith("source-material/")
                 and not excluded.intersection(Path(p).parts)]
    read("import-manifest.csv")
    read("deploy/stack-contract.json")
    read("deploy/application-component-lock.json")
    assembly = locked["assemblies"]

    # Read exactly the same Maven models, profiles and local producer edges used
    # by the release fingerprint owner. Do not invent another POM resolver.
    lineage_owner = load_graph_owner("srx_arch_maven", "tools/maven-cache-lineage.py")
    lineage = lineage_owner.Lineage(ROOT, {"distro", "frontend", "orthanc"}, "package")
    models = [m for m in lineage.models if not m.pom.relative_to(ROOT).as_posix().startswith("source-material/")]
    model_ids = {}
    for model in models:
        path = model.pom.relative_to(ROOT).as_posix()
        inputs.add(path)
        key = "maven:" + path
        model_ids[model] = node(key, ":".join(model.coordinate), "Maven", path,
                               "reactor" if model in lineage.reactor_models else "retained",
                               "version " + model.values.get("project.version", ""))
        attach_source(key, path)
    for model, key in model_ids.items():
        path = model.pom.relative_to(ROOT).as_posix()
        if model.parent in model_ids:
            edge(key, model_ids[model.parent], "inherits", path)
        for producer in lineage.test_edges[model]:
            if producer in model_ids:
                relation = "production dependency" if producer in lineage.production_edges[model] else "test dependency"
                edge(key, model_ids[producer], relation, path)
    # An OMOD is packaged from the one child module its distro consumes, not
    # from the aggregator POM, so dependency walks reach the module's code.
    distro_models = [m for m in model_ids if m.pom in (REFERENCE_DISTRO_POM, OZONE_POM)]
    distro_consumed = {p for m in distro_models for p in lineage.production_edges[m]}
    for name, policy in assembly["openmrsOmodPolicies"].items():
        path = policy["sourcePath"]
        key = node("omod:" + name, name, "OpenMRS OMOD", path, "assembled", policy["version"])
        producers = [mid for model, mid in model_ids.items() if model in distro_consumed
                     and (model.directory.relative_to(ROOT).as_posix() + "/").startswith(path + "/")]
        if len(producers) != 1:
            raise SystemExit(f"architecture cannot resolve the distro-consumed module of OMOD {name}: {producers}")
        edge(key, producers[0], "packaged from", REFERENCE_DISTRO_POM.relative_to(ROOT).as_posix())
        edge("service:openmrs", key, "assembles", DISTRO.relative_to(ROOT).as_posix())

    # JS/TS packages include the canonical O3 workspace and independently owned
    # imaging / Analytics workspaces. A name match in another owner is not a
    # dependency resolution and must never be drawn as one.
    root_package = json.loads(read("package.json"))
    o3_paths = {p.relative_to(ROOT).as_posix() for pattern in root_package["workspaces"]
                for p in ROOT.glob(pattern + "/package.json")}
    packages = {}
    for path in manifests:
        if not path.endswith("package.json"):
            continue
        pkg = json.loads(read(path))
        if not pkg.get("name"):
            continue
        family = "O3" if path in o3_paths else owning_source(path) or str(Path(path).parent)
        key = node("npm:" + path, pkg["name"], "O3 package" if path in o3_paths else "JS package", path,
                   "assembled" if path in o3_paths and pkg["name"] in assembly["o3Modules"] else "source package",
                   "version " + str(pkg.get("version", "unspecified")))
        packages[path] = (pkg, family, key)
        attach_source(key, path)
    for path, (pkg, family, key) in packages.items():
        for field in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
            for name in pkg.get(field, {}):
                for other, (target, target_family, target_key) in packages.items():
                    if family == target_family and name == target["name"]:
                        edge(key, target_key, field, path)
        if path in o3_paths and pkg["name"] in assembly["o3Modules"]:
            edge("service:frontend", key, "assembles", SPA.relative_to(ROOT).as_posix())
    missing_o3 = set(assembly["o3Modules"]) - {p[0]["name"] for p in packages.values() if p[1] == "O3"}
    if missing_o3:
        raise SystemExit("architecture lacks assembled O3 sources: " + ", ".join(sorted(missing_o3)))

    # The Odoo lock owns native selection, auto-install and dependency closure.
    # Retained addons stay visible, with their own manifest and declared edges.
    active_odoo = assembly["odoo"]["resolvedSourceClosure"]
    odoo = {}
    for path in odoo_manifest_candidates():
        rel = path.relative_to(ROOT).as_posix()
        values = safe_odoo_manifest(path)
        name = path.parent.name
        active = name in active_odoo and active_odoo[name]["manifest"] == rel
        key = node("odoo:" + rel, name, "Odoo addon", rel,
                   active_odoo[name]["classification"] if active else "retained",
                   "version " + str(values.get("version", "unspecified")))
        inputs.add(rel)
        odoo[rel] = (name, values, key, active)
        attach_source(key, rel)
        if active:
            edge("service:odoo", key, "resolved addon", "deploy/application-component-lock.json")
    for rel, (name, values, key, active) in odoo.items():
        for dependency in values.get("depends", []):
            candidates = [v for v in odoo.values() if v[0] == dependency and (v[3] or dependency not in active_odoo)]
            for candidate in candidates:
                edge(key, candidate[2], "depends" if len(candidates) == 1 else "retained candidate", rel)
            if active and not candidates:
                raise SystemExit(f"architecture lacks active Odoo dependency: {name} -> {dependency}")

    # Python distribution metadata is inspected as AST, never executed.
    python_packages = {}
    for path in manifests:
        if not path.endswith("/setup.py") or not owning_source(path):
            continue
        try:
            tree = ast.parse(read(path))
        except SyntaxError:
            notes.append(f"Legacy Python syntax: {path}; source/build ownership still shown.")
            continue
        for call in ast.walk(tree):
            if not isinstance(call, ast.Call) or not isinstance(call.func, (ast.Name, ast.Attribute)):
                continue
            if (call.func.id if isinstance(call.func, ast.Name) else call.func.attr) != "setup":
                continue
            kwargs = {k.arg: k.value for k in call.keywords}
            name_node = kwargs.get("name")
            name = name_node.value if isinstance(name_node, ast.Constant) and isinstance(name_node.value, str) else Path(path).parent.name
            key = node("python:" + path, name, "Python package", path, "source package")
            attach_source(key, path)
            dependencies = []
            dep_ast = kwargs.get("install_requires")
            if dep_ast is not None:
                if not isinstance(dep_ast, (ast.List, ast.Tuple)):
                    notes.append(f"Dynamic Python dependencies: {path}; inspect native metadata.")
                dependencies = [s.value for s in ast.walk(dep_ast) if isinstance(s, ast.Constant) and isinstance(s.value, str)]
            python_packages[name.lower().replace("_", "-")] = (key, dependencies, path)
    for key, dependencies, path in python_packages.values():
        for dependency in dependencies:
            name = re.split(r"[<>=!~;\[\s]", dependency, 1)[0].lower().replace("_", "-")
            if name in python_packages:
                edge(key, python_packages[name][0], "install dependency", path)

    # Build scheduling and source inputs belong to stack-contract.json.
    contract = json.loads(read("deploy/stack-contract.json"))
    build_units = contract["buildUnits"]
    for name, unit in build_units.items():
        key = node("build:" + name, name, "build unit", "deploy/stack-contract.json",
                   "conditional" if unit.get("enabledBy") else "build input",
                   unit.get("enabledBy", "") or unit["executor"])
        for dependency in unit.get("dependsOn", []):
            edge(key, "build:" + dependency, "build depends on", "deploy/stack-contract.json")
        paths = list(unit["inputs"])
        for dependency, selectors in unit.get("dependencyInputs", {}).items():
            paths.extend(selectors)
        for path in paths:
            if path == "@maven-graph":
                for model, mid in model_ids.items():
                    if model in lineage.reactor_models:
                        edge(key, mid, "reactor input", "deploy/stack-contract.json")
                continue
            path = path.removeprefix("@maven-production:")
            if path.startswith("@"):
                raise SystemExit(f"unhandled architecture selector: {path}")
            target = file_node(path)
            owner = owning_source(path)
            if owner:
                edge(target, "owner:" + owner, "source owner", "import-manifest.csv")
            edge(key, target, "build input", "deploy/stack-contract.json")
            for item in list(nodes.values()):
                if item["id"] == target or item["kind"] == "input":
                    continue
                if any(src == path or src.startswith(path + "/") for src in item["sources"]):
                    edge(target, item["id"], "includes", "deploy/stack-contract.json")

    # Native YAML loading is shared with the existing Authority static owner.
    # These are source declarations, not a home-grown docker compose renderer.
    compose_owner = load_graph_owner("srx_arch_compose", "tools/check-sekmet-authority-portal.py")
    listing = "deploy/compose/docker-compose-files.txt"
    compose_paths = [p.strip() for p in read(listing).splitlines() if p.strip() and not p.startswith("#")]
    for path in ("deploy/secrets/docker-compose.yml",):
        if path not in compose_paths:
            compose_paths.append(path)
    # A mount of ${VAR} where the wrapper-sourced Ozone utils export
    # VAR=$DISTRO_PATH/binaries/<dir> carries the reactor artifacts the Ozone
    # distro POM copies to binaries/<dir>. Both are read statically.
    utils = "ozone/ozone-docker-compose/scripts/utils.sh"
    binary_dirs = dict(re.findall(r"^\s*export\s+([A-Z][A-Z0-9_]*)=\$DISTRO_PATH/binaries/(\S+?)/?\s*$", read(utils), re.M))
    ozone_model = next(m for m in model_ids if m.pom == OZONE_POM)
    by_coordinate = {m.coordinate: mid for m, mid in model_ids.items() if m in lineage.reactor_models}
    binary_producers: dict[str, set[str]] = {}
    for item in ozone_model.root.iter("{http://maven.apache.org/POM/4.0.0}artifactItem"):
        def value(tag: str) -> str:
            found = item.find("{http://maven.apache.org/POM/4.0.0}" + tag)
            return lineage_owner.resolve((found.text or "").strip() if found is not None else "", ozone_model.values)
        output = value("outputDirectory")
        producer = by_coordinate.get((value("groupId"), value("artifactId")))
        if producer and "/binaries/" in output:
            binary_producers.setdefault(output.split("/binaries/", 1)[1].rstrip("/"), set()).add(producer)
    mount_producers = {var: binary_producers[d] for var, d in binary_dirs.items() if d in binary_producers}
    unresolved_routes = sorted(v for v in binary_dirs if v.endswith("_ROUTES_PATH") and v not in mount_producers)
    if unresolved_routes:
        raise SystemExit("architecture cannot resolve EIP route mounts: " + ", ".join(unresolved_routes))
    services = set()
    compose_docs = []
    for path in compose_paths:
        doc = yaml.load(read(path), Loader=compose_owner.ComposeLoader) or {}
        compose_docs.append((path, doc))
        for name, service in (doc.get("services") or {}).items():
            services.add(name)
            node("service:" + name, name, "service", path,
                 "secrets project" if "/secrets/" in path else "declared",
                 "Ordered Compose declarations; resolve selection through srx-compose.sh config on VPS.")
            conditions = []
            if path.endswith("-sso.yml") or path.endswith("/docker-compose-keycloak.yml"):
                conditions.append("file selected with ENABLE_SSO")
            if service.get("profiles"):
                conditions.append("profiles: " + ", ".join(service["profiles"]))
            if conditions:
                annotation = " · " + "; ".join(conditions)
                if annotation not in nodes["service:" + name]["detail"]:
                    nodes["service:" + name]["detail"] += annotation
    for path, doc in compose_docs:
        for name, service in (doc.get("services") or {}).items():
            key = "service:" + name
            for dependency, condition in (service.get("depends_on") or {}).items() if isinstance(service.get("depends_on"), dict) else [(d, {}) for d in (service.get("depends_on") or [])]:
                if dependency not in services:
                    raise SystemExit(f"architecture has unknown Compose dependency: {name} -> {dependency}")
                relation = "declares dependency"
                if isinstance(condition, dict) and condition.get("condition"):
                    relation += ": " + condition["condition"]
                edge(key, "service:" + dependency, relation, path)
            for mount in service.get("volumes", []):
                if isinstance(mount, str):
                    parts = re.split(r":(?![^{}]*\})", mount)
                    source, target = (parts[0], parts[1]) if len(parts) > 1 else ("", parts[0])
                else:
                    source, target = mount.get("source", ""), mount.get("target", "")
                if not source:
                    source = "anonymous:" + name + ":" + target
                # Store symbolic declarations only, never materialized values.
                kind = "mount" if "/" in source or "PATH" in source else "volume"
                storage = node("mount:" + source, source, kind, path, "declared",
                               "A source declaration; later !reset/!override may replace this mount.")
                edge(key, storage, "declares mount at " + target, path)
                variable = re.fullmatch(r"\$\{([A-Z][A-Z0-9_]*)\}", source)
                for producer in sorted(mount_producers.get(variable[1], ()) if variable else ()):
                    edge(storage, producer, "distro binary", OZONE_POM.relative_to(ROOT).as_posix())
            for network in service.get("networks", []):
                nid = node("network:" + network, network, "network", path)
                edge(key, nid, "declares network", path)
            env = service.get("environment") or {}
            env_values = env.values() if isinstance(env, dict) else env
            raw = " ".join(str(v) for v in env_values)
            for variable in re.findall(r"\$\{([A-Z][A-Z0-9_]*)(?::[^}]*)?\}", raw):
                if not re.fullmatch(r"(?:[A-Z_]*DB_NAME(?:_[A-Z]+)?|[A-Z_]*DATABASE|KEYCLOAK_DB|SUPERSET_DB|KEYCLOAK_DB_SCHEMA)", variable):
                    continue
                db = node("database:" + variable, variable, "database", path, "symbolic",
                          "Database/schema identity variable; values stay in their native configuration owner.")
                edge(key, db, "references database identity", path)
            image = str(service.get("image", ""))
            match = re.match(r"srx-his/([^:]+):", image)
            if match and match[1] in build_units:
                edge(key, "build:" + match[1], "declares built image", path)
            elif name in build_units and service.get("build"):
                edge(key, "build:" + name, "declares build", path)
    for name in assembly["defaultRuntimeServices"]:
        if name not in services:
            raise SystemExit(f"architecture misses inventory service: {name}")

    # Go modules and retained Android projects have their own native boundaries.
    go_modules = {}
    for path in manifests:
        if not path.endswith("go.mod"):
            continue
        raw = read(path)
        match = re.search(r"^module\s+(\S+)", raw, re.M)
        if not match:
            continue
        name = match[1]
        key = node("go:" + path, name, "Go module", path, "source module")
        go_modules[name] = (key, path, raw)
        attach_source(key, path)
    for key, path, raw in go_modules.values():
        for name, (target, _, _) in go_modules.items():
            if re.search(r"^\s*(?:replace\s+)?" + re.escape(name) + r"\s+", raw, re.M):
                edge(key, target, "declared module dependency", path)
    for path in manifests:
        if not path.endswith("settings.gradle"):
            continue
        raw = read(path)
        projects = {}
        for declaration in re.findall(r"^\s*include\s+(.+)$", raw, re.M):
            for name in re.findall(r"['\"](:[^'\"]+)['\"]", declaration):
                source = (Path(path).parent / name.lstrip(":").replace(":", "/") / "build.gradle").as_posix()
                if not (ROOT / source).is_file():
                    continue
                key = node("gradle:" + source, name, "Gradle project", source, "retained")
                projects[name] = (key, source)
                attach_source(key, source)
        for key, source in projects.values():
            raw = read(source)
            for match in re.findall(r"project\s*\(\s*(?:path:\s*)?['\"](:[^'\"]+)['\"]", raw):
                if match in projects:
                    edge(key, projects[match][0], "project dependency", source)

    # Bake's literal target/context declarations and native Dockerfile stage
    # references expose the shared framework and named source contexts. Preserve
    # unresolved expressions; never evaluate HCL or pretend this renders a build.
    bake_path = "deploy/build/docker-bake.hcl"
    bake = read(bake_path)
    bake_targets = dict(re.findall(r'^target "([^"]+)"\s*\{\n(.*?)^\}', bake, re.M | re.S))
    for name in bake_targets:
        node("bake:" + name, name, "Bake target", bake_path)
        if name in build_units:
            edge("build:" + name, "bake:" + name, "schedules target", "deploy/stack-contract.json")
    docker_files = {}

    def docker_stages(path: str, context: str, contexts: dict[str, str]) -> list[str]:
        if path in docker_files:
            return docker_files[path]
        raw = read(path)
        # Join Docker's logical instruction lines; only FROM and COPY/ADD source
        # references are represented, not shell commands or ARG values.
        raw = re.sub(r"\\\r?\n", " ", raw)
        stages, current = {}, None
        refs = []
        for line in raw.splitlines():
            line = line.strip()
            match = re.match(r"FROM\s+(?:--\S+\s+)*(\S+)(?:\s+AS\s+(\S+))?", line, re.I)
            if match:
                base, name = match[1], match[2] or str(len(stages))
                current = node("docker:" + path + ":" + name, name, "Docker stage", path)
                stages[name] = current
                refs.append((current, base, "FROM"))
            if current and re.match(r"(?:COPY|ADD)\s", line, re.I):
                match = re.search(r"--from=(\S+)", line)
                if match:
                    refs.append((current, match[1], "COPY from"))
                else:
                    instruction = re.sub(r"^(?:COPY|ADD)\s+(?:--\S+\s+)*", "", line, flags=re.I)
                    if instruction.startswith("["):
                        try:
                            paths = json.loads(instruction)[:-1]
                        except ValueError:
                            notes.append(f"Unparsed COPY declaration: {path}")
                            paths = []
                    else:
                        paths = instruction.split()[:-1]
                    for value in paths:
                        if "$" in value or "*" in value or value.startswith("http"):
                            continue
                        candidate = Path(os.path.normpath(str(Path(context) / value)))
                        if candidate.is_absolute() or ".." in candidate.parts:
                            continue
                        if (ROOT / candidate).exists():
                            src = candidate.as_posix()
                            owner = owning_source(src)
                            target = "owner:" + owner if owner else file_node(src)
                            edge(current, target, "COPY source", path)
        for consumer, reference, relation in refs:
            target = stages.get(reference) or contexts.get(reference)
            if reference.isdigit() and int(reference) < len(stages):
                target = list(stages.values())[int(reference)]
            if target:
                edge(consumer, target, relation, path)
        docker_files[path] = list(stages.values())
        return docker_files[path]

    for name, body in bake_targets.items():
        fields = dict(re.findall(r'^\s*(context|dockerfile|target)\s*=\s*"([^"]+)"', body, re.M))
        mappings = {}
        block = re.search(r"\bcontexts\s*=\s*\{(.*?)^\s*\}", body, re.M | re.S)
        if block:
            for alias, value in re.findall(r'^\s*([\w-]+)\s*=\s*"([^"]+)"', block[1], re.M):
                if value.startswith("target:"):
                    target = "bake:" + value.removeprefix("target:")
                elif value.startswith("${REPO_ROOT}/"):
                    relative = value.removeprefix("${REPO_ROOT}/")
                    target = "owner:" + relative if relative in sources else file_node(relative)
                else:
                    target = node("context:" + value, value, "build context", bake_path, "symbolic")
                mappings[alias] = target
                edge("bake:" + name, target, "context " + alias, bake_path)
        context = fields.get("context", "").replace("${REPO_ROOT}/", "")
        if context in ("${SRX_MAVEN_SOURCE_CONTEXT}", "${REPO_ROOT}"):
            context = "."
        if "$" in context:
            notes.append(f"Dynamic Bake context: {name}; lifecycle selects the exact source snapshot.")
            continue
        dockerfile = fields.get("dockerfile", "Dockerfile")
        path = (Path(context) / dockerfile).as_posix()
        if not (ROOT / path).is_file():
            raise SystemExit(f"architecture cannot locate Bake Dockerfile: {name}: {path}")
        stages = docker_stages(path, context, mappings)
        selected = "docker:" + path + ":" + fields["target"] if fields.get("target") else stages[-1]
        if selected not in nodes:
            raise SystemExit(f"architecture cannot locate Bake target stage: {selected}")
        edge("bake:" + name, selected, "selects stage", bake_path)

    for path, doc in compose_docs:
        for name, service in (doc.get("services") or {}).items():
            build = service.get("build")
            if not isinstance(build, dict):
                continue
            context = build.get("context", ".")
            if "$" in context:
                notes.append(f"Dynamic Compose build context: {name} in {path}.")
                continue
            # SRX declares repository-local contexts relative to the overlay.
            context = Path(os.path.normpath(str(Path(path).parent / context))).as_posix()
            dockerfile = (Path(context) / build.get("dockerfile", "Dockerfile")).as_posix()
            mappings = {}
            for alias, value in (build.get("additional_contexts") or {}).items():
                if "$" in value:
                    mappings[alias] = node("context:" + value, value, "build context", path, "symbolic")
                    edge("service:" + name, mappings[alias], "declares context " + alias, path)
                    continue
                relative = Path(os.path.normpath(str(Path(path).parent / value))).as_posix()
                if (ROOT / relative).exists():
                    mappings[alias] = file_node(relative)
            if not (ROOT / dockerfile).is_file():
                raise SystemExit(f"architecture cannot locate Compose Dockerfile: {name}: {dockerfile}")
            stages = docker_stages(dockerfile, context, mappings)
            if stages:
                selected = "docker:" + dockerfile + ":" + build["target"] if build.get("target") else stages[-1]
                edge("service:" + name, selected, "declares build stage", path)

    # Link native lock/version records, never reproduce their library trees.
    lock_names = {"yarn.lock", "package-lock.json", "pnpm-lock.yaml", "poetry.lock", "uv.lock", "Cargo.lock", "go.sum", "versions.cfg", "pin-overrides.cfg"}
    for path in manifests:
        if Path(path).name not in lock_names:
            continue
        key = file_node(path, "dependency record")
        owner = owning_source(path)
        if owner:
            edge("owner:" + owner, key, "dependency record", path)
        elif path == "yarn.lock":
            edge("build:frontend", key, "dependency record", "package.json")
        inputs.add(path)
    # The input list records provenance, not moving commits or timestamps. Pure source
    # edits need no view diff unless they alter a represented relationship.
    for path in ("tools/maven-cache-lineage.py", "tools/check-sekmet-authority-portal.py"):
        inputs.add(path)
    missing = {endpoint for a, b, _ in edges for endpoint in (a, b) if endpoint not in nodes}
    if missing:
        raise SystemExit("architecture has dangling endpoints: " + ", ".join(sorted(missing)))
    for value in nodes.values():
        value["sources"].sort()
    return {
        "nodes": sorted(nodes.values(), key=lambda n: (n["kind"], n["label"], n["id"])),
        "edges": [dict(source=a, target=b, kind=kind, evidence=sorted(evidence))
                  for (a, b, kind), evidence in sorted(edges.items())],
        "coverage": {"source owners": len(source_owners), "build units": len(build_units),
                     "OMODs": len(assembly["openmrsOmodPolicies"]), "assembled O3": len(assembly["o3Modules"]),
                     "resolved Odoo": len(active_odoo), "Maven models": len(models),
                     "Compose services": len(services), "Compose files": len(compose_paths)},
        "inputs": sorted(inputs),
        "notes": sorted(set(notes)),
    }


ARCHITECTURE_HTML = r'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light dark"><title>SEKMET · Architecture explorer</title>
<style>
:root{--bg:#f4f6f8;--panel:#fff;--text:#182a38;--muted:#526674;--line:#dbe2e7;--brand:#006d77;--soft:#e5f3f2;--warn:#725613;--shadow:0 3px 18px #152b3b08;font:15px/1.5 system-ui,sans-serif;color-scheme:light}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text)}a{color:var(--brand)}button,input,select{font:inherit}button,select{cursor:pointer}button{border:1px solid var(--line);border-radius:6px;padding:7px 12px;background:var(--panel);color:var(--text)}button:hover{background:var(--soft)}button:disabled{opacity:.45;cursor:default}:focus-visible{outline:3px solid #cb8900;outline-offset:3px}header{padding:24px 32px;background:#152d3b;color:#fff;display:flex;justify-content:space-between;gap:20px;align-items:center}header a{color:#a8e4df}header h1{margin:0;font-size:26px;font-weight:650;letter-spacing:-.6px}.eyebrow{font-size:11px;letter-spacing:2px;text-transform:uppercase;color:#a8e4df}header p{margin:5px 0 0;color:#cbd7dc;font-size:13px}.header-links{display:flex;gap:18px;flex-wrap:wrap;font-size:13px}.intro{padding:18px 32px 0}.notice{margin:0 0 14px;border-left:3px solid #b08a35;padding:8px 14px;background:#fff9ea;color:#594717;font-size:13px}.stats{display:flex;gap:10px;flex-wrap:wrap;margin-bottom:18px}.stat{background:var(--panel);border:1px solid var(--line);border-radius:7px;padding:9px 14px;min-width:116px}.stat strong{display:block;font-size:21px;font-weight:650}.stat span{font-size:11px;color:var(--muted)}.layout{display:grid;grid-template-columns:320px minmax(0,1fr);gap:18px;padding:0 32px 30px}.panel{background:var(--panel);border:1px solid var(--line);border-radius:9px;box-shadow:var(--shadow)}aside{align-self:start;position:sticky;top:16px;max-height:calc(100vh - 32px);display:flex;flex-direction:column}.filters{padding:16px;border-bottom:1px solid var(--line)}label{display:block;font-size:12px;color:var(--muted);margin-bottom:4px}input,select{width:100%;padding:9px;border:1px solid var(--line);background:var(--panel);color:var(--text);border-radius:6px}.filter-row{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:10px}.count{font-size:12px;color:var(--muted);padding:9px 16px;margin:0}#nodes{overflow:auto;padding:0 8px 8px;min-height:130px}.node-item{display:block;text-align:left;width:100%;padding:9px 10px;border:none;border-radius:6px;margin:2px 0;overflow-wrap:anywhere;font-size:13px}.node-item[aria-current=true]{background:var(--soft);box-shadow:inset 3px 0 var(--brand);color:var(--brand)}.node-item small{display:block;color:var(--muted);font-size:10px;line-height:1.5}.paging{display:flex;gap:8px;align-items:center;justify-content:space-between;padding:10px 16px;border-top:1px solid var(--line);font-size:12px}.content{min-width:0}.detail{padding:22px}.detail h2{font-size:22px;overflow-wrap:anywhere;margin:7px 0}.badge{display:inline-block;font-size:11px;letter-spacing:.4px;padding:3px 8px;border-radius:4px;background:var(--soft);color:var(--brand);margin-right:6px}.subtle{color:var(--muted);font-size:13px}.sources{font-size:12px;overflow-wrap:anywhere;display:flex;gap:6px 15px;flex-wrap:wrap;margin-top:12px}.graph-panel{margin-top:16px}.section-head{display:flex;gap:14px;justify-content:space-between;align-items:center;padding:16px 20px;border-bottom:1px solid var(--line);flex-wrap:wrap}.section-head h3{font-size:15px;margin:0}.section-head p{margin:2px 0 0;font-size:12px;color:var(--muted)}.actions{display:flex;gap:6px;align-items:center;font-size:12px}.actions select{padding:5px}.graph-wrap{overflow:auto;padding:12px;min-height:260px}.graph-wrap svg{display:block;width:100%;min-width:680px;height:auto}svg text{font-family:system-ui,sans-serif;fill:var(--text)}svg .box{fill:var(--panel);stroke:var(--line)}svg .center{fill:var(--soft);stroke:var(--brand)}svg .edge{stroke:#a3b5bf;stroke-width:1.1;fill:none}svg .node{cursor:pointer}svg .node:hover .box{stroke:var(--brand)}.table-wrap{overflow:auto;padding:0 16px}table{width:100%;border-collapse:collapse;font-size:12px}th{text-align:left;color:var(--muted);font-weight:500}td,th{padding:10px 8px;border-bottom:1px solid var(--line);vertical-align:top}td{overflow-wrap:anywhere;max-width:420px}td button{border:none;padding:0;text-align:left;font-size:12px;color:var(--brand);background:none}td a{display:block;font-size:11px}details{margin-top:16px;padding:14px 18px}summary{cursor:pointer;font-weight:600;font-size:13px}details ul{padding-left:20px;font-size:12px}footer{padding:0 32px 25px;font-size:12px;color:var(--muted)}.empty{padding:20px;font-size:13px;color:var(--muted)}#relation-query{max-width:220px}#live-status{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
@media(prefers-color-scheme:dark){:root{--bg:#101b23;--panel:#182833;--text:#e3ebef;--muted:#a8bbc6;--line:#334854;--brand:#8bd5cf;--soft:#203f46;color-scheme:dark}.notice{background:#332d1f;color:#e6d39e}header{background:#0c1720}}
@media(max-width:850px){header{align-items:start;flex-direction:column;padding:20px}.intro{padding:15px 16px 0}.layout{grid-template-columns:1fr;padding:0 16px 20px;gap:12px}aside{position:static;max-height:390px}.stats{gap:6px}.stat{min-width:96px;flex:1}.detail{padding:16px}footer{padding:0 16px 20px}.section-head{padding:14px}.graph-wrap svg{min-width:680px}.table-wrap table{min-width:740px}.graph-wrap:before{content:"Scroll sideways to see neighbouring components.";display:block;font-size:11px;color:var(--muted);margin:0 0 10px}}@media print{aside,.actions,.paging,.header-links{display:none}.layout{display:block}.panel{break-inside:avoid}header{color:#000;background:#fff}header p{color:#444}}
</style></head><body>
<header><div><div class="eyebrow">SEKMET / Engineering reference</div><h1>Architecture explorer</h1><p>Trace the declared path from source to assembly, build, service and storage.</p></div><nav class="header-links" aria-label="Documentation"><a href="system-overview.md">Architecture &amp; guide</a><a href="../BUILD_AND_DEPLOY_FLAGS.md">Build &amp; deploy flags</a></nav></header>
<div class="intro"><p class="notice"><strong>Source architecture.</strong> Compose edges are declarations across ordered overlays, including conditional and replaced entries. This view does not resolve Compose or establish live deployment, health, access or Golden acceptance. Clinical data-flow arrows are in the Mermaid overview.</p><div class="stats" id="stats"></div></div>
<div class="layout"><aside class="panel" aria-label="Find a component"><div class="filters"><label for="query">Search names, paths and provenance</label><input id="query" type="search" placeholder="Try eip, pharmacy, Orthanc…" autocomplete="off"><div class="filter-row"><div><label for="kind">View</label><select id="kind"><option value="">All kinds</option></select></div><div><label for="status">Source status</label><select id="status"><option value="">All statuses</option></select></div></div></div><p class="count" id="count"></p><div id="nodes"></div><div class="paging"><button id="prev">Previous</button><span id="page-number"></span><button id="next">Next</button></div></aside>
<main class="content"><section class="panel detail" id="detail"></section><section class="panel graph-panel"><div class="section-head"><div><h3>Direct relationships</h3><p>Arrows: consumer → dependency or contained component. Click a node to follow it.</p></div><div class="actions"><button id="graph-prev" aria-label="Previous diagram page">←</button><span id="graph-page"></span><button id="graph-next" aria-label="Next diagram page">→</button><button id="save-svg">Save SVG</button></div></div><div class="graph-wrap" id="diagram"></div></section>
<section class="panel graph-panel"><div class="section-head"><div><h3>Relationship evidence</h3><p id="relations-summary"></p></div><div class="actions"><select id="direction" aria-label="Relationship direction"><option value="both">Direct relationships</option><option value="dependencies">Transitive dependencies</option><option value="consumers">Transitive consumers</option></select><input id="relation-query" aria-label="Filter relationships" type="search" placeholder="Filter edges…"></div></div><div class="table-wrap"><table><thead><tr><th>Consumer</th><th>Relationship</th><th>Dependency / component</th><th>Evidence</th></tr></thead><tbody id="relations"></tbody></table></div><div class="paging"><button id="edge-prev">Previous</button><span id="edge-page"></span><button id="edge-next">Next</button></div></section>
<details class="panel"><summary>Coverage, interpretation and limits</summary><p class="subtle">Imported source is not necessarily assembled. “Retained” is not deployed. Test and optional dependencies keep their labels. Compose “declares” edges preserve their individual source files; later overlays may replace them. Database nodes name configuration variables, not secret values. Build edges follow stack-contract.json. Maven edges reuse the release lineage owner; package and addon edges follow their native manifests.</p><p class="subtle">Third-party transitive libraries are linked through dependency records. Dynamic Python requirements are disclosed below. This is a declared architecture graph, not a function-call graph or proof of network traffic. Use the release wrapper (<code>deploy/srx-compose.sh</code>) and exact-release evidence for runtime questions.</p><ul id="notes"></ul></details><details class="panel"><summary id="input-summary">Generation inputs</summary><p class="subtle">Reproduce from the repository root: <code>python3 tools/architecture-explorer.py render</code>. Verify with <code>python3 tools/architecture-explorer.py check</code>.</p><ul id="inputs"></ul></details></main></div>
<footer>Generated from existing repository owners. Edit their source inputs; regenerate this document. No server, external script, font, analytics or network request is needed.</footer><p id="live-status" aria-live="polite"></p>
<script type="application/json" id="graph-data">__GRAPH_DATA__</script>
<script>
'use strict';
const graph=JSON.parse(document.getElementById('graph-data').textContent),byId=new Map(graph.nodes.map(n=>[n.id,n])),outgoing=new Map(),incoming=new Map();
for(const e of graph.edges){if(!outgoing.has(e.source))outgoing.set(e.source,[]);if(!incoming.has(e.target))incoming.set(e.target,[]);outgoing.get(e.source).push(e);incoming.get(e.target).push(e)}
const $=id=>document.getElementById(id), el=(tag,text,cls)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e};
const sourceLink=path=>{const a=el('a',path);a.href='../../'+path.split('/').map(encodeURIComponent).join('/');return a};
let selected='service:openmrs',page=0,graphPage=0,edgePage=0;const pageSize=60,edgePageSize=35,diagramSize=6;
for(const [name,value]of Object.entries(graph.coverage)){const d=el('div',undefined,'stat');d.append(el('strong',value.toLocaleString()),el('span',name));$('stats').append(d)}
for(const name of [...new Set(graph.nodes.map(n=>n.kind))].sort()){$('kind').append(new Option(name,name))}
for(const name of [...new Set(graph.nodes.map(n=>n.status))].sort()){$('status').append(new Option(name,name))}
$('kind').value='service';
for(const note of graph.notes)$('notes').append(el('li',note));if(!graph.notes.length)$('notes').append(el('li','No unsupported metadata declarations were encountered.'));
$('input-summary').textContent=`Generation inputs (${graph.inputs.length.toLocaleString()})`;
$('inputs').append(...graph.inputs.map(path=>{const li=el('li');li.append(sourceLink(path));return li}));
const searchable=n=>[n.label,n.id,n.kind,n.status,n.detail,...n.sources].join(' ').toLowerCase();
const searchIndex=new Map(graph.nodes.map(n=>[n.id,searchable(n)]));
function choose(id,updateHash=true){if(!byId.has(id))return;selected=id;graphPage=0;edgePage=0;if(updateHash)history.replaceState(null,'','#'+encodeURIComponent(id));renderList();renderDetail();renderDiagram();renderRelations();$('live-status').textContent='Selected '+byId.get(id).label}
function componentButton(id){const n=byId.get(id),b=el('button',n.label);b.title=n.id;b.onclick=()=>choose(id);return b}
function renderList(){const q=$('query').value.trim().toLowerCase(),kind=$('kind').value,status=$('status').value;const filtered=graph.nodes.filter(n=>(!kind||n.kind===kind)&&(!status||n.status===status)&&(!q||searchIndex.get(n.id).includes(q)));const pages=Math.max(1,Math.ceil(filtered.length/pageSize));page=Math.min(page,pages-1);$('nodes').replaceChildren();for(const n of filtered.slice(page*pageSize,(page+1)*pageSize)){const b=el('button',n.label,'node-item');b.append(el('small',n.kind+' · '+n.status));b.setAttribute('aria-current',String(n.id===selected));b.onclick=()=>choose(n.id);$('nodes').append(b)}if(!filtered.length)$('nodes').append(el('p','No matching components. Clear the search or broaden the filters.','empty'));$('count').textContent=`${filtered.length.toLocaleString()} matches / ${graph.nodes.length.toLocaleString()} nodes · ${graph.edges.length.toLocaleString()} edges`;$('page-number').textContent=`${page+1} / ${pages}`;$('prev').disabled=!page;$('next').disabled=page+1>=pages}
function renderDetail(){const n=byId.get(selected),d=$('detail');d.replaceChildren();d.append(el('span',n.kind,'badge'),el('span',n.status,'badge'),el('h2',n.label));if(n.detail)d.append(el('p',n.detail,'subtle'));const sources=el('div',undefined,'sources');sources.append(...n.sources.map(sourceLink));d.append(sources);d.append(el('p',`${(incoming.get(selected)||[]).length} incoming relationships · ${(outgoing.get(selected)||[]).length} outgoing relationships`,'subtle'))}
const ns='http://www.w3.org/2000/svg';function svgEl(tag,attrs,text){const n=document.createElementNS(ns,tag);for(const[k,v]of Object.entries(attrs||{}))n.setAttribute(k,v);if(text!==undefined)n.textContent=text;return n}
function renderDiagram(){const left=[...new Set((incoming.get(selected)||[]).map(e=>e.source))],right=[...new Set((outgoing.get(selected)||[]).map(e=>e.target))];const pages=Math.max(1,Math.ceil(Math.max(left.length,right.length)/diagramSize));graphPage=Math.min(graphPage,pages-1);const l=left.slice(graphPage*diagramSize,(graphPage+1)*diagramSize),r=right.slice(graphPage*diagramSize,(graphPage+1)*diagramSize),rows=Math.max(l.length,r.length,3),height=rows*72+55,cy=height/2;const svg=svgEl('svg',{viewBox:`0 0 1080 ${height}`,role:'group','aria-label':'Direct component relationships'});const defs=svgEl('defs'),marker=svgEl('marker',{id:'arrow',viewBox:'0 0 10 10',refX:9,refY:5,markerWidth:6,markerHeight:6,orient:'auto'});marker.append(svgEl('path',{d:'M 0 0 L 10 5 L 0 10 z',fill:'#8199a7'}));defs.append(marker);svg.append(defs);svg.append(svgEl('text',{x:24,y:22,'font-size':12},`CONSUMERS · ${left.length}`),svgEl('text',{x:746,y:22,'font-size':12},`DEPENDENCIES / CONTENTS · ${right.length}`));
function box(id,x,y,center=false){const n=byId.get(id),g=svgEl('g',{class:'node',tabindex:0,role:'button','aria-label':n.label});g.append(svgEl('title',{},n.label+' — '+n.kind),svgEl('rect',{class:center?'center':'box',x,y,width:300,height:55,rx:7}));const text=n.label.length>38?n.label.slice(0,35)+'…':n.label;g.append(svgEl('text',{x:x+12,y:y+23,'font-size':13},text),svgEl('text',{x:x+12,y:y+42,'font-size':10},n.kind));g.onclick=()=>choose(id);g.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();choose(id)}};return g}
l.forEach((id,i)=>{const y=42+i*72;svg.append(svgEl('path',{class:'edge',d:`M 324 ${y+27} C 357 ${y+27}, 357 ${cy}, 389 ${cy}`,'marker-end':'url(#arrow)'}))});r.forEach((id,i)=>{const y=42+i*72;svg.append(svgEl('path',{class:'edge',d:`M 690 ${cy} C 718 ${cy}, 718 ${y+27}, 744 ${y+27}`,'marker-end':'url(#arrow)'}))});l.forEach((id,i)=>svg.append(box(id,24,42+i*72)));r.forEach((id,i)=>svg.append(box(id,746,42+i*72)));svg.append(box(selected,390,cy-27,true));$('diagram').replaceChildren(svg);if(innerWidth<850)$('diagram').scrollLeft=($('diagram').scrollWidth-$('diagram').clientWidth)/2;$('graph-page').textContent=`${graphPage+1} / ${pages}`;$('graph-prev').disabled=!graphPage;$('graph-next').disabled=graphPage+1>=pages}
const PROVENANCE=new Set(['reactor input','contains','source owner']);
function selectedEdges(){const direction=$('direction').value;if(direction==='both')return[...(incoming.get(selected)||[]),...(outgoing.get(selected)||[])];const index=direction==='consumers'?incoming:outgoing,seen=new Set([selected]),queue=[selected],edges=new Set();for(let i=0;i<queue.length;i++){for(const e of index.get(queue[i])||[]){if(PROVENANCE.has(e.kind))continue;edges.add(e);const next=direction==='consumers'?e.source:e.target;if(!seen.has(next)){seen.add(next);queue.push(next)}}}return[...edges]}
function renderRelations(){const query=$('relation-query').value.trim().toLowerCase(),all=selectedEdges(),rows=all.filter(e=>!query||[byId.get(e.source).label,byId.get(e.target).label,e.kind,...e.evidence].join(' ').toLowerCase().includes(query));const pages=Math.max(1,Math.ceil(rows.length/edgePageSize));edgePage=Math.min(edgePage,pages-1);$('relations').replaceChildren();for(const e of rows.slice(edgePage*edgePageSize,(edgePage+1)*edgePageSize)){const tr=el('tr'),from=el('td'),to=el('td'),evidence=el('td');from.append(componentButton(e.source));to.append(componentButton(e.target));evidence.append(...e.evidence.map(sourceLink));tr.append(from,el('td',e.kind),to,evidence);$('relations').append(tr)}if(!rows.length){const tr=el('tr'),td=el('td','No relationships match this selection.');td.colSpan=4;tr.append(td);$('relations').append(tr)}$('relations-summary').textContent=`${rows.length.toLocaleString()} matching / ${all.length.toLocaleString()} relationships. Every edge is available across these pages.`;$('edge-page').textContent=`${edgePage+1} / ${pages}`;$('edge-prev').disabled=!edgePage;$('edge-next').disabled=edgePage+1>=pages}
for(const id of ['query','kind','status'])$(id).addEventListener('input',()=>{page=0;renderList()});$('prev').onclick=()=>{page--;renderList()};$('next').onclick=()=>{page++;renderList()};$('graph-prev').onclick=()=>{graphPage--;renderDiagram()};$('graph-next').onclick=()=>{graphPage++;renderDiagram()};$('edge-prev').onclick=()=>{edgePage--;renderRelations()};$('edge-next').onclick=()=>{edgePage++;renderRelations()};for(const id of ['direction','relation-query'])$(id).addEventListener('input',()=>{edgePage=0;renderRelations()});
$('save-svg').onclick=()=>{const svg=$('diagram').firstElementChild.cloneNode(true);svg.setAttribute('xmlns',ns);const style=svgEl('style',{},'text{font-family:system-ui,sans-serif;fill:#182a38}.box{fill:#fff;stroke:#ccd7df}.center{fill:#e5f3f2;stroke:#006d77}.edge{stroke:#8199a7;fill:none}');svg.prepend(style);const url=URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(svg)],{type:'image/svg+xml'}));const a=el('a');a.href=url;a.download='sekmet-architecture.svg';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)};
function fromHash(){try{const id=decodeURIComponent(location.hash.slice(1));if(byId.has(id))selected=id}catch{}choose(selected,false)}window.addEventListener('hashchange',fromHash);fromHash();
</script></body></html>
'''

def render_architecture(locked: dict[str, object]) -> str:
    graph = architecture_graph(locked)
    # One record per line keeps generated dependency changes reviewable in Git.
    sections = []
    for key, value in sorted(graph.items()):
        if isinstance(value, list):
            encoded = "[\n" + ",\n".join(json.dumps(item, ensure_ascii=True, sort_keys=True) for item in value) + "\n]"
        else:
            encoded = json.dumps(value, ensure_ascii=True, sort_keys=True)
        sections.append(json.dumps(key) + ":" + encoded)
    data = ("{\n" + ",\n".join(sections) + "\n}").replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return ARCHITECTURE_HTML.replace("__GRAPH_DATA__", data)


def check_architecture(locked: dict[str, object]) -> None:
    expected = render_architecture(locked)
    if not ARCHITECTURE_VIEW.is_file() or ARCHITECTURE_VIEW.read_text(encoding="utf-8") != expected:
        raise SystemExit("architecture view is stale; run python3 tools/architecture-explorer.py render")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=("render", "check"))
    args = parser.parse_args()
    locked = json.loads(LOCK.read_text(encoding="utf-8"))
    if args.operation == "render":
        atomic_write_text(ARCHITECTURE_VIEW, render_architecture(locked))
        print(f"rendered {ARCHITECTURE_VIEW.relative_to(ROOT)}")
    else:
        check_architecture(locked)
        print("architecture view: PASS")


if __name__ == "__main__":
    main()
