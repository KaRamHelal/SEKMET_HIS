#!/usr/bin/env python3
"""Generate the production SEKMET visual assets from clean vector masters."""

from __future__ import annotations

import subprocess
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.svgLib.path import parse_path
from fontTools.ttLib import TTFont
from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "visual_assets"
MASTER_DIR = ASSETS / "brand_master"
PRIMARY_MASTER = MASTER_DIR / "sekmet_primary_lockup.svg"

NAVY = "#071F45"
GOLD = "#C99018"
LIMESTONE = "#F3EFE6"
SLATE = "#303740"

FONT_REGULAR = Path("/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf")
FONT_BOLD = Path("/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf")


def copy_asset(source: Path, relative_destination: str) -> None:
    destination = ROOT / relative_destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)


def sync_consumer_assets() -> None:
    """Publish approved derivatives into checked-in application build contexts."""

    copies = {
        "favicons/favicon.ico": [
            "frontend-o3/openmrs-esm-core/packages/shell/esm-app-shell/src/assets/favicon.ico",
            "ozone/ozone/distro/configs/orthanc/initializer_config/branding/favicon.ico",
            "imaging/orthanc-core/OrthancServer/OrthancExplorer/images/favicon.ico",
            "imaging/ohif-viewers/platform/app/public/assets/favicon.ico",
            "deploy/branding/assets/favicon.ico",
            "erp/odoo-core/addons/web/static/img/favicon.ico",
        ],
        "favicons/logo-512.png": [
            "frontend-o3/openmrs-esm-core/packages/shell/esm-app-shell/src/assets/logo-512.png",
        ],
        "favicons/sekmet_emblem.svg": ["deploy/branding/assets/sekmet_emblem.svg"],
        "o3_frontend/sekmet_navbar_logo.svg": [
            "ozone/ozone/distro/configs/openmrs/frontend_config/branding/sekmet_navbar_logo.svg",
        ],
        "o3_frontend/sekmet_login_logo.svg": [
            "ozone/ozone/distro/configs/openmrs/frontend_config/branding/sekmet_login_logo.svg",
            "deploy/branding/assets/sekmet_logo.svg",
        ],
        "o3_frontend/sekmet_login_backdrop.webp": [
            "ozone/ozone/distro/configs/openmrs/frontend_config/branding/sekmet_login_backdrop.webp",
            "deploy/branding/assets/sekmet_login_backdrop.webp",
        ],
        "keycloak/keycloak_backdrop.jpg": [
            "ozone/ozone/distro/configs/keycloak/themes/sekmet/login/resources/img/sekmet_backdrop.jpg",
        ],
        "pharmacy/sekmet_pharmacy_logo.svg": [
            "ozone/ozone/distro/configs/openmrs/frontend_config/branding/sekmet_pharmacy_logo.svg",
        ],
        "pharmacy/sekmet_pharmacy_icon.svg": [
            "ozone/ozone/distro/configs/openmrs/frontend_config/branding/sekmet_pharmacy_icon.svg",
            "frontend-o3/openmrs-esm-dispensing-app/src/assets/sekmet_pharmacy_icon.svg",
        ],
        "orthanc/sekmet_orthanc_logo.png": [
            "ozone/ozone/distro/configs/orthanc/initializer_config/branding/sekmet_orthanc_logo.png",
        ],
    }
    for relative_source, destinations in copies.items():
        source = ASSETS / relative_source
        for destination in destinations:
            copy_asset(source, destination)

    with Image.open(ASSETS / "favicons/logo-512.png") as image:
        for size in (16, 32):
            image.resize((size, size), Image.Resampling.LANCZOS).save(
                ROOT
                / f"imaging/ohif-viewers/platform/app/public/assets/favicon-{size}x{size}.png"
            )

    keycloak_images = ROOT / "ozone/ozone/distro/configs/keycloak/themes/sekmet/login/resources/img"
    keycloak_images.mkdir(parents=True, exist_ok=True)
    render_png(
        ASSETS / "keycloak/keycloak_header_logo.svg",
        keycloak_images / "logo.png",
        613,
        142,
    )
    with Image.open(ASSETS / "favicons/logo-512.png") as image:
        image.save(keycloak_images / "favicon.ico", format="ICO", sizes=[(32, 32)])
    render_png(
        ASSETS / "brand_master/sekmet_laboratory.svg",
        keycloak_images / "senaite-small.png",
        300,
        81,
    )
    render_png(PRIMARY_MASTER, keycloak_images / "superset-logo-small.png", 320, 83)
    gold_path, navy_path = read_primary_paths()
    (keycloak_images / "odoo-logo.svg").write_text(
        svg_document(
            919,
            495,
            workspace_lockup(
                gold_path,
                navy_path,
                width=919,
                height=495,
                descriptor="FINANCIALS",
            ),
            title="SEKMET Financials",
        ),
        encoding="utf-8",
    )
    (keycloak_images / "openmrs-logo.svg").write_text(
        svg_document(
            221,
            56,
            primary_lockup(gold_path, navy_path, width=221, height=56, padding=2),
            title="SEKMET",
        ),
        encoding="utf-8",
    )

    # The legacy Carbon theme is not selected by the current realm, but it is a
    # complete browser surface kept in the distro. Replace its stock artwork in
    # place as well so a future theme switch cannot resurrect vendor branding.
    carbon_images = ROOT / "ozone/ozone/distro/configs/keycloak/themes/carbon/login/resources/img"
    carbon_images.mkdir(parents=True, exist_ok=True)
    copy_asset(keycloak_images / "logo.png", str(carbon_images.relative_to(ROOT) / "ozone-logo.png"))
    with Image.open(ASSETS / "favicons/logo-512.png") as image:
        image.resize((32, 32), Image.Resampling.LANCZOS).save(carbon_images / "faviconV2.png")
    render_png(
        ASSETS / "brand_master/sekmet_laboratory.svg",
        carbon_images / "senaite-small.png",
        300,
        81,
    )
    render_png(PRIMARY_MASTER, carbon_images / "superset-logo-small.png", 320, 83)
    gold_path, navy_path = read_primary_paths()
    (carbon_images / "odoo-logo.svg").write_text(
        svg_document(
            919,
            495,
            workspace_lockup(
                gold_path,
                navy_path,
                width=919,
                height=495,
                descriptor="FINANCIALS",
            ),
            title="SEKMET Financials",
        ),
        encoding="utf-8",
    )
    (carbon_images / "openmrs-logo.svg").write_text(
        svg_document(
            221,
            56,
            primary_lockup(gold_path, navy_path, width=221, height=56, padding=2),
            title="SEKMET",
        ),
        encoding="utf-8",
    )

    # Odoo's public pages refer to these stock filenames directly.  Replace the
    # files in place and retain every existing pixel/viewport contract.
    odoo_images = ROOT / "erp/odoo-core/addons/web/static/img"
    for name, width, height in (
        ("logo.png", 180, 79),
        ("nologo.png", 180, 79),
        ("logo2.png", 300, 131),
        ("odoo_logo_tiny.png", 62, 20),
        ("logo_inverse_white_206px.png", 627, 206),
    ):
        render_png(PRIMARY_MASTER, odoo_images / name, width, height)
    gold_path, navy_path = read_primary_paths()
    for name in ("odoo_logo.svg", "odoo_logo_dark.svg"):
        (odoo_images / name).write_text(
            svg_document(
                621,
                196,
                primary_lockup(gold_path, navy_path, width=621, height=196, padding=8),
                title="SEKMET",
            ),
            encoding="utf-8",
        )

    # SENAITE's toolbar slot currently consumes a 709x140 SVG.  The checked-in
    # extension publishes the replacement under the same format and viewport.
    senaite_logo = ROOT / "lab/senaite.monkeypatches/src/senaite/monkeypatches/static/senaite.svg"
    senaite_logo.parent.mkdir(parents=True, exist_ok=True)
    senaite_logo.write_text(
        svg_document(
            709,
            140,
            workspace_lockup(
                gold_path,
                navy_path,
                width=709,
                height=140,
                descriptor="LABORATORY",
            ),
            title="SEKMET Laboratory",
        ),
        encoding="utf-8",
    )

    gold_path, _ = read_primary_paths()
    shell_logo = ROOT / "frontend-o3/openmrs-esm-core/packages/shell/esm-app-shell/src/assets/logo.svg"
    shell_logo.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 3072 3072" '
        'width="100%" height="100%" role="img" aria-labelledby="title">\n'
        '  <title id="title">SEKMET</title>\n'
        f'{app_icon_body(gold_path, width=3072, height=3072)}\n'
        '</svg>\n',
        encoding="utf-8",
    )

    # O3 still registers these stock-named SVGs as the login/navigation fallback
    # sprite. Configured deployments use the external branding files above, but
    # the fallback must be branded too. Preserve every existing viewport.
    styleguide_logos = (
        ROOT
        / "frontend-o3/openmrs-esm-core/packages/framework/esm-styleguide/src/logo"
    )
    styleguide_logos.mkdir(parents=True, exist_ok=True)
    for name in ("openmrs-logo-full.svg", "openmrs-logo-partial.svg"):
        (styleguide_logos / name).write_text(
            svg_document(
                380,
                119,
                primary_lockup(
                    gold_path,
                    navy_path,
                    width=380,
                    height=119,
                    gold_fill="var(--logo-orange)",
                    word_fill="var(--logo-red)",
                    padding=4,
                ),
                title="SEKMET",
            ),
            encoding="utf-8",
        )
    (styleguide_logos / "openmrs-logo-icon.svg").write_text(
        svg_document(
            121,
            118,
            emblem_body(gold_path, width=121, height=118, fill="var(--logo-orange)"),
            title="SEKMET",
        ),
        encoding="utf-8",
    )
    (styleguide_logos / "openmrs-logo-white.svg").write_text(
        svg_document(
            380,
            119,
            primary_lockup(
                gold_path,
                navy_path,
                width=380,
                height=119,
                gold_fill="var(--logo-white)",
                word_fill="var(--logo-white)",
                padding=4,
            ),
            title="SEKMET",
        ),
        encoding="utf-8",
    )
    render_png(
        PRIMARY_MASTER,
        ROOT / "frontend-o3/openmrs-esm-core/packages/framework/esm-styleguide/logo/openmrs_logo.png",
        502,
        125,
    )


