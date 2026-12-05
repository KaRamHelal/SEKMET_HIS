#!/usr/bin/env python3
"""Bind Stone WASM to the repository's one pinned Orthanc framework."""

from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
DOCKERFILE = ROOT / "imaging/orthanc-builder/docker/orthanc/Dockerfile"
BUILDER = ROOT / "imaging/orthanc-builder/docker/orthanc/build-or-download.sh"
STONE = (
    ROOT
    / "imaging/orthanc-stone-web-viewer/Applications/StoneWebViewer/WebAssembly/docker-internal.sh"
)
CAIRO_CMAKE = (
    ROOT
    / "imaging/orthanc-stone-web-viewer/OrthancStone/Resources/CMake/CairoConfiguration.cmake"
)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(f"ORTHANC_STONE_FRAMEWORK_CONTRACT=FAIL {message}")


dockerfile = DOCKERFILE.read_text(encoding="utf-8")
builder = BUILDER.read_text(encoding="utf-8")
stone = STONE.read_text(encoding="utf-8")
cairo_cmake = CAIRO_CMAKE.read_text(encoding="utf-8")

wasm_stage = dockerfile.index("FROM orthancwasmbuilder AS wasm-builder-base\n")
wasm_core_copy = (
    "COPY --from=orthanccore OrthancFramework "
    "/local-sources/orthanc/OrthancFramework"
)
require(
    wasm_core_copy in dockerfile[wasm_stage:],
    "WASM stage must receive only the pinned OrthancFramework subtree",
)
core_copy = dockerfile.index(
    wasm_core_copy,
    wasm_stage,
)
stone_copy = dockerfile.index(
    "COPY --from=orthancstone . /local-sources/orthanc-stone", wasm_stage
)
require(core_copy < stone_copy, "WASM stage must receive the pinned core source")
require(
    "COPY --from=orthanc . /local-sources/orthanc" not in dockerfile,
    "WASM stage must not resolve an undeclared external orthanc image",
)

wasm_build = dockerfile.split("FROM wasm-builder-base AS build-wasm-stone-viewer\n", 1)[1].split(
    "\nFROM ", 1
)[0]
stone_branch = wasm_build.index("STONE_BRANCH=$ORTHANC_STONE_VIEWER_COMMIT_ID")
framework_source = wasm_build.rfind("ORTHANC_FRAMEWORK_SOURCE=path", 0, stone_branch)
framework_root = wasm_build.rfind(
    "ORTHANC_FRAMEWORK_ROOT=/local-sources/orthanc/OrthancFramework/Sources", 0, stone_branch
)
require(framework_source >= 0, "Stone build must select the canonical path source")
require(framework_root >= 0, "Stone build must pass the canonical framework root")

require(
    '"-DORTHANC_FRAMEWORK_SOURCE=${ORTHANC_FRAMEWORK_SOURCE}"' in stone,
    "Stone helper must forward the existing CMake source contract",
)
require(
    '"-DORTHANC_FRAMEWORK_ROOT=${ORTHANC_FRAMEWORK_ROOT}"' in stone,
    "Stone helper must forward the existing CMake root contract",
)
require(
    '"${orthanc_framework_arguments[@]}"' in stone,
    "Stone CMake invocation must consume the forwarded contract",
)
require("ninja -j2 install" not in stone, "Stone WASM remains limited to two jobs")
require("ninja -j6 install" in stone, "Stone WASM must use the Director-selected six jobs")
require(
    'export EM_CACHE="${EM_CACHE:-/tmp/emscripten-cache}"' in stone,
    "Stone WASM must honor the persistent Emscripten cache mount",
)
require(
    "srx-his-orthanc-stone-wasm-cmake-config-v1" in dockerfile
    and "target=/build-cache/cmake-config,sharing=locked" in dockerfile
    and "CMAKE_CONFIG_CACHE=/build-cache/cmake-config" in dockerfile,
    "Stone WASM must receive its isolated persistent CMake configuration cache",
)
for marker in (
    "stone_cmake_fingerprint",
    'find /tmp/source-writeable -type f',
    'find "${ORTHANC_FRAMEWORK_ROOT}/.." -type f',
    'find "${EMSDK}/upstream/emscripten/cmake/Modules" -type f',
    "STONE_CMAKE_CONFIG_CACHE=HIT",
    "STONE_CMAKE_CONFIG_CACHE=MISS",
    'cp CMakeCache.txt "${stone_cmake_cache_file}.tmp"',
):
    require(marker in stone, f"Stone CMake configuration cache is missing: {marker}")
require(
    "-DCMAKE_C_COMPILER_LAUNCHER=ccache" in stone
    and "-DCMAKE_CXX_COMPILER_LAUNCHER=ccache" in stone,
    "Stone WASM must compile through ccache",
)
require(
    "srx-his-orthanc-stone-wasm-build-v1" not in dockerfile
    and "target=/tmp/build,sharing=locked" not in dockerfile
    and "mkdir -p /tmp/build" in stone,
    "Stone WASM must recreate its mutable configured Ninja build tree for each source snapshot",
)
require("apt-get install mercurial" not in dockerfile, "Mercurial fallback is prohibited")
require(
    "HAVE_C11_ATOMIC_PRIMITIVES=1" in cairo_cmake
    and "HAVE_GCC_LEGACY_ATOMICS" not in cairo_cmake,
    "Stone WASM must use Cairo 1.18's C11 atomic backend when mutexes are disabled",
)
stone_native_start = builder.index('elif [[ $target == "orthanc-stone-so" ]]')
stone_native_end = builder.find("elif [[", stone_native_start + 1)
if stone_native_end < 0:
    stone_native_end = len(builder)
stone_native = builder[stone_native_start:stone_native_end]
require(
    "-DUSE_SYSTEM_GOOGLE_TEST=ON" not in stone_native,
    "Stone native plugin must not pass an unused GoogleTest selection",
)
require(
    "RUN apt purge" not in dockerfile,
    "Orthanc runtime cleanup must use apt-get's stable scripting interface",
)
print("ORTHANC_STONE_FRAMEWORK_CONTRACT=PASS")
