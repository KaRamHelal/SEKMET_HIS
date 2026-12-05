#!/usr/bin/env python3
"""Bind verified Emscripten downloads to the Orthanc WASM builder."""

from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
DOCKERFILE = ROOT / "imaging/orthanc-wasm-builder/wasm-builder/Dockerfile"


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(f"ORTHANC_WASM_DOWNLOAD_CONTRACT=FAIL {message}")


text = DOCKERFILE.read_text(encoding="utf-8")
dependencies = text.split("COPY --from=emsdk", 1)[0]

install = 'EMSDK_KEEP_DOWNLOADS=1 bash /root/download-emscripten.sh "6.0.10"'
node_check = 'echo "$node_sha  /opt/emsdk/downloads/$node_archive" | sha256sum -c -'
wasm_archive = "666337b525e673e769121856d175f6f52b8ead64-wasm-binaries.tar.xz"
wasm_check = (
    'echo "$EMSDK_WASM_SHA  /opt/emsdk/downloads/'
    + wasm_archive
    + '" | sha256sum -c -'
)
cleanup = (
    'rm -f "/opt/emsdk/downloads/$node_archive" '
    f'"/opt/emsdk/downloads/{wasm_archive}"'
)

for needle, label in (
    (install, "install must retain archives through verification"),
    (node_check, "Node archive checksum is required"),
    (wasm_check, "WASM archive checksum is required"),
    (cleanup, "verified archives must be removed explicitly"),
):
    require(needle in text, label)

positions = [text.index(value) for value in (install, node_check, wasm_check, cleanup)]
require(positions == sorted(positions), "install, checks and cleanup are out of order")
require(text.count("EMSDK_KEEP_DOWNLOADS=1") == 1, "download retention must have one owner")
require(
    "srx-his-orthanc-emsdk-downloads-v1" in text
    and "target=/build-cache/emsdk-downloads,sharing=locked" in text
    and "cp -a /build-cache/emsdk-downloads/. /opt/emsdk/downloads/" in text
    and "/build-cache/emsdk-downloads/$node_archive.tmp" in text,
    "verified Emscripten archives are not persistently staged outside the image",
)
require("sha256sum -c -" in text, "checksum verification cannot be suppressed")
require("MAINTAINER " not in text, "deprecated MAINTAINER instruction is prohibited")
require(
    'org.opencontainers.image.authors="Sebastien Jodogne <s.jodogne@gmail.com>"'
    in text,
    "upstream author attribution must be retained as OCI metadata",
)
require(
    "id=srx-his-orthanc-wasm-apt-archives-v1,target=/var/cache/apt,sharing=locked"
    in dependencies,
    "canceled WASM builds discard downloaded apt package archives",
)
require(
    "id=srx-his-orthanc-wasm-apt-lists-v1,target=/var/lib/apt/lists,sharing=locked"
    in dependencies,
    "canceled WASM builds discard downloaded apt indexes",
)
require(
    "rm -f /etc/apt/apt.conf.d/docker-clean" in dependencies
    and "apt-get clean" not in dependencies
    and "rm -rf /var/lib/apt/lists" not in dependencies,
    "WASM dependency bootstrap deletes its locked apt cache mounts",
)

print("ORTHANC_WASM_DOWNLOAD_CONTRACT=PASS")
