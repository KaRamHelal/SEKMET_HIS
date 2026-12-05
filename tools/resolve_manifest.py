#!/usr/bin/env python3
"""Resolve tools/pin-spec.txt into import-manifest.csv.

For every component, resolve the declared pin to a real git commit SHA:
  tag  -> find a git tag matching the declared version, then its commit
  sha  -> verify the exact commit exists
  head -> default-branch HEAD

Anything that fails to resolve is reported. That report IS the answer to
"are the declared versions actually backed by source we can pin to?".
"""
import csv
import json
import re
import subprocess
import sys
from pathlib import Path

# Derived from this file's own location so the tool works on any checkout.
# It was hardcoded to one developer's absolute path, which meant it could not
# run in a container, in CI, or on a second clone.
ROOT = str(Path(__file__).resolve().parent.parent)
SPEC = f"{ROOT}/tools/pin-spec.txt"
OUT = f"{ROOT}/import-manifest.csv"
REPORT = f"{ROOT}/tools/pin-resolution-report.txt"


def gh(path, paginate=False):
    cmd = ["gh", "api", path]
    if paginate:
        cmd.append("--paginate")
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        return None
    try:
        return json.loads(r.stdout)
    except json.JSONDecodeError:
        # --paginate concatenates JSON arrays; stitch them
        try:
            return json.loads(r.stdout.replace("][", ","))
        except json.JSONDecodeError:
            return None


def norm(s):
    return re.sub(r"[^0-9a-zA-Z.]", "", s).lower()


def match_tag(tags, version, repo):
    """Find the tag whose name denotes exactly `version`. Returns (tag, how)."""
    names = [t["name"] for t in tags]
    v = version
    nv = norm(v)

    # 1. exact, or common prefixes
    candidates = [
        (v, "exact"),
        (f"v{v}", "v-prefix"),
        (f"{repo}-{v}", "repo-prefix"),
        (f"release-{v}", "release-prefix"),
        (f"{repo.replace('openmrs-module-', '')}-{v}", "module-prefix"),
    ]
    for cand, how in candidates:
        if cand in names:
            return cand, how

    # 2. any tag that normalises to the version, or ends with -<version>
    for n in names:
        if norm(n) == nv:
            return n, "normalised"
    suffix_hits = [n for n in names if norm(n).endswith(nv) and
                   re.search(r"[-_]" + re.escape(v) + r"$", n)]
    if len(suffix_hits) == 1:
        return suffix_hits[0], "suffix"
    if suffix_hits:
        return sorted(suffix_hits, key=len)[0], "suffix-ambiguous"
    return None, None


def main():
    rows, problems = [], []
    spec = []
    with open(SPEC) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split("|")
            if len(parts) != 6:
                problems.append(f"MALFORMED SPEC LINE: {line}")
                continue
            spec.append(parts)

    for target, org, repo, ptype, pval, rule in spec:
        info = gh(f"repos/{org}/{repo}")
        if not info or "default_branch" not in info:
            problems.append(f"REPO NOT FOUND        {target}  ({org}/{repo})")
            print(f"FAIL repo   {org}/{repo}")
            continue

        clone_url = info["clone_url"]
        lic = (info.get("license") or {}).get("spdx_id") or "NOASSERTION"
        branch = info["default_branch"]
        sha = label = None

        if ptype == "head":
            c = gh(f"repos/{org}/{repo}/commits/{branch}")
            if c and "sha" in c:
                sha, label = c["sha"], f"HEAD:{branch}"

        elif ptype == "sha":
            c = gh(f"repos/{org}/{repo}/commits/{pval}")
            if c and "sha" in c:
                sha, label = c["sha"], f"pinned-sha:{pval[:12]}"
            else:
                problems.append(f"SHA NOT FOUND         {target}  {pval}")

        elif ptype == "tag":
            tags = gh(f"repos/{org}/{repo}/tags?per_page=100", paginate=True) or []
            tag, how = match_tag(tags, pval, repo)
            if tag:
                c = gh(f"repos/{org}/{repo}/commits/{tag}")
                if c and "sha" in c:
                    sha, label = c["sha"], f"tag:{tag}"
                    if how in ("suffix-ambiguous",):
                        problems.append(
                            f"TAG AMBIGUOUS         {target}  want {pval} -> chose '{tag}'")
            else:
                sample = ", ".join(t["name"] for t in tags[:8]) or "(no tags at all)"
                problems.append(
                    f"NO TAG FOR VERSION    {target}  want '{pval}'  | {len(tags)} tags, e.g. {sample}")
                # fall back to HEAD so the row still exists, but flag it
                c = gh(f"repos/{org}/{repo}/commits/{branch}")
                if c and "sha" in c:
                    sha, label = c["sha"], f"UNRESOLVED-fellback-HEAD:{branch}"

        if not sha:
            problems.append(f"NO COMMIT RESOLVED    {target}")
            print(f"FAIL sha    {org}/{repo}")
            continue

        rows.append([target, org, repo, clone_url, sha, label, pval, rule, lic])
        flag = "!" if label.startswith("UNRESOLVED") else " "
        print(f"{flag}OK {label:38s} {org}/{repo}")

    with open(OUT, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["target_path", "org", "repo", "clone_url",
                    "pinned_commit_sha", "pinned_ref_label", "declared_version",
                    "pin_rule", "license"])
        w.writerows(rows)

    with open(REPORT, "w") as f:
        f.write(f"Resolved {len(rows)} components; {len(problems)} problems.\n\n")
        f.write("\n".join(problems) if problems else "No problems.\n")

    print("\n" + "=" * 70)
    print(f"{len(rows)} rows -> {OUT}")
    print(f"{len(problems)} problems -> {REPORT}")
    if problems:
        print("-" * 70)
        for p in problems:
            print(p)


if __name__ == "__main__":
    main()
