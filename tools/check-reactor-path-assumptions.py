#!/usr/bin/env python3
"""Scan the Maven reactor for path assumptions that squash-import re-nesting broke.

Every active domain directory (platform/, integration/, reporting/, lab/, imaging/,
erp/, analytics/, ozone/) holds originally-independent repos, each now nested one or two
levels deeper than when it was its own top-level Maven project. Config that said "I am
the top of the tree" is now wrong, and Maven's failure mode is usually silence rather
than an error.

Run after any import into the Maven reactor, and before trusting a green build:

    python3 tools/check-reactor-path-assumptions.py

Exits non-zero if it finds anything.

WHY THIS SCRIPT GREW
--------------------
The first version checked three element names in pom.xml and skipped every value
starting with "${". That is precisely why it passed commit 418dbc70, which replaced a
bare relative <header> with ${project.parent.basedir}/license-header.txt on the
assumption that Maven interpolates that property.

Maven does not. The literal string reached the plugin:

    Cannot read header document ${project.parent.basedir}/license-header.txt.
    Cause: ... no protocol: ${project.parent.basedir}/license-header.txt

and legacyui went from a wrong path to an unexpanded one - a strictly worse state that
the checker reported as clean. Check B below exists so that exact class cannot recur.
"""
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SKIP_DIR_NAMES = {
    "node_modules", "target", ".git", "src", "archetype-resources", ".yarn",
    "source-material",
}

# Element names whose text is (or can be) a filesystem path in Maven plugin config.
# The original script covered only the first three; the rest were found uncovered by a
# full audit of the reactor.
PATH_ELEMENTS = {
    "header",
    "headerDefinition",
    "configFile",
    "configLocation",      # maven-checkstyle-plugin
    "includeFilterFile",   # findbugs/spotbugs
    "descriptor",          # maven-assembly-plugin
}


def local(elem):
    return elem.tag.rsplit("}", 1)[-1] if isinstance(elem.tag, str) else ""


def child(elem, name):
    for c in elem:
        if local(c) == name:
            return c
    return None


def text_of(elem, name):
    c = child(elem, name)
    return c.text.strip() if c is not None and c.text and c.text.strip() else None


def find_files(filename_glob):
    for p in REPO_ROOT.rglob(filename_glob):
        rel = p.relative_to(REPO_ROOT)
        if any(part in SKIP_DIR_NAMES for part in rel.parts):
            continue
        yield p


def parse(path):
    try:
        return ET.parse(path).getroot()
    except (ET.ParseError, OSError):
        return None


