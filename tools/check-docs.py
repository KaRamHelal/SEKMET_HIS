#!/usr/bin/env python3
"""Validate durable documentation links without external dependencies."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from urllib.parse import unquote


ROOT = Path(__file__).resolve().parent.parent
LINK = re.compile(r"(?<!!)\[[^\]]+\]\(([^)]+)\)")
REQUIRED = [
    "README.md",
    "docs/architecture/system-overview.md",
    "docs/architecture/application-boundaries-and-data-flow.md",
    "docs/architecture/identity-edge-and-session.md",
    "docs/architecture/build-release-and-provenance.md",
    "docs/architecture/frontend-o3.md",
    "docs/architecture/analytics.md",
    "docs/architecture/hospital-finance-interoperability.md",
    "docs/operations/vps-build-release-deploy.md",
    "docs/operations/persistent-state-seeding-and-recovery.md",
    "docs/operations/edge-routing-and-tls.md",
    "docs/operations/testing-strategy.md",
    "docs/operations/troubleshooting-gotchas.md",
    "docs/operations/hospital-finance.md",
    "testing/README.md",
]


def markdown_files() -> list[Path]:
    result = [ROOT / "README.md", ROOT / "deploy/README.md", ROOT / "deploy/EDGE_CONTRACT.md"]
    for directory in ("docs", "testing"):
        result.extend(sorted((ROOT / directory).rglob("*.md")))
    return sorted(set(path for path in result if path.is_file()))


def link_target(source: Path, raw: str) -> Path | None:
    value = raw.strip().strip("<>").split(maxsplit=1)[0]
    if not value or value.startswith(("#", "http://", "https://", "mailto:")):
        return None
    value = unquote(value.split("#", 1)[0])
    if not value:
        return None
    return (source.parent / value).resolve()


def main() -> int:
    failures: list[str] = []
    for relative in REQUIRED:
        if not (ROOT / relative).is_file():
            failures.append(f"required durable document is absent: {relative}")

    files = markdown_files()
    checked = 0
    for source in files:
        text = source.read_text(encoding="utf-8")
        if "deploy/.env.local](" in text:
            failures.append(f"secret-bearing deployment file must not be linked: {source.relative_to(ROOT)}")
        for match in LINK.finditer(text):
            target = link_target(source, match.group(1))
            if target is None:
                continue
            checked += 1
            try:
                target.relative_to(ROOT)
            except ValueError:
                failures.append(
                    f"local link escapes repository: {source.relative_to(ROOT)} -> {match.group(1)}"
                )
                continue
            if not target.exists():
                failures.append(
                    f"broken link: {source.relative_to(ROOT)} -> {match.group(1)}"
                )

    if failures:
        for failure in failures:
            print(f"DOCS=FAIL {failure}", file=sys.stderr)
        return 1
    print(f"DOCS=PASS files={len(files)} local_links={checked}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
