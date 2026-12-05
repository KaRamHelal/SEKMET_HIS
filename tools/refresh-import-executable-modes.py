#!/usr/bin/env python3
"""Refresh and apply executable modes from every pinned upstream Git tree."""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent
MANIFEST = REPO_ROOT / "import-manifest.csv"
OUTPUT = REPO_ROOT / "import-executable-modes.tsv"
CACHE_ROOT = REPO_ROOT / ".import-tmp" / "mode-metadata"


def run(command: list[str], *, cwd: Path | None = None) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(command, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def read_owners() -> list[dict[str, str]]:
    with MANIFEST.open(newline="", encoding="utf-8") as stream:
        owners = [row for row in csv.DictReader(stream) if row.get("target_path")]
    owners.sort(key=lambda row: row["target_path"])
    return owners


def cache_name(target: str) -> str:
    return target.replace("/", "_")


def fetch_modes(owner: dict[str, str]) -> tuple[str, list[str]]:
    target = owner["target_path"]
    commit = owner["pinned_commit_sha"]
    source = owner["clone_url"]
    cache = CACHE_ROOT / cache_name(target)
    pin_file = cache / "pin"
    modes_file = cache / "modes.json"

    if pin_file.is_file() and modes_file.is_file() and pin_file.read_text().strip() == commit:
        return target, json.loads(modes_file.read_text(encoding="utf-8"))

    shutil.rmtree(cache, ignore_errors=True)
    cache.mkdir(parents=True)
    repository = cache / "repository.git"
    initialized = run(["git", "init", "--bare", "--quiet", str(repository)])
    if initialized.returncode:
        raise RuntimeError(f"{target}: git init failed: {initialized.stderr.decode(errors='replace')}")

    fetched = run([
        "git", f"--git-dir={repository}", "fetch", "--quiet", "--depth=1",
        "--filter=blob:none", source, commit,
    ])
    if fetched.returncode:
        fetched = run([
            "git", f"--git-dir={repository}", "fetch", "--quiet", "--depth=1",
            source, commit,
        ])
    if fetched.returncode:
        raise RuntimeError(
            f"{target}: fetch of {commit} failed: {fetched.stderr.decode(errors='replace')}"
        )

    tree = run([
        "git", f"--git-dir={repository}", "ls-tree", "-r", "-z", "--full-tree", "FETCH_HEAD",
    ])
    if tree.returncode:
        raise RuntimeError(f"{target}: ls-tree failed: {tree.stderr.decode(errors='replace')}")

    executable: list[str] = []
    for raw_entry in tree.stdout.split(b"\0"):
        if not raw_entry:
            continue
        metadata, raw_path = raw_entry.split(b"\t", 1)
        mode = metadata.split(b" ", 1)[0]
        if mode != b"100755":
            continue
        path = raw_path.decode("utf-8", errors="surrogateescape")
        if "\t" in path or "\n" in path or "\r" in path:
            raise RuntimeError(f"{target}: executable path cannot be represented in TSV: {path!r}")
        executable.append(path)

    executable.sort()
    modes_file.write_text(json.dumps(executable, indent=2) + "\n", encoding="utf-8")
    pin_file.write_text(commit + "\n", encoding="ascii")
    return target, executable


def apply_index(entries: list[tuple[str, str]]) -> None:
    full_paths = [f"{target}/{relative}" for target, relative in entries if relative != "-"]
    tracked = run(["git", "ls-files", "-z"], cwd=REPO_ROOT)
    if tracked.returncode:
        raise RuntimeError(tracked.stderr.decode(errors="replace"))
    tracked_paths = {
        path.decode("utf-8", errors="surrogateescape")
        for path in tracked.stdout.split(b"\0") if path
    }
    missing = [path for path in full_paths if path not in tracked_paths]
    if missing:
        preview = "\n".join(f"  {path}" for path in missing[:50])
        raise RuntimeError(f"{len(missing)} upstream executable paths are not tracked:\n{preview}")

    for offset in range(0, len(full_paths), 200):
        updated = run(
            ["git", "update-index", "--chmod=+x", "--", *full_paths[offset : offset + 200]],
            cwd=REPO_ROOT,
        )
        if updated.returncode:
            raise RuntimeError(updated.stderr.decode(errors="replace"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--jobs", type=int, default=8)
    parser.add_argument("--apply-index", action="store_true")
    args = parser.parse_args()

    owners = read_owners()
    CACHE_ROOT.mkdir(parents=True, exist_ok=True)
    results: dict[str, list[str]] = {}
    errors: list[str] = []
    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as executor:
        futures = {executor.submit(fetch_modes, owner): owner for owner in owners}
        for completed, future in enumerate(as_completed(futures), start=1):
            target = futures[future]["target_path"]
            try:
                result_target, modes = future.result()
                results[result_target] = modes
                print(
                    f"MODE_METADATA {completed}/{len(owners)} {result_target} executables={len(modes)}",
                    flush=True,
                )
            except Exception as exc:  # noqa: BLE001 - aggregate all owner failures
                errors.append(str(exc))
                print(f"MODE_METADATA_ERROR {target}: {exc}", file=sys.stderr, flush=True)

    if errors:
        print(f"executable-mode refresh failed for {len(errors)} owner(s)", file=sys.stderr)
        return 1

    entries: list[tuple[str, str]] = []
    for owner in owners:
        target = owner["target_path"]
        modes = results[target]
        if modes:
            entries.extend((target, relative) for relative in modes)
        else:
            entries.append((target, "-"))

    temporary = OUTPUT.with_suffix(".tsv.tmp")
    with temporary.open("w", encoding="utf-8", newline="") as stream:
        stream.write("# target_path\trelative_executable_path\n")
        for target, relative in entries:
            stream.write(f"{target}\t{relative}\n")
    temporary.replace(OUTPUT)

    if args.apply_index:
        try:
            apply_index(entries)
        except Exception as exc:  # noqa: BLE001 - present one actionable failure
            print(f"executable-mode index repair failed: {exc}", file=sys.stderr)
            return 1

    executable_count = sum(1 for _, relative in entries if relative != "-")
    print(
        f"EXECUTABLE_MODE_MANIFEST owners={len(owners)} executables={executable_count} "
        f"applied={str(args.apply_index).lower()}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
