#!/usr/bin/env bash
set -ex

# This script is only meant to be run inside Docker during the build process.
# It builds one Orthanc component from the pinned in-tree sources per call.
# HIS-0032: SEKMET builds are source-closed and linux/amd64 only, so upstream's
# prebuilt-artifact download/upload paths and download-only targets are removed.

# example
# ./build-or-download.sh target=orthanc commitId=68e15471b408

# default arg values
target=unknown
commitId=xxx
extraArg1=
version=stable

for argument in "$@"
do
   key=$(echo $argument | cut -f1 -d=)

   key_length=${#key}
   value="${argument:$key_length+1}"

   export "$key"="$value"
done

echo "target             = $target"
echo "commitId           = $commitId"
echo "extraArg1          = $extraArg1"
echo "version            = $version"

# while debugging the script on your local machine, you might want to change these paths
# buildRootPath=/tmp/build
# sourcesRootPath=/tmp/sources
buildRootPath=/build
sourcesRootPath=/sources

ccacheCmakeArguments=()
if [[ -n "${CCACHE_DIR:-}" ]]; then
    command -v ccache >/dev/null 2>&1 || {
        echo "CCACHE_DIR is set but ccache is unavailable" >&2
        exit 1
    }
    mkdir -p "$CCACHE_DIR"
    export CCACHE_COMPILERCHECK=content
    export CCACHE_MAXSIZE="${CCACHE_MAXSIZE:-3G}"
    ccache --zero-stats
    trap 'ccache --show-stats' EXIT
    ccacheCmakeArguments=(
        -DCMAKE_C_COMPILER_LAUNCHER=ccache
        -DCMAKE_CXX_COMPILER_LAUNCHER=ccache
    )
fi

# rewrite pushd/popd such that they do not produce any output in bash functions (https://stackoverflow.com/questions/25288194/dont-display-pushd-popd-stack-across-several-bash-scripts-quiet-pushd-popd)
pushd () {
    command pushd "$@" > /dev/null
}

popd () {
    command popd "$@" > /dev/null
}


use_preinstalled_web_dependencies() { # $1 expected executable
    if [[ "${SRX_WEB_DEPENDENCIES_PREINSTALLED:-0}" != 1 ]]; then
        return 1
    fi

    if [[ ! -x "node_modules/.bin/$1" ]]; then
        echo "Preinstalled web dependency tree is missing node_modules/.bin/$1" >&2
        exit 1
    fi

    echo "Reusing lockfile-isolated web dependency tree for $target"
}

patch_version_name_on_unstable() { 
    # $1 needle (ex: "return mainline")
    # $2 file
    needle=$1
    file=$2
    replace=${3:-"return \"mainline-$commitId\""}

    if [[ $version == unstable ]]; then

        echo replacing "$needle" by "$replace" in "$file"
        sed -i "s/$needle/$replace/" $file

    fi
}

# Native plugins consume the one upstream SharedLibrary install tree. Stone
# WASM remains a separate Emscripten ABI and receives the pinned source path.
orthancFrameworkSource=/local-sources/orthanc/OrthancFramework
orthancFrameworkRoot=$orthancFrameworkSource/Sources
orthancFrameworkInstall=/opt/orthanc-framework
orthancFrameworkInclude=$orthancFrameworkInstall/include/orthanc-framework
orthancFrameworkLibrary=$orthancFrameworkInstall/lib

cmake_with_system_orthanc() {
    if [[ ! -f "$orthancFrameworkInclude/OrthancFramework.h" ||
          ! -e "$orthancFrameworkLibrary/libOrthancFramework.so" ]]; then
        echo "Installed Orthanc framework is unavailable at $orthancFrameworkInstall" >&2
        return 1
    fi

    cmake \
        "${ccacheCmakeArguments[@]}" \
        -DORTHANC_FRAMEWORK_SOURCE=system \
        -DORTHANC_FRAMEWORK_ROOT="$orthancFrameworkInclude" \
        -DORTHANC_FRAMEWORK_LIBDIR="$orthancFrameworkLibrary" \
        -DORTHANC_FRAMEWORK_USE_SHARED=ON \
        "$@"
}

if [[ $target == "orthanc-framework-native" ]]; then

    if [[ ! -f "$orthancFrameworkSource/SharedLibrary/CMakeLists.txt" ||
          ! -f "$orthancFrameworkRoot/OrthancException.h" ]]; then
        echo "Pinned Orthanc Framework producer source is incomplete" >&2
        exit 1
    fi

    cmake \
        "${ccacheCmakeArguments[@]}" \
        -S "$orthancFrameworkSource/SharedLibrary" \
        -B "$buildRootPath" \
        -G Ninja \
        -DALLOW_DOWNLOADS=ON \
        -DBUILD_SHARED_LIBRARY=ON \
        -DCMAKE_BUILD_TYPE=Release \
        -DORTHANC_INSTALL_PREFIX="$orthancFrameworkInstall" \
        -DUNIT_TESTS_WITH_HTTP_CONNEXIONS=OFF \
        -DUSE_GOOGLE_TEST_DEBIAN_PACKAGE=ON
    cmake --build "$buildRootPath" --parallel 6

    frameworkUnitTests="$buildRootPath/UnitTests-prefix/src/UnitTests-build/UnitTests"
    if [[ ! -x "$frameworkUnitTests" ]]; then
        echo "Orthanc Framework unit-test executable is missing" >&2
        exit 1
    fi
    LD_LIBRARY_PATH="$buildRootPath" "$frameworkUnitTests"
    cmake --install "$buildRootPath"

    frameworkBinary=$(find "$orthancFrameworkLibrary" -maxdepth 1 -type f -name 'libOrthancFramework.so.*' -print | sort | head -n 1)
    if [[ -z "$frameworkBinary" ]]; then
        echo "Installed Orthanc Framework shared library is missing" >&2
        exit 1
    fi

    frameworkSourceDigest=$(find "$orthancFrameworkSource" -type f -print0 | sort -z | xargs -0 sha256sum | sha256sum | cut -d' ' -f1)
    frameworkHeaderDigest=$(find "$orthancFrameworkInstall/include" -type f -print0 | sort -z | xargs -0 sha256sum | sha256sum | cut -d' ' -f1)
    frameworkBinaryDigest=$(sha256sum "$frameworkBinary" | cut -d' ' -f1)
    frameworkSoname=$(readelf -d "$frameworkBinary" | sed -n 's/.*SONAME.*\[\(.*\)\].*/\1/p')
    compilerVersion=$(c++ -dumpfullversion -dumpversion)
    cmakeVersion=$(cmake --version | awk 'NR == 1 { print $3 }')
    baseToolchainDigest=$({ cat /etc/os-release; cc --version; c++ --version; cmake --version; } | sha256sum | cut -d' ' -f1)

    cat > "$orthancFrameworkInstall/manifest.json" <<EOF
{
  "coreRevision": "$commitId",
  "frameworkSourceSha256": "$frameworkSourceDigest",
  "baseToolchainSha256": "$baseToolchainDigest",
  "compiler": "gcc-$compilerVersion",
  "cmake": "$cmakeVersion",
  "architecture": "$(dpkg --print-architecture)",
  "cmakeInputs": "Release shared system-plugin ABI; system DCMTK, OpenSSL, curl and CivetWeb",
  "soname": "$frameworkSoname",
  "librarySha256": "$frameworkBinaryDigest",
  "headersSha256": "$frameworkHeaderDigest",
  "unitTests": "passed"
}
EOF

elif [[ $target == "orthanc" ]]; then

    cp -a /local-sources/orthanc/. "$sourcesRootPath/"

    patch_version_name_on_unstable "result\[VERSION\] = ORTHANC_VERSION" $sourcesRootPath/OrthancServer/Sources/OrthancRestApi/OrthancRestSystem.cpp "result\[VERSION\] = \"mainline-$commitId\""
    pushd $buildRootPath

    # HIS-0032: the server links the same system DCMTK, OpenSSL, curl and
    # CivetWeb as libOrthancFramework and every plugin, so each Orthanc process
    # carries one DICOM/TLS/HTTP stack patched by the distribution.
    cmake "${ccacheCmakeArguments[@]}" -G Ninja -DALLOW_DOWNLOADS=ON -DCMAKE_BUILD_TYPE:STRING=Release -DSTANDALONE_BUILD=ON -DUSE_GOOGLE_TEST_DEBIAN_PACKAGE=ON -DBUILD_MODALITY_WORKLISTS=OFF -DBUILD_SERVE_FOLDERS=OFF -DBUILD_CONNECTIVITY_CHECKS=OFF -DBUILD_HOUSEKEEPER=OFF -DBUILD_DELAYED_DELETION=OFF -DBUILD_MULTITENANT_DICOM=OFF $sourcesRootPath/OrthancServer
    cmake --build "$buildRootPath" --parallel 6
    # Version.CivetwebCompression asserts a compile option of the bundled
    # CivetWeb; Debian's orthanc package skips it for the system library too.
    $buildRootPath/UnitTests --gtest_filter=-Version.CivetwebCompression

elif [[ $target == "orthanc-authorization" ]]; then

        cp -a /local-sources/orthanc-authorization/. "$sourcesRootPath/"

        patch_version_name_on_unstable "return ORTHANC_PLUGIN_VERSION" $sourcesRootPath/Plugin/Plugin.cpp

        pushd $buildRootPath
        cmake_with_system_orthanc -DALLOW_DOWNLOADS=ON -DCMAKE_BUILD_TYPE:STRING=Release -DUSE_SYSTEM_GOOGLE_TEST=ON -DUSE_SYSTEM_ORTHANC_SDK=OFF $sourcesRootPath
        cmake --build "$buildRootPath" --parallel 6
        $buildRootPath/UnitTests

elif [[ $target == "orthanc-worklists" ]]; then

    cp -a /local-sources/orthanc-worklists/. "$sourcesRootPath/"

    pushd "$buildRootPath"
    cmake_with_system_orthanc \
        -DALLOW_DOWNLOADS=OFF \
        -DCMAKE_BUILD_TYPE:STRING=Release \
        -DUSE_SYSTEM_ORTHANC_SDK=OFF \
        -DORTHANC_PLUGIN_VERSION=0.9.2 \
        "$sourcesRootPath"
    cmake --build "$buildRootPath" --parallel 6

elif [[ $target == "orthanc-gdcm" ]]; then

    cp -a /local-sources/orthanc-gdcm/. "$sourcesRootPath/"

    patch_version_name_on_unstable "return PLUGIN_VERSION" $sourcesRootPath/Plugin/Plugin.cpp

    pushd $buildRootPath
    cmake_with_system_orthanc -DALLOW_DOWNLOADS=ON -DCMAKE_BUILD_TYPE:STRING=Release -DUSE_SYSTEM_GDCM=ON -DUSE_SYSTEM_ORTHANC_SDK=OFF $sourcesRootPath
    
    cmake --build "$buildRootPath" --parallel 6

elif [[ $target == "orthanc-neuro" ]]; then

    cp -a /local-sources/orthanc-neuro/. "$sourcesRootPath/"

    patch_version_name_on_unstable "return ORTHANC_PLUGIN_VERSION" $sourcesRootPath/Sources/Plugin/Plugin.cpp

    pushd $buildRootPath
    cmake_with_system_orthanc -DALLOW_DOWNLOADS=ON -DCMAKE_BUILD_TYPE:STRING=Release -DUSE_SYSTEM_GOOGLE_TEST=ON -DUSE_SYSTEM_ORTHANC_SDK=OFF $sourcesRootPath
    cmake --build "$buildRootPath" --parallel 6

elif [[ $target == "orthanc-stl" ]]; then

    cp -a /local-sources/orthanc-stl/. "$sourcesRootPath/"

    patch_version_name_on_unstable "return ORTHANC_STL_VERSION" $sourcesRootPath/Sources/Plugin.cpp

    mkdir -p $sourcesRootPath/JavaScriptLibraries/dist-o3dv
    install -m 0644 /local-sources/stl-viewers/o3dv.min.js \
        $sourcesRootPath/JavaScriptLibraries/dist-o3dv/o3dv.min.js

    mkdir -p $sourcesRootPath/JavaScriptLibraries/dist-three
    cp -a /local-sources/stl-viewers/three/. \
        $sourcesRootPath/JavaScriptLibraries/dist-three/

    # HIS-0032: SEKMET never enables the STL plugin's Nexus/3DHOP viewers
    # ("EnableNexus" defaults to false and is not configured), so they are not
    # built; their three.js r114 and duplicated Nexus assets are not shipped.
    pushd $buildRootPath
    cmake_with_system_orthanc -DALLOW_DOWNLOADS=ON -DUSE_SYSTEM_VTK=OFF -DENABLE_NEXUS=OFF -DENABLE_3DHOP=OFF -DCMAKE_BUILD_TYPE:STRING=Release -DUSE_SYSTEM_ORTHANC_SDK=OFF $sourcesRootPath
    cmake --build "$buildRootPath" --parallel 6

elif [[ $target == "orthanc-explorer-2" ]]; then

    mkdir -p "$sourcesRootPath/orthanc-explorer-2"
    cp -a /local-sources/orthanc-explorer-2/. "$sourcesRootPath/orthanc-explorer-2/"

    patch_version_name_on_unstable "return ORTHANC_OE2_VERSION" $sourcesRootPath/orthanc-explorer-2/Plugin/Plugin.cpp

    pushd $sourcesRootPath/orthanc-explorer-2/WebApplication

    if ! use_preinstalled_web_dependencies vite; then
        npm ci --cache "${NPM_CONFIG_CACHE:-/tmp/npm-cache}" --prefer-offline
    fi
    npm run build

    pushd $buildRootPath
    cmake_with_system_orthanc -DALLOW_DOWNLOADS=ON -DCMAKE_BUILD_TYPE:STRING=Release -DUSE_SYSTEM_ORTHANC_SDK=OFF -DPLUGIN_VERSION=$extraArg1 $sourcesRootPath/orthanc-explorer-2/
    cmake --build "$buildRootPath" --parallel 6

elif [[ $target == "orthanc-volview" ]]; then

    pushd $sourcesRootPath
    cp -a /local-sources/orthanc-volview/. "$sourcesRootPath/"

    pushd /local-sources/volview
    if ! use_preinstalled_web_dependencies vite; then
        npm ci --cache "${NPM_CONFIG_CACHE:-/tmp/npm-cache}" --prefer-offline
    fi
    npm run build
    mkdir -p $sourcesRootPath/VolView/dist
    cp -a dist/. $sourcesRootPath/VolView/dist/

    pushd $buildRootPath
    cmake_with_system_orthanc -DALLOW_DOWNLOADS=ON -DCMAKE_BUILD_TYPE:STRING=Release -DUSE_SYSTEM_ORTHANC_SDK=OFF $sourcesRootPath
    cmake --build "$buildRootPath" --parallel 6

elif [[ $target == "orthanc-ohif" ]]; then

    pushd $sourcesRootPath
    cp -a /local-sources/orthanc-ohif/. "$sourcesRootPath/"

    patch_version_name_on_unstable "return ORTHANC_OHIF_VERSION" $sourcesRootPath/Sources/Plugin.cpp

    if [[ ! -f "$sourcesRootPath/OHIF/dist/index.html" ]]; then
        echo "Pinned OHIF distribution is missing" >&2
        exit 1
    fi

    pushd $buildRootPath
    cmake_with_system_orthanc -DALLOW_DOWNLOADS=ON -DCMAKE_BUILD_TYPE:STRING=Release -DUSE_SYSTEM_ORTHANC_SDK=OFF $sourcesRootPath
    cmake --build "$buildRootPath" --parallel 6

elif [[ $target == "orthanc-dicomweb" ]]; then

    cp -a /local-sources/orthanc-dicomweb/. "$sourcesRootPath/"

    patch_version_name_on_unstable "return ORTHANC_DICOM_WEB_VERSION" $sourcesRootPath/Plugin/Plugin.cpp

    pushd $buildRootPath
    cmake_with_system_orthanc -DALLOW_DOWNLOADS=ON -DCMAKE_BUILD_TYPE:STRING=Release -DUSE_SYSTEM_GOOGLE_TEST=ON -DUSE_SYSTEM_ORTHANC_SDK=OFF $sourcesRootPath
    cmake --build "$buildRootPath" --parallel 6
    $buildRootPath/UnitTests

elif [[ $target == "orthanc-wsi" ]]; then

    cp -a /local-sources/orthanc-wsi/. "$sourcesRootPath/"

    patch_version_name_on_unstable "return ORTHANC_WSI_VERSION" $sourcesRootPath/ViewerPlugin/Plugin.cpp

    pushd $buildRootPath
    cmake_with_system_orthanc -DALLOW_DOWNLOADS=ON -DCMAKE_BUILD_TYPE:STRING=Release -DUSE_SYSTEM_ORTHANC_SDK=OFF $sourcesRootPath/ViewerPlugin
    cmake --build "$buildRootPath" --parallel 6

    mkdir -p /build-wsi-tools
    pushd /build-wsi-tools
    cmake_with_system_orthanc -DALLOW_DOWNLOADS=ON -DCMAKE_BUILD_TYPE:STRING=Release $sourcesRootPath/Applications
    cmake --build /build-wsi-tools --parallel 6 --target OrthancWSIDicomizer OrthancWSIDicomToTiff
    cp OrthancWSIDicomizer OrthancWSIDicomToTiff /downloads/

elif [[ $target == "orthanc-stone-so" ]]; then

    cp -a /local-sources/orthanc-stone/. "$sourcesRootPath/"

    # StoneViewer is quite often on a non stable branch -> if its version is "mainline", always append the commit id
    if grep -q "set(STONE_WEB_VIEWER_VERSION \"mainline\")" "$sourcesRootPath/Applications/StoneWebViewer/Version.cmake"; then

        patch_version_name_on_unstable "return PLUGIN_VERSION" $sourcesRootPath/Applications/StoneWebViewer/Plugin/Plugin.cpp

        needle="return PLUGIN_VERSION"
        file=$sourcesRootPath/Applications/StoneWebViewer/Plugin/Plugin.cpp
        replace="return \"mainline-$commitId\""

        echo replacing "$needle" by "$replace" in "$file"
        sed -i "s/$needle/$replace/" $file
    fi

    pushd $buildRootPath
    cmake_with_system_orthanc -DALLOW_DOWNLOADS=ON -DCMAKE_BUILD_TYPE:STRING=Release -DUSE_SYSTEM_ORTHANC_SDK=OFF -DORTHANC_STONE_BINARIES=/downloads/wasm-binaries/StoneWebViewer $sourcesRootPath/Applications/StoneWebViewer/Plugin/
    cmake --build "$buildRootPath" --parallel 6

fi