def svg_document(width: int, height: int, body: str, *, title: str) -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-labelledby="title">\n'
        f'  <title id="title">{title}</title>\n'
        f'{body}\n'
        '</svg>\n'
    )


def write_svg(relative: str, width: int, height: int, body: str, title: str) -> Path:
    path = ASSETS / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(svg_document(width, height, body, title=title), encoding="utf-8")
    return path


def path_bounds(data: str) -> tuple[float, float, float, float]:
    pen = BoundsPen(None)
    parse_path(data, pen)
    if pen.bounds is None:
        raise ValueError("empty SVG path")
    return pen.bounds


def fit_transform(
    bounds: tuple[float, float, float, float],
    box: tuple[float, float, float, float],
) -> str:
    x0, y0, x1, y1 = bounds
    box_x, box_y, box_width, box_height = box
    scale = min(box_width / (x1 - x0), box_height / (y1 - y0))
    tx = box_x + (box_width - ((x1 - x0) * scale)) / 2 - (x0 * scale)
    ty = box_y + (box_height - ((y1 - y0) * scale)) / 2 - (y0 * scale)
    return f"translate({tx:.5f} {ty:.5f}) scale({scale:.7f})"


def read_primary_paths() -> tuple[str, str]:
    root = ET.parse(PRIMARY_MASTER).getroot()
    by_fill: dict[str, str] = {}
    for node in root.iter():
        if node.tag.endswith("path") and "d" in node.attrib:
            fill = node.attrib.get("fill", "").upper()
            by_fill[fill] = node.attrib["d"]
    try:
        return by_fill[GOLD], by_fill[NAVY]
    except KeyError as error:
        raise RuntimeError(f"primary master is missing {error.args[0]}") from error