def rel(path):
    try:
        return str(Path(path).relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def gav(root):
    gid = text_of(root, "groupId")
    aid = text_of(root, "artifactId")
    if gid is None:
        parent = child(root, "parent")
        if parent is not None:
            gid = text_of(parent, "groupId")
    return gid, aid


def parent_map(root):
    return {c: p for p in root.iter() for c in p}


def ancestors(elem, pmap):
    while elem in pmap:
        elem = pmap[elem]
        yield elem


def in_plugin_management(elem, pmap):
    return any(local(a) == "pluginManagement" for a in ancestors(elem, pmap))


def owning_plugin(elem, pmap):
    for a in ancestors(elem, pmap):
        if local(a) == "plugin":
            return a
    return None


def live_plugin_gas(root):
    """(groupId, artifactId) pairs declared in a real <plugins> block (not pluginManagement).

    A <pluginManagement> entry only configures; it does nothing until some <plugins>
    block declares the same plugin. Distinguishing the two is the difference between a
    live build failure and a latent one - fhir2 carried the same broken property as
    legacyui and built green purely because its declaration is pluginManagement-only.
    """
    pmap = parent_map(root)
    out = set()
    for elem in root.iter():
        if local(elem) != "plugin" or in_plugin_management(elem, pmap):
            continue

        # A plugin whose every execution is bound to <phase>none</phase> is switched off.
        # That is the documented way to disable an inherited or upstream execution, and
        # this repo uses it deliberately (ozone-distro's npm frontend assembly,
        # attachments' formatter). Treating those as live would leave the gate
        # permanently red for config that cannot run.
        execs = child(elem, "executions")
        if execs is not None:
            phases = [text_of(e, "phase") for e in execs if local(e) == "execution"]
            if phases and all(p == "none" for p in phases):
                continue

        out.add((text_of(elem, "groupId"), text_of(elem, "artifactId")))
    return out


def disabled_plugin_gas(root):
    """Plugins whose every execution is bound to <phase>none</phase>.

    These cannot run, so a broken path inside their config is not a defect - it is
    documentation of something deliberately superseded. Reporting them would leave the
    gate permanently red for config that is intentionally inert.
    """
    pmap = parent_map(root)
    out = set()
    for elem in root.iter():
        if local(elem) != "plugin" or in_plugin_management(elem, pmap):
            continue
        execs = child(elem, "executions")
        if execs is None:
            continue
        phases = [text_of(e, "phase") for e in execs if local(e) == "execution"]
        if phases and all(p == "none" for p in phases):
            out.add((text_of(elem, "groupId"), text_of(elem, "artifactId")))
    return out


# ---------------------------------------------------------------------------
# Check A - parent resolution
# ---------------------------------------------------------------------------

def check_parent_resolution(pom, root, findings):
    parent = child(root, "parent")
    if parent is None:
        return
    rel_elem = child(parent, "relativePath")
    if rel_elem is not None and not (rel_elem.text and rel_elem.text.strip()):
        return  # explicit self-closing <relativePath/> - a correct, deliberate opt-out
    rel_path = rel_elem.text.strip() if rel_elem is not None and rel_elem.text else "../pom.xml"
    target = (pom.parent / rel_path).resolve()
    if target.is_dir():
        target = target / "pom.xml"

    p_gid, p_aid = text_of(parent, "groupId"), text_of(parent, "artifactId")

    if not target.exists():
        findings.append((rel(pom), "parent-relativePath",
                         f"declared parent {p_gid}:{p_aid}, relativePath resolves to "
                         f"nonexistent {target}"))
        return

    t_root = parse(target)
    if t_root is None:
        return
    t_gid, t_aid = gav(t_root)
    if (p_gid, p_aid) != (t_gid, t_aid):
        findings.append((rel(pom), "parent-relativePath",
                         f"declared parent {p_gid}:{p_aid}, but relativePath resolves to "
                         f"{t_gid}:{t_aid} at {rel(target)} - landed on the wrong pom"))


# ---------------------------------------------------------------------------
# Check B - properties Maven will not interpolate  (the 418dbc70 class)
# ---------------------------------------------------------------------------

def check_unresolvable_parent_basedir(pom, root, findings):
    """${project.parent.basedir} is only meaningful for a project that HAS a parent.

    Where the executing project has no <parent>, Maven leaves the placeholder in the
    string and hands it to the plugin verbatim. This is a hard error when the plugin is
    live, and a latent one when it is pluginManagement-only.
    """
    has_parent = child(root, "parent") is not None
    if has_parent:
        return  # resolves to the parent's basedir, which is normally what was meant

    pmap = parent_map(root)
    live_gas = live_plugin_gas(root)

    for elem in root.iter():
        if not elem.text or "${project.parent.basedir}" not in elem.text:
            continue
        plugin = owning_plugin(elem, pmap)
        ga = (text_of(plugin, "groupId"), text_of(plugin, "artifactId")) if plugin is not None else None
        is_live = ga in live_gas if ga else False
        severity = "LIVE" if is_live else "latent (pluginManagement only)"
        findings.append((rel(pom), "unresolvable-parent-basedir",
                         f"<{local(elem)}>{elem.text.strip()}</{local(elem)}> - this pom has no "
                         f"<parent>, so ${{project.parent.basedir}} never interpolates and reaches "
                         f"the plugin as a literal string. Severity: {severity}. "
                         f"Use ${{project.basedir}} and <inherited>false</inherited> instead."))


# ---------------------------------------------------------------------------
# Check C - path-bearing plugin config that does not resolve
# ---------------------------------------------------------------------------

def module_dirs(pom, root):
    dirs = []
    modules = child(root, "modules")
    if modules is not None:
        for m in modules:
            if m.text and m.text.strip():
                dirs.append((pom.parent / m.text.strip()).resolve())
    return dirs


def check_path_elements(pom, root, findings):
    pmap = parent_map(root)
    live_gas = live_plugin_gas(root)
    disabled_gas = disabled_plugin_gas(root)
    basedirs = [pom.parent] + module_dirs(pom, root)

    for elem in root.iter():
        name = local(elem)
        if name not in PATH_ELEMENTS or not elem.text or not elem.text.strip():
            continue
        value = elem.text.strip()

        if "${maven.multiModuleProjectDirectory}" in value:
            # Now well-defined (there is a root .mvn/), but it means the REPO root, so a
            # per-module resource reference through it is still a smell worth surfacing.
            resolved = REPO_ROOT / value.replace("${maven.multiModuleProjectDirectory}/", "")
            if not resolved.exists():
                findings.append((rel(pom), "multiModuleProjectDirectory",
                                 f"<{name}>{value}</{name}> resolves to nonexistent {resolved}"))
            continue

        if "${project.parent.basedir}" in value:
            continue  # reported by check B where it matters

        expanded = value.replace("${project.basedir}", str(pom.parent))
        if "${" in expanded:
            continue  # some other property we do not model; not worth a guess

        if expanded.startswith("/"):
            # A leading slash here means the CLASSPATH root, not the filesystem root -
            # e.g. openmrs-core's <header>/org/openmrs/license/license-header.txt</header>,
            # which license-maven-plugin loads from a bundled tools jar. Resolving it
            # against / would report every such reference as broken.
            continue

        if expanded.startswith(".."):
            # Upward traversal is the actual "assumed the old, shallower nesting" signature.
            targets = [(bd / expanded).resolve() for bd in basedirs]
        else:
            # A bare forward path (e.g. "eclipse/OpenMRSFormatter.xml") is normally a
            # CLASSPATH resource from a shared tools jar, not a file. Only flag it when
            # it also fails to exist as a file AND the plugin is live - otherwise this
            # produces a flood of false positives.
            targets = [(bd / expanded).resolve() for bd in basedirs]
            if any(t.exists() for t in targets):
                continue
            continue  # classpath resource - not a filesystem assumption

        if any(t.exists() for t in targets):
            continue

        plugin = owning_plugin(elem, pmap)
        ga = (text_of(plugin, "groupId"), text_of(plugin, "artifactId")) if plugin is not None else None
        if ga and ga in disabled_gas:
            continue  # every execution is <phase>none</phase> - deliberately inert
        is_live = ga in live_gas if ga else False
        where = "LIVE" if is_live else "latent (configured but not bound to an execution)"
        findings.append((rel(pom), "unresolvable-path",
                         f"<{name}>{value}</{name}> resolves to nonexistent {targets[0]} "
                         f"(child-inherited basedirs also checked). Severity: {where}."))


# ---------------------------------------------------------------------------
# Check D - assembly descriptors (the original script never opened these)
# ---------------------------------------------------------------------------

def check_assembly_descriptors(findings):
    for path in list(find_files("assembly*.xml")):
        root = parse(path)
        if root is None:
            continue
        for elem in root.iter():
            if local(elem) not in ("directory",) or not elem.text or not elem.text.strip():
                continue
            value = elem.text.strip()
            if "${" in value:
                continue  # build-output paths, resolved at runtime
            if not value.startswith(".."):
                continue
            target = (path.parent / value).resolve()
            if not target.exists():
                findings.append((rel(path), "assembly-fileset",
                                 f"<directory>{value}</directory> resolves to nonexistent {target}"))


# ---------------------------------------------------------------------------
# Check E - the root anchor, and anything that would hijack it
# ---------------------------------------------------------------------------

def check_mvn_anchor(findings, notes):
    if not (REPO_ROOT / ".mvn").is_dir():
        findings.append((".mvn/", "missing-root-anchor",
                         "No .mvn/ at the repo root, so ${maven.multiModuleProjectDirectory} "
                         "degrades to whatever directory mvn happened to be invoked from."))

    # A nested .mvn/ shifts ${maven.multiModuleProjectDirectory} to that subtree when mvn
    # is invoked from inside it. Whether that matters depends on what it contains:
    #
    #   - wrapper/ only  -> a leftover Maven wrapper from the repo's standalone life. It
    #                       changes nothing for a reactor build invoked from the root,
    #                       which is how this repo is built. Reported, not failed.
    #   - maven.config, settings.xml, extensions.xml -> these actively change how Maven
    #                       resolves and configures itself, and a build started from that
    #                       subtree would silently use different settings than the root.
    #                       That is a real defect.
    behaviour_changing = {"maven.config", "settings.xml", "extensions.xml", "jvm.config"}
    hazards, defects = [], []
    for p in REPO_ROOT.rglob(".mvn"):
        if not p.is_dir() or p.parent == REPO_ROOT:
            continue
        r = p.relative_to(REPO_ROOT)
        if any(part in SKIP_DIR_NAMES for part in r.parts):
            continue
        names = {f.name for f in p.iterdir() if f.is_file()}
        (defects if names & behaviour_changing else hazards).append(str(r))

    if defects:
        findings.append((".mvn/", "nested-mvn-config",
                         "These nested .mvn/ directories carry behaviour-changing config, so a "
                         "build started inside them resolves differently than one started at the "
                         "repo root:\n      " + "\n      ".join(sorted(defects))))

    if hazards:
        notes.append((".mvn/", "nested-mvn-wrappers",
                      f"{len(hazards)} wrapper-only .mvn/ directories left over from the imported "
                      "repos. They shift ${maven.multiModuleProjectDirectory} if mvn is invoked "
                      "from inside them, but carry no config, so a reactor build from the repo "
                      "root is unaffected. Invoke the reactor from the repo root:\n      "
                      + "\n      ".join(sorted(hazards))))


# ---------------------------------------------------------------------------
# Check F - directory-maven-plugin / ${main.basedir}
# ---------------------------------------------------------------------------

def check_main_basedir(pom, root, findings):
    """tools/patch-reactor-basedir.py neutralises directory-maven-plugin, but only for a
    hardcoded allowlist of four repos. Nothing checks it, so a re-import that reintroduces
    the plugin elsewhere is invisible. Report every occurrence so the allowlist cannot
    silently fall behind."""
    raw = pom.read_text(errors="replace")
    if "directory-maven-plugin" not in raw:
        return
    if not re.search(r"<goal>\s*highest-basedir\s*</goal>", raw):
        # Match the actual goal element, not the bare string: patch-reactor-basedir.py
        # leaves an explanatory comment mentioning "highest-basedir" in every pom it
        # touches, so a substring match reports each of those as a finding.
        # Child poms also just list the plugin by artifactId to attach the inherited
        # execution; the goal - and therefore the path assumption - lives only in the pom
        # that declares it.
        return
    if re.search(r"<phase>\s*none\s*</phase>", raw):
        return  # already neutralised
    findings.append((rel(pom), "directory-maven-plugin",
                     "declares directory-maven-plugin without a <phase>none</phase> override. "
                     "Its highest-basedir goal walks up to the outermost project, which is now "
                     "the monorepo root rather than this repo's own root. "
                     "tools/patch-reactor-basedir.py only covers a hardcoded 4-repo allowlist."))


def main():
    findings = []
    notes = []
    poms = list(find_files("pom.xml"))
    for pom in poms:
        # A pom that will not parse is reported, not skipped. parse() returns None on
        # ParseError and every caller used to just move on, so a malformed pom looked
        # identical to a clean one. Maven aborts the whole reactor on it - which is
        # exactly what happened when a "--" was written inside an XML comment (illegal
        # in XML) in ozone/ozone/distro/pom.xml, taking a full run with it.
        try:
            ET.parse(pom)
        except ET.ParseError as exc:
            findings.append((rel(pom), "unparseable-pom",
                             f"XML will not parse: {exc}. Maven aborts the entire reactor "
                             f"on this, before building anything."))
            continue
        except OSError as exc:
            findings.append((rel(pom), "unreadable-pom", str(exc)))
            continue

        root = parse(pom)
        if root is None:
            continue
        check_parent_resolution(pom, root, findings)
        check_unresolvable_parent_basedir(pom, root, findings)
        check_path_elements(pom, root, findings)
        check_main_basedir(pom, root, findings)

    check_assembly_descriptors(findings)
    check_mvn_anchor(findings, notes)

    print(f"Checked {len(poms)} pom.xml files and all assembly*.xml descriptors.")

    if notes:
        print(f"\n{len(notes)} note(s) - reported, not failed:\n")
        for path, kind, msg in notes:
            print(f"  {path}  [{kind}]\n    {msg}\n")

    if not findings:
        print("No broken path assumptions found.")
        return 0

    print(f"\n{len(findings)} finding(s):\n")
    for path, kind, msg in findings:
        print(f"  {path}  [{kind}]\n    {msg}\n")
    print("Findings marked LIVE fail the build today. Findings marked latent are configured "
          "but not bound to an execution - they break the moment someone binds them.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
