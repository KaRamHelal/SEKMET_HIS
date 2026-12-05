#!/bin/bash

# Stone of Orthanc
# Copyright (C) 2012-2016 Sebastien Jodogne, Medical Physics
# Department, University Hospital of Liege, Belgium
# Copyright (C) 2017-2023 Osimis S.A., Belgium
# Copyright (C) 2021-2026 Sebastien Jodogne, ICTEAM UCLouvain, Belgium
#
# This program is free software: you can redistribute it and/or
# modify it under the terms of the GNU Affero General Public License
# as published by the Free Software Foundation, either version 3 of
# the License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
# Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program. If not, see <http://www.gnu.org/licenses/>.


set -ex

source /opt/emsdk/emsdk_env.sh

# Use the BuildKit-owned persistent cache when supplied while preserving the
# upstream temporary fallback for direct invocations.
export EM_CACHE="${EM_CACHE:-/tmp/emscripten-cache}"

# Make a copy of the read-only folder containing the source code into
# a writeable folder, because of "DownloadPackage.cmake" that writes
# to the "ThirdPartyDownloads" folder next to the "CMakeLists.txt"
mkdir -p /tmp/source-writeable
cp -a /source/. /tmp/source-writeable/

cd /tmp/source-writeable

mkdir -p /tmp/build
cd /tmp/build

# Retain only CMake's feature-detection results, never the configured build
# tree or the extracted and patched third-party sources. The content-derived
# key changes with every CMake input or toolchain change, while ordinary C/C++
# source edits can reuse the expensive Emscripten/DCMTK probes safely.
stone_cmake_fingerprint() {
  {
    printf '%s\n' "build_type=$1"
    printf '%s\n' \
      "CC=${CC:-}" \
      "CXX=${CXX:-}" \
      "CFLAGS=${CFLAGS:-}" \
      "CXXFLAGS=${CXXFLAGS:-}" \
      "LDFLAGS=${LDFLAGS:-}"
    cmake --version
    ninja --version
    emcc --version
    {
      find /tmp/source-writeable -type f \
        \( -name CMakeLists.txt -o -name '*.cmake' \) -print0
      if [ -n "${ORTHANC_FRAMEWORK_ROOT:-}" ]; then
        find "${ORTHANC_FRAMEWORK_ROOT}/.." -type f \
          \( -name CMakeLists.txt -o -name '*.cmake' \) -print0
      fi
      find "${EMSDK}/upstream/emscripten/cmake/Modules" -type f \
        -name '*.cmake' -print0
    } | sort -z | while IFS= read -r -d '' source_file; do
      sha256sum "${source_file}"
    done
  } | sha256sum | cut -d ' ' -f 1
}

stone_cmake_cache_file=
if [ -n "${CMAKE_CONFIG_CACHE:-}" ]; then
  stone_cmake_cache_key="$(stone_cmake_fingerprint "$1")"
  stone_cmake_cache_dir="${CMAKE_CONFIG_CACHE}/${stone_cmake_cache_key}"
  stone_cmake_cache_file="${stone_cmake_cache_dir}/CMakeCache.txt"
  mkdir -p "${stone_cmake_cache_dir}"

  if [ -s "${stone_cmake_cache_file}" ]; then
    cp "${stone_cmake_cache_file}" CMakeCache.txt
    echo "STONE_CMAKE_CONFIG_CACHE=HIT key=${stone_cmake_cache_key}"
  else
    echo "STONE_CMAKE_CONFIG_CACHE=MISS key=${stone_cmake_cache_key}"
  fi
fi

orthanc_framework_arguments=()
if [ -n "${ORTHANC_FRAMEWORK_SOURCE:-}" ]; then
  orthanc_framework_arguments+=("-DORTHANC_FRAMEWORK_SOURCE=${ORTHANC_FRAMEWORK_SOURCE}")
fi

compiler_launcher_arguments=()
if command -v ccache >/dev/null 2>&1; then
  compiler_launcher_arguments+=(
    "-DCMAKE_C_COMPILER_LAUNCHER=ccache"
    "-DCMAKE_CXX_COMPILER_LAUNCHER=ccache"
  )
fi
if [ -n "${ORTHANC_FRAMEWORK_ROOT:-}" ]; then
  orthanc_framework_arguments+=("-DORTHANC_FRAMEWORK_ROOT=${ORTHANC_FRAMEWORK_ROOT}")
fi

cmake /tmp/source-writeable/Applications/StoneWebViewer/WebAssembly \
      -DCMAKE_BUILD_TYPE=$1 \
      -DORTHANC_STONE_INSTALL_PREFIX=/target/StoneWebViewer \
      -DCMAKE_TOOLCHAIN_FILE=${EMSDK}/upstream/emscripten/cmake/Modules/Platform/Emscripten.cmake \
      -DSTATIC_BUILD=ON \
      -DDCMTK_STATIC_VERSION=3.6.9 \
      -DLIBCLANG=/usr/lib/llvm-19/lib/libclang-19.so.1 \
      "${orthanc_framework_arguments[@]}" \
      "${compiler_launcher_arguments[@]}" \
      -G Ninja

if [ -n "${stone_cmake_cache_file}" ]; then
  cp CMakeCache.txt "${stone_cmake_cache_file}.tmp"
  mv "${stone_cmake_cache_file}.tmp" "${stone_cmake_cache_file}"
fi

ninja -j6 install