class OutlinedFont:
    def __init__(self, path: Path) -> None:
        self.font = TTFont(path)
        self.glyph_set = self.font.getGlyphSet()
        self.cmap = self.font.getBestCmap()
        self.metrics = self.font["hmtx"].metrics
        self.units_per_em = self.font["head"].unitsPerEm

    def width(self, text: str, size: float, tracking: float = 0) -> float:
        scale = size / self.units_per_em
        advances = 0
        for character in text:
            glyph_name = self.cmap.get(ord(character), ".notdef")
            advances += self.metrics[glyph_name][0]
        return advances * scale + max(0, len(text) - 1) * tracking

    def paths(
        self,
        text: str,
        *,
        size: float,
        x: float,
        baseline: float,
        fill: str,
        tracking: float = 0,
        opacity: float | None = None,
    ) -> str:
        scale = size / self.units_per_em
        cursor = x
        output: list[str] = []
        opacity_attr = "" if opacity is None else f' opacity="{opacity:.3f}"'
        for character in text:
            glyph_name = self.cmap.get(ord(character), ".notdef")
            glyph = self.glyph_set[glyph_name]
            pen = SVGPathPen(self.glyph_set)
            glyph.draw(pen)
            data = pen.getCommands()
            if data:
                output.append(
                    f'  <path fill="{fill}"{opacity_attr} d="{data}" '
                    f'transform="translate({cursor:.4f} {baseline:.4f}) '
                    f'scale({scale:.7f} {-scale:.7f})"/>'
                )
            cursor += self.metrics[glyph_name][0] * scale + tracking
        return "\n".join(output)


