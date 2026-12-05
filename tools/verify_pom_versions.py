#!/usr/bin/env python3
"""Source-closed trust check for imported tag-pinned Maven versions.

The import manifest and application-component lock own upstream tag/commit
provenance. This gate compares each already imported Maven owner's local POM
with its declared version, so reconstruction never depends on GitHub, gh(1),
credentials or mutable remote state.
"""
import argparse
import csv
import re
import xml.etree.ElementTree as ET
from pathlib import Path

# Derived from this file's own location so the tool works on any checkout.
# It was hardcoded to one developer's absolute path, which meant it could not
# run in a container, in CI, or on a second clone.
ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "import-manifest.csv"


def pom_version(xml_text):
    """Return (project_version, parent_version) with namespaces stripped."""
    try:
        txt = re.sub(r'\sxmlns="[^"]+"', "", xml_text, count=1)
        root = ET.fromstring(txt)
    except ET.ParseError:
        return None, None
    properties_node = root.find("properties")
    properties = {
        child.tag: (child.text or "").strip()
        for child in (properties_node if properties_node is not None else ())
    }
    pv = root.find("version")
    parent = root.find("parent")
    parent_v = parent.find("version") if parent is not None else None
    value = (pv.text.strip() if pv is not None and pv.text else None) or (
        parent_v.text.strip() if parent_v is not None and parent_v.text else None
    )
    if value is None:
        return None
    for _ in range(10):
        resolved = re.sub(
            r"\$\{([^}]+)\}",
            lambda match: properties.get(match.group(1), match.group(0)),
            value,
        )
        if resolved == value:
            break
        value = resolved
    return value if "${" not in value else None


def resolve_value(value, properties):
    if not value:
        return None
    for _ in range(10):
        resolved = re.sub(
            r"\$\{([^}]+)\}",
            lambda match: properties.get(match.group(1), match.group(0)),
            value,
        )
        if resolved == value:
            break
        value = resolved
    return value if "${" not in value else None


def read_pom(path, inherited_properties=None):
    try:
        text = re.sub(r'\sxmlns="[^"]+"', "", path.read_text(encoding="utf-8"), count=1)
        root = ET.fromstring(text)
    except ET.ParseError as error:
        raise SystemExit(f"unable to parse Maven POM {path.relative_to(ROOT)}: {error}")

    parent = root.find("parent")

    def node_text(node, name):
        child = node.find(name) if node is not None else None
        return (child.text or "").strip() if child is not None else ""

    properties = dict(inherited_properties or {})
    properties_node = root.find("properties")
    properties.update({
        child.tag: (child.text or "").strip()
        for child in (properties_node if properties_node is not None else ())
    })
    group_id = node_text(root, "groupId") or node_text(parent, "groupId")
    artifact_id = node_text(root, "artifactId")
    version = resolve_value(node_text(root, "version") or node_text(parent, "version"), properties)
    parent_group = node_text(parent, "groupId")
    parent_artifact = node_text(parent, "artifactId")
    parent_version = resolve_value(node_text(parent, "version"), properties)
    if version:
        properties.update({"project.version": version, "pom.version": version})

    dependencies = []
    for dependency in root.findall(".//dependencies/dependency"):
        dependencies.append((
            node_text(dependency, "groupId"),
            node_text(dependency, "artifactId"),
            resolve_value(node_text(dependency, "version"), properties),
        ))
    return {
        "path": path,
        "group": group_id,
        "artifact": artifact_id,
        "version": version,
        "parent_group": parent_group,
        "parent_artifact": parent_artifact,
        "parent_version": parent_version,
        "properties": properties,
        "dependencies": dependencies,
    }


