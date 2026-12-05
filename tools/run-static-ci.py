#!/usr/bin/env python3
"""Run all static verification checks declared in testing/test-catalog.yaml."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG_PATH = ROOT / "testing/test-catalog.yaml"


def run_check(entry: dict) -> tuple[bool, float, str]:
    test_id = entry["id"]
    argv = entry["argv"]
    timeout = int(entry.get("timeoutSeconds", 120))
    marker = entry.get("expectedMarker", "")
    missing_tools = [t for t in entry.get("requiredTools", []) if shutil.which(t) is None]
    if missing_tools:
        return False, 0.0, f"missing required tools: {', '.join(missing_tools)}"

    env = dict(os.environ)
    env["GIT_OPTIONAL_LOCKS"] = "0"
    start = time.monotonic()
    try:
        proc = subprocess.run(
            argv,
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return False, time.monotonic() - start, f"timed out after {timeout}s"

    elapsed = time.monotonic() - start
    combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
    if proc.returncode != 0:
        tail = "\n".join(combined.strip().splitlines()[-15:])
        return False, elapsed, f"exit {proc.returncode}\n{tail}"
    if marker and marker not in combined:
        tail = "\n".join(combined.strip().splitlines()[-10:])
        return False, elapsed, f"missing expected marker {marker!r}\n{tail}"
    return True, elapsed, ""


def main() -> int:
    parser = argparse.ArgumentParser(description="Run SEKMET HIS static CI checks.")
    parser.add_argument("--only", nargs="*", help="Run only specified check IDs")
    args = parser.parse_args()

    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    tests = catalog["staticCi"]["tests"]
    if args.only:
        wanted = set(args.only)
        tests = [t for t in tests if t["id"] in wanted]
        if not tests:
            print(f"ERROR: no matching static checks for {sorted(wanted)}", file=sys.stderr)
            return 2

    passed = 0
    failed: list[tuple[str, str]] = []
    for entry in tests:
        tid = entry["id"]
        ok, elapsed, detail = run_check(entry)
        status = "PASS" if ok else "FAIL"
        print(f"[{status}] {tid} ({elapsed:.2f}s)", flush=True)
        if ok:
            passed += 1
        else:
            failed.append((tid, detail))
            for line in detail.splitlines():
                print(f"       {line}", flush=True)

    print(f"\nSTATIC_CI_SUMMARY: passed={passed} failed={len(failed)} total={len(tests)}")
    if failed:
        print("FAILED_CHECKS:", ", ".join(tid for tid, _ in failed))
        return 1
    print("SEKMET_STATIC_CI=PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