REGULAR = OutlinedFont(FONT_REGULAR)
BOLD = OutlinedFont(FONT_BOLD)


def primary_lockup(
    gold_path: str,
    navy_path: str,
    *,
    width: int,
    height: int,
    gold_fill: str = GOLD,
    word_fill: str = NAVY,
    padding: float = 0,
) -> str:
    transform = fit_transform(
        (0, 0, 4096, 1012),
        (padding, padding, width - 2 * padding, height - 2 * padding),
    )
    return (
        f'  <g transform="{transform}">\n'
        f'    <path fill="{gold_fill}" fill-rule="evenodd" d="{gold_path}"/>\n'
        f'    <path fill="{word_fill}" fill-rule="evenodd" d="{navy_path}"/>\n'
        f'  </g>'
    )


def emblem_body(gold_path: str, *, width: int, height: int, fill: str = GOLD) -> str:
    transform = fit_transform(path_bounds(gold_path), (34, 34, width - 68, height - 68))
    return (
        f'  <path fill="{fill}" fill-rule="evenodd" d="{gold_path}" '
        f'transform="{transform}"/>'
    )


def app_icon_body(gold_path: str, *, width: int, height: int) -> str:
    transform = fit_transform(path_bounds(gold_path), (82, 82, width - 164, height - 164))
    return (
        f'  <rect width="{width}" height="{height}" rx="104" fill="{NAVY}"/>\n'
        f'  <path fill="{GOLD}" fill-rule="evenodd" d="{gold_path}" '
        f'transform="{transform}"/>'
    )


