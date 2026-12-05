#!/usr/bin/env python3
"""Pin main.basedir per repository (phase A2).

Five imported repos locate their license header relative to `main.basedir`, and
set that property with directory-maven-plugin's `highest-basedir` goal. Highest
in the *reactor* - which used to be the repo root and is now the monorepo root.
o3forms failed on exactly this:

    Cannot read header document /path/to/SEKMET_HIS/resources/license-header.txt

Every one of the five keeps its header file at its own root, so the fix is to
say so explicitly and stop the plugin recomputing it:

  1. root pom      -> <main.basedir>${project.basedir}</main.basedir>
  2. child poms    -> <main.basedir>${project.parent.basedir}</main.basedir>
  3. the highest-basedir execution -> <phase>none</phase>

queue and cohort already declare (1) and (2); they need only (3). Idempotent.
"""
import os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPOS = [
    "platform/openmrs-module-o3forms",
    "platform/openmrs-module-orderexpansion",
    "platform/openmrs-module-queue",
    "platform/openmrs-module-cohort",
]
NOTE = ("<!-- Pinned for the SRX HIS reactor: directory-maven-plugin's highest-basedir "
        "resolves to the monorepo root, not this repo's. -->")


def indent_of(line):
    return line[: len(line) - len(line.lstrip())]


def set_property(text, value):
    """Insert or correct <main.basedir> inside the first <properties> block."""
    m = re.search(r"<main\.basedir>(.*?)</main\.basedir>", text)
    if m:
        return (text, False) if m.group(1) == value else (
            text[: m.start(1)] + value + text[m.end(1):], True)
    m = re.search(r"^([ \t]*)<properties>[ \t]*\n", text, re.M)
    if m:
        pad = m.group(1) + "    "
        ins = f"{pad}{NOTE}\n{pad}<main.basedir>{value}</main.basedir>\n"
        return text[: m.end()] + ins + text[m.end():], True

    # No <properties> block at all - open one just before <build>, or failing
    # that just before </project>.
    m = re.search(r"^([ \t]*)<build>", text, re.M)
    anchor, pad = (m.start(), m.group(1)) if m else (text.rindex("</project>"), "    ")
    blk = (f"{pad}<properties>\n{pad}    {NOTE}\n"
           f"{pad}    <main.basedir>{value}</main.basedir>\n{pad}</properties>\n\n")
    return text[:anchor] + blk + text[anchor:], True


def disable_highest_basedir(text):
    """Set <phase>none</phase> on the execution that declares highest-basedir."""
    changed = False
    for m in list(re.finditer(r"<execution>(?:(?!</execution>).)*?highest-basedir"
                              r"(?:(?!</execution>).)*?</execution>", text, re.S)):
        block = m.group(0)
        if "<phase>none</phase>" in block:
            continue
        new = re.sub(r"<phase>[^<]*</phase>", "<phase>none</phase>", block, count=1)
        if new == block:  # no phase declared at all
            new = block.replace("</goals>", "</goals>\n                            "
                                            "<phase>none</phase>", 1)
        text = text[: m.start()] + new + text[m.end():]
        changed = True
    return text, changed


def main():
    touched = 0
    for repo in REPOS:
        base = os.path.join(ROOT, repo)
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = [d for d in dirnames if d not in ("target", ".git")]
            if "pom.xml" not in filenames:
                continue
            p = os.path.join(dirpath, "pom.xml")
            rel = os.path.relpath(p, ROOT)
            text = orig = open(p).read()
            is_root = os.path.dirname(p) == base
            # Children need the property spelled out too: with highest-basedir
            # disabled they would otherwise inherit ${project.basedir} and resolve
            # it against themselves rather than against the repo root.
            if is_root or "main.basedir" in text or "license-maven-plugin" in text:
                text, _ = set_property(
                    text, "${project.basedir}" if is_root else "${project.parent.basedir}")
            text, _ = disable_highest_basedir(text)
            if text != orig:
                open(p, "w").write(text)
                print("  patched", rel)
                touched += 1
    print(f"\n{touched} pom(s) patched")


if __name__ == "__main__":
    sys.exit(main())
