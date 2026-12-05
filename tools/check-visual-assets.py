#!/usr/bin/env python3
"""Validate the production SEKMET visual-asset contract."""

from __future__ import annotations

import hashlib
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "visual_assets"

RASTER_SPECS = {
    "favicons/logo-512.png": ((512, 512), None),
    "o3_frontend/sekmet_login_backdrop.webp": ((1920, 1080), 250_000),
    "keycloak/keycloak_backdrop.jpg": ((1920, 1080), 300_000),
    "odoo/sekmet_company_logo_web.png": ((180, 50), None),
    "odoo/sekmet_company_logo_print.png": ((600, 200), None),
    "senaite/sekmet_senaite_logo.png": ((240, 50), None),
    "orthanc/sekmet_orthanc_logo.png": ((200, 50), None),
}

SVG_SPECS = {
    "favicons/sekmet_emblem.svg": (512, 512),
    "o3_frontend/sekmet_navbar_logo.svg": (240, 40),
    "o3_frontend/sekmet_login_logo.svg": (256, 64),
    "keycloak/keycloak_header_logo.svg": (250, 50),
    "pharmacy/sekmet_pharmacy_logo.svg": (240, 40),
    "pharmacy/sekmet_pharmacy_icon.svg": (64, 64),
}


def fail(message: str, failures: list[str]) -> None:
    failures.append(message)
    print(f"FAIL: {message}")


def parse_number(value: str | None) -> float | None:
    if value is None:
        return None
    value = value.strip().removesuffix("px")
    try:
        return float(value)
    except ValueError:
        return None


def check_rasters(failures: list[str]) -> None:
    for relative, (expected_size, max_bytes) in RASTER_SPECS.items():
        path = ASSETS / relative
        if not path.is_file():
            fail(f"missing {relative}", failures)
            continue
        with Image.open(path) as image:
            if image.size != expected_size:
                fail(
                    f"{relative} is {image.size[0]}x{image.size[1]}, expected "
                    f"{expected_size[0]}x{expected_size[1]}",
                    failures,
                )
            if relative.endswith(".png") and "A" not in image.getbands():
                fail(f"{relative} has no alpha channel", failures)
            if relative == "odoo/sekmet_company_logo_print.png":
                dpi = image.info.get("dpi", (0, 0))
                if min(dpi) < 299:
                    fail(f"{relative} is not tagged at 300 DPI (found {dpi})", failures)
                alpha_bounds = image.getchannel("A").getbbox()
                if alpha_bounds is None:
                    fail(f"{relative} contains no visible artwork", failures)
                else:
                    artwork_width = alpha_bounds[2] - alpha_bounds[0]
                    artwork_height = alpha_bounds[3] - alpha_bounds[1]
                    if artwork_width < 300 or artwork_height < 90:
                        fail(
                            f"{relative} artwork is only {artwork_width}x{artwork_height} "
                            "inside the 600x200 canvas",
                            failures,
                        )
        if max_bytes is not None and path.stat().st_size > max_bytes:
            fail(
                f"{relative} is {path.stat().st_size} bytes, limit is {max_bytes}",
                failures,
            )


def check_ico(failures: list[str]) -> None:
    path = ASSETS / "favicons/favicon.ico"
    if not path.is_file():
        fail("missing favicons/favicon.ico", failures)
        return
    with Image.open(path) as icon:
        sizes = set(icon.ico.sizes())
    expected = {(16, 16), (32, 32), (48, 48)}
    if not expected.issubset(sizes):
        fail(f"favicon.ico layers are {sorted(sizes)}, expected {sorted(expected)}", failures)


def check_svgs(failures: list[str]) -> None:
    for relative, expected_size in SVG_SPECS.items():
        path = ASSETS / relative
        if not path.is_file():
            fail(f"missing {relative}", failures)
            continue
        raw = path.read_text(encoding="utf-8")
        try:
            root = ET.fromstring(raw)
        except ET.ParseError as error:
            fail(f"{relative} is invalid XML: {error}", failures)
            continue
        width = parse_number(root.attrib.get("width"))
        height = parse_number(root.attrib.get("height"))
        if (width, height) != tuple(float(v) for v in expected_size):
            fail(
                f"{relative} declares {root.attrib.get('width')}x"
                f"{root.attrib.get('height')}, expected {expected_size[0]}x{expected_size[1]}",
                failures,
            )
        if "<image" in raw or "data:image" in raw:
            fail(f"{relative} embeds raster imagery", failures)
        if path.stat().st_size > 150_000:
            fail(f"{relative} is an excessive {path.stat().st_size} bytes", failures)


def check_distinct_workspace_assets(failures: list[str]) -> None:
    groups = [
        (
            "primary/workspace logos",
            [
                "o3_frontend/sekmet_login_logo.svg",
                "keycloak/keycloak_header_logo.svg",
                "pharmacy/sekmet_pharmacy_logo.svg",
            ],
        ),
        (
            "corporate and pharmacy icons",
            ["favicons/sekmet_emblem.svg", "pharmacy/sekmet_pharmacy_icon.svg"],
        ),
    ]
    for label, relatives in groups:
        hashes: dict[str, list[str]] = {}
        for relative in relatives:
            path = ASSETS / relative
            if not path.is_file():
                continue
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            hashes.setdefault(digest, []).append(relative)
        for duplicates in hashes.values():
            if len(duplicates) > 1:
                fail(f"{label} are byte-identical: {', '.join(duplicates)}", failures)


def main() -> int:
    failures: list[str] = []
    check_rasters(failures)
    check_ico(failures)
    check_svgs(failures)
    check_distinct_workspace_assets(failures)
    if failures:
        print(f"Visual asset gate: {len(failures)} failure(s)")
        return 1
    print("Visual asset gate: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