def workspace_lockup(
    gold_path: str,
    navy_path: str,
    *,
    width: int,
    height: int,
    descriptor: str,
    reversed_art: bool = False,
    descriptor_font_size: float | None = None,
) -> str:
    emblem_fill = "#FFFFFF" if reversed_art else GOLD
    word_fill = "#FFFFFF" if reversed_art else NAVY
    descriptor_fill = "#FFFFFF" if reversed_art else SLATE
    if height >= 100:
        emblem_size = height * 0.70
        emblem_x = height * 0.10
        word_x = height * 0.90
        word_height = height * 0.28
        word_y = height * 0.17
        word_max_width = width - word_x - (height * 0.10)
        descriptor_size = height * 0.15
        descriptor_y = height * 0.82
        descriptor_tracking = height * 0.012
    else:
        emblem_size = min(height - 8, 40)
        emblem_x = 4
        word_x = emblem_size + 12
        word_height = 16 if height >= 50 else 14
        word_y = 5
        word_max_width = min(width - word_x - 4, 118)
        descriptor_size = 8 if height >= 50 else 7
        descriptor_y = height - 6
        descriptor_tracking = 0.65
    if descriptor_font_size is not None:
        descriptor_size = descriptor_font_size
    emblem_transform = fit_transform(
        path_bounds(gold_path),
        (emblem_x, (height - emblem_size) / 2, emblem_size, emblem_size),
    )
    word_transform = fit_transform(
        path_bounds(navy_path),
        (word_x, word_y, word_max_width, word_height),
    )
    return (
        f'  <path fill="{emblem_fill}" fill-rule="evenodd" d="{gold_path}" '
        f'transform="{emblem_transform}"/>\n'
        f'  <path fill="{word_fill}" fill-rule="evenodd" d="{navy_path}" '
        f'transform="{word_transform}"/>\n'
        f'{BOLD.paths(descriptor, size=descriptor_size, x=word_x, baseline=descriptor_y, fill=descriptor_fill, tracking=descriptor_tracking, opacity=0.88)}'
    )


def pharmacy_icon() -> str:
    return f'''  <circle cx="32" cy="32" r="28" fill="none" stroke="{NAVY}" stroke-width="3"/>
  <g transform="rotate(-35 32 32)">
    <rect x="25" y="11" width="14" height="42" rx="7" fill="none" stroke="{GOLD}" stroke-width="5"/>
    <path d="M25 32h14" stroke="{GOLD}" stroke-width="5"/>
    <path d="M28 16h8v14h-8z" fill="{LIMESTONE}"/>
  </g>
  <circle cx="47" cy="17" r="3" fill="{GOLD}"/>'''


def render_png(svg_path: Path, png_path: Path, width: int, height: int, *, dpi: int | None = None) -> None:
    png_path.parent.mkdir(parents=True, exist_ok=True)
    command = [
        "convert",
        "-background",
        "none",
        "-density",
        "288",
        str(svg_path),
        "-filter",
        "Lanczos",
        "-resize",
        f"{width}x{height}!",
        "-alpha",
        "on",
        "-strip",
    ]
    if dpi is not None:
        command.extend(["-units", "PixelsPerInch", "-density", str(dpi)])
    command.append(f"PNG32:{png_path}")
    subprocess.run(command, check=True)
    if dpi is not None:
        with Image.open(png_path) as image:
            image.save(png_path, dpi=(dpi, dpi))


def encode_backdrop(source: Path, target: Path, *, target_bytes: int, webp: bool) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    for quality in range(86, 59, -2):
        command = [
            "convert",
            str(source),
            "-colorspace",
            "sRGB",
            "-filter",
            "Lanczos",
            "-resize",
            "1920x1080^",
            "-gravity",
            "center",
            "-extent",
            "1920x1080",
            "-strip",
            "-quality",
            str(quality),
        ]
        if webp:
            command.extend(["-define", "webp:method=6"])
        command.append(str(target))
        subprocess.run(command, check=True)
        if target.stat().st_size <= target_bytes:
            return
    raise RuntimeError(f"could not encode {target} below {target_bytes} bytes")