def upstream_version(row):
    label = row["pinned_ref_label"]
    candidate = label.split("tag:", 1)[1] if label.startswith("tag:") else row["declared_version"]
    match = re.search(r"\d[0-9A-Za-z_.-]*", candidate)
    return match.group(0) if match else candidate


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--include-default-off",
        action="store_true",
        help="also diagnose retained default-off laboratory Maven sources",
    )
    args = parser.parse_args()
    with MANIFEST.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    prefixes = ("platform/", "lab/") if args.include_default_off else ("platform/",)
    targets = [r for r in rows
               if r["pinned_ref_label"].startswith("tag:")
               and r["target_path"].startswith(prefixes)
               and (ROOT / r["target_path"] / "pom.xml").is_file()]

    ok, mismatch, missing = [], [], []
    for r in targets:
        tag = r["pinned_ref_label"].split("tag:", 1)[1]
        declared = r["declared_version"]
        repo = r["repo"]
        pom = ROOT / r["target_path"] / "pom.xml"
        effective = pom_version(pom.read_text(encoding="utf-8"))
        if effective is None:
            missing.append((r["target_path"], tag, declared, "local pom version is unresolved"))
            print(f"  ?  {repo:45s} local pom version is unresolved")
        elif effective == declared:
            ok.append((r["target_path"], tag, declared))
            print(f"  OK {repo:45s} pom={effective}")
        else:
            mismatch.append((r["target_path"], tag, declared, effective))
            print(f"  !! {repo:45s} declared={declared} but pom={effective}")

    module_rows = [
        row for row in rows
        if row["target_path"].startswith("platform/openmrs-module-")
        and (ROOT / row["target_path"] / "pom.xml").is_file()
    ]
    downstream = {}
    for row in module_rows:
        target = ROOT / row["target_path"]
        root_project = read_pom(target / "pom.xml")
        imported_version = upstream_version(row)
        if imported_version and root_project["version"] != imported_version:
            downstream[target] = (row, root_project)

    propagation_errors = []
    producer_by_ga = {}
    project_family = {}
    family_projects = {}
    for target, (row, root_project) in downstream.items():
        root_ga = (root_project["group"], root_project["artifact"])
        projects = []
        for pom in sorted(target.rglob("pom.xml")):
            if "target" in pom.parts:
                continue
            project = read_pom(pom, root_project["properties"])
            projects.append(project)
            project_family[pom] = target
            if project["group"] and project["artifact"] and project["version"]:
                ga = (project["group"], project["artifact"])
                previous = producer_by_ga.get(ga)
                if previous and previous["version"] != project["version"]:
                    propagation_errors.append(
                        f"duplicate local producer {ga[0]}:{ga[1]} has versions "
                        f"{previous['version']} and {project['version']}"
                    )
                producer_by_ga[ga] = project
            if (project["parent_group"], project["parent_artifact"]) == root_ga \
                    and project["parent_version"] != root_project["version"]:
                propagation_errors.append(
                    f"{pom.relative_to(ROOT)} parent={project['parent_version']} "
                    f"but {target.relative_to(ROOT)}={root_project['version']}"
                )
        family_projects[target] = projects

        readme = target / "README.md"
        changelogs = [target / "CHANGELOG-SRX.md", target / "CHANGELOG.md"]
        if not readme.is_file() or root_project["version"] not in readme.read_text(encoding="utf-8"):
            propagation_errors.append(
                f"{target.relative_to(ROOT)} README omits runtime version {root_project['version']}"
            )
        existing_changelogs = [path for path in changelogs if path.is_file()]
        if not existing_changelogs or not any(
            root_project["version"] in path.read_text(encoding="utf-8") for path in existing_changelogs
        ):
            propagation_errors.append(
                f"{target.relative_to(ROOT)} changelog omits runtime version {root_project['version']}"
            )

    consumer_projects = []
    for projects in family_projects.values():
        consumer_projects.extend(projects)
    for pom in (
        ROOT / "platform/openmrs-distro-referenceapplication/distro/pom.xml",
        ROOT / "ozone/ozone/distro/pom.xml",
    ):
        consumer_projects.append(read_pom(pom))

    checked_edges = set()
    for consumer in consumer_projects:
        for group_id, artifact_id, dependency_version in consumer["dependencies"]:
            producer = producer_by_ga.get((group_id, artifact_id))
            if not producer or not dependency_version:
                continue
            edge = (consumer["path"], group_id, artifact_id)
            if edge in checked_edges:
                continue
            checked_edges.add(edge)
            if dependency_version != producer["version"]:
                propagation_errors.append(
                    f"{consumer['path'].relative_to(ROOT)} consumes {group_id}:{artifact_id}:"
                    f"{dependency_version} but local producer is {producer['version']}"
                )

    print("\n" + "=" * 70)
    print(
        f"match={len(ok)}  mismatch={len(mismatch)}  unknown={len(missing)} "
        f"downstream_families={len(downstream)} exact_edges={len(checked_edges)}"
    )
    for error in propagation_errors:
        print(f"  !! {error}")
    if mismatch or missing or propagation_errors:
        raise SystemExit(1)
    scope = "including-default-off" if args.include_default_off else "default-enabled"
    print(
        f"POM_VERSION_TRUST=PASS source=imported-local-poms scope={scope} "
        f"downstream_families={len(downstream)} exact_edges={len(checked_edges)}"
    )


if __name__ == "__main__":
    main()