def main() -> None:
    gold_path, navy_path = read_primary_paths()

    emblem = write_svg(
        "favicons/sekmet_emblem.svg",
        512,
        512,
        emblem_body(gold_path, width=512, height=512),
        "SEKMET emblem",
    )
    app_icon = write_svg(
        "brand_master/sekmet_app_icon.svg",
        512,
        512,
        app_icon_body(gold_path, width=512, height=512),
        "SEKMET app icon",
    )
    write_svg(
        "brand_master/sekmet_emblem_navy.svg",
        512,
        512,
        emblem_body(gold_path, width=512, height=512, fill=NAVY),
        "SEKMET navy emblem",
    )
    write_svg(
        "brand_master/sekmet_emblem_white.svg",
        512,
        512,
        emblem_body(gold_path, width=512, height=512, fill="#FFFFFF"),
        "SEKMET white emblem",
    )

    write_svg(
        "o3_frontend/sekmet_login_logo.svg",
        256,
        64,
        primary_lockup(gold_path, navy_path, width=256, height=64, padding=1),
        "SEKMET",
    )
    write_svg(
        "o3_frontend/sekmet_navbar_logo.svg",
        240,
        40,
        primary_lockup(
            gold_path,
            navy_path,
            width=240,
            height=40,
            gold_fill="#FFFFFF",
            word_fill="#FFFFFF",
            padding=2,
        ),
        "SEKMET",
    )
    write_svg(
        "keycloak/keycloak_header_logo.svg",
        250,
        50,
        primary_lockup(gold_path, navy_path, width=250, height=50, padding=1),
        "SEKMET",
    )
    write_svg(
        "pharmacy/sekmet_pharmacy_logo.svg",
        240,
        40,
        workspace_lockup(
            gold_path,
            navy_path,
            width=240,
            height=40,
            descriptor="PHARMACY",
        ),
        "SEKMET Pharmacy",
    )
    write_svg(
        "pharmacy/sekmet_pharmacy_icon.svg",
        64,
        64,
        pharmacy_icon(),
        "Pharmacy dispensing",
    )

    odoo_web_svg = write_svg(
        "brand_master/sekmet_financials_web.svg",
        180,
        50,
        workspace_lockup(
            gold_path,
            navy_path,
            width=180,
            height=50,
            descriptor="FINANCIALS",
        ),
        "SEKMET Financials",
    )
    odoo_print_svg = write_svg(
        "brand_master/sekmet_financials_print.svg",
        600,
        200,
        workspace_lockup(
            gold_path,
            navy_path,
            width=600,
            height=200,
            descriptor="FINANCIALS",
        ),
        "SEKMET Financials",
    )
    senaite_svg = write_svg(
        "brand_master/sekmet_laboratory.svg",
        240,
        50,
        workspace_lockup(
            gold_path,
            navy_path,
            width=240,
            height=50,
            descriptor="LABORATORY",
        ),
        "SEKMET Laboratory",
    )
    orthanc_svg = write_svg(
        "brand_master/sekmet_radiology_white.svg",
        200,
        50,
        workspace_lockup(
            gold_path,
            navy_path,
            width=200,
            height=50,
            descriptor="RADIOLOGY",
            reversed_art=True,
            descriptor_font_size=11,
        ),
        "SEKMET Radiology",
    )

    logo_512 = ASSETS / "favicons/logo-512.png"
    render_png(app_icon, logo_512, 512, 512)
    with Image.open(logo_512) as image:
        image.save(
            ASSETS / "favicons/favicon.ico",
            format="ICO",
            sizes=[(16, 16), (32, 32), (48, 48)],
        )

    render_png(odoo_web_svg, ASSETS / "odoo/sekmet_company_logo_web.png", 180, 50)
    render_png(
        odoo_print_svg,
        ASSETS / "odoo/sekmet_company_logo_print.png",
        600,
        200,
        dpi=300,
    )
    render_png(senaite_svg, ASSETS / "senaite/sekmet_senaite_logo.png", 240, 50)
    render_png(orthanc_svg, ASSETS / "orthanc/sekmet_orthanc_logo.png", 200, 50)

    encode_backdrop(
        ASSETS / "generated_concepts/sekmet_o3_login_backdrop_master.png",
        ASSETS / "o3_frontend/sekmet_login_backdrop.webp",
        target_bytes=250_000,
        webp=True,
    )
    encode_backdrop(
        ASSETS / "generated_concepts/sekmet_keycloak_backdrop_master.png",
        ASSETS / "keycloak/keycloak_backdrop.jpg",
        target_bytes=300_000,
        webp=False,
    )

    sync_consumer_assets()

    print("Generated all SEKMET production visual assets and consumer copies.")


if __name__ == "__main__":
    main()
