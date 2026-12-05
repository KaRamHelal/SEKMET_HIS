FROM orthancbuilderbase AS orthanc-builder-base

ARG STABLE_OR_UNSTABLE=stable

# Browser-facing plugins alone inherit Node and corepack (pnpm for OHIF).
# Building this stage in parallel with the native framework keeps the general
# C++ base small and prevents web-toolchain changes from invalidating non-web
# plugins. HIS-0032: one Node 24 LTS for every web source.
FROM node:24.21.0-trixie-slim@sha256:8ec5d7557396cfe32d21c3f9c13072355ceab22b584578ca4bb28af31120cffe AS orthanc-node-toolchain

FROM orthanc-builder-base AS orthanc-web-builder-base
COPY --from=orthanc-node-toolchain /usr/local/bin/node /usr/local/bin/node
COPY --from=orthanc-node-toolchain /usr/local/lib/node_modules/ /usr/local/lib/node_modules/
ENV COREPACK_HOME=/opt/corepack
RUN ln -sfn ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm && \
    ln -sfn ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx && \
    ln -sfn ../lib/node_modules/corepack/dist/corepack.js /usr/local/bin/corepack && \
    corepack enable && \
    node --version && \
    npm --version


# The server's upstream Protocol Buffers boundary needs the host protoc code
# generator and system development library. Keep both out of the shared
# framework/plugin toolchain so a server bootstrap dependency change does not
# invalidate every native plugin stage.
FROM orthanc-builder-base AS orthanc-server-builder-base
RUN DEBIAN_FRONTEND=noninteractive apt-get --assume-yes update && \
    DEBIAN_FRONTEND=noninteractive apt-get --assume-yes install --no-install-recommends \
      libprotobuf-dev \
      protobuf-compiler && \
    apt-get --assume-yes clean && \
    rm --recursive --force /var/lib/apt/lists/*


FROM orthanc-server-builder-base AS build-orthanc
COPY --from=orthanccore . /local-sources/orthanc

ARG ORTHANC_COMMIT_ID
RUN --mount=type=cache,id=srx-his-orthanc-server-native-ccache-v1,target=/build-cache/ccache,sharing=locked \
    --mount=type=cache,id=srx-his-orthanc-server-third-party-downloads-v1,target=/sources/OrthancServer/ThirdPartyDownloads,sharing=locked \
    CCACHE_DIR=/build-cache/ccache \
    /scripts/build-or-download.sh version=$STABLE_OR_UNSTABLE target=orthanc commitId=$ORTHANC_COMMIT_ID


FROM orthanc-builder-base AS build-orthanc-framework-native
COPY --from=orthanccore OrthancFramework /local-sources/orthanc/OrthancFramework

ARG ORTHANC_COMMIT_ID
RUN --mount=type=cache,id=srx-his-orthanc-framework-native-ccache-v1,target=/build-cache/ccache,sharing=locked \
    --mount=type=cache,id=srx-his-orthanc-framework-third-party-downloads-v1,target=/local-sources/orthanc/OrthancFramework/SharedLibrary/ThirdPartyDownloads,sharing=locked \
    CCACHE_DIR=/build-cache/ccache \
    /scripts/build-or-download.sh version=$STABLE_OR_UNSTABLE target=orthanc-framework-native commitId=$ORTHANC_COMMIT_ID


FROM orthanc-builder-base AS orthanc-plugin-builder-base
COPY --from=build-orthanc-framework-native /opt/orthanc-framework /opt/orthanc-framework

FROM orthanc-web-builder-base AS orthanc-web-plugin-builder-base
COPY --from=build-orthanc-framework-native /opt/orthanc-framework /opt/orthanc-framework

FROM orthancwasmbuilder AS wasm-builder-base
COPY --from=orthanccore OrthancFramework /local-sources/orthanc/OrthancFramework
COPY --from=orthancstone . /local-sources/orthanc-stone

ARG STABLE_OR_UNSTABLE=stable


FROM orthancrunnerbase AS orthanc-runner-base
# never add secrets in this image !!!!


########################## Orthanc GDCM

FROM orthanc-plugin-builder-base AS build-gdcm
COPY --from=orthancgdcm . /local-sources/orthanc-gdcm

ARG ORTHANC_GDCM_COMMIT_ID
RUN --mount=type=cache,id=srx-his-orthanc-gdcm-native-ccache-v1,target=/build-cache/ccache,sharing=locked \
    --mount=type=cache,id=srx-his-orthanc-gdcm-third-party-downloads-v1,target=/sources/ThirdPartyDownloads,sharing=locked \
    CCACHE_DIR=/build-cache/ccache \
    /scripts/build-or-download.sh version=$STABLE_OR_UNSTABLE target=orthanc-gdcm commitId=$ORTHANC_GDCM_COMMIT_ID

########################## Orthanc Dicomweb

FROM orthanc-plugin-builder-base AS build-plugin-dicomweb
COPY --from=orthancdicomweb . /local-sources/orthanc-dicomweb

ARG ORTHANC_DW_COMMIT_ID
RUN --mount=type=cache,id=srx-his-orthanc-dicomweb-native-ccache-v1,target=/build-cache/ccache,sharing=locked \
    --mount=type=cache,id=srx-his-orthanc-dicomweb-third-party-downloads-v1,target=/sources/ThirdPartyDownloads,sharing=locked \
    CCACHE_DIR=/build-cache/ccache \
    /scripts/build-or-download.sh version=$STABLE_OR_UNSTABLE target=orthanc-dicomweb commitId=$ORTHANC_DW_COMMIT_ID

########################## Orthanc Worklists

FROM orthanc-plugin-builder-base AS build-plugin-worklists
COPY --from=orthancworklists . /local-sources/orthanc-worklists

ARG ORTHANC_WORKLISTS_COMMIT_ID
RUN --mount=type=cache,id=srx-his-orthanc-worklists-native-ccache-v1,target=/build-cache/ccache,sharing=locked \
    CCACHE_DIR=/build-cache/ccache \
    /scripts/build-or-download.sh version=$STABLE_OR_UNSTABLE target=orthanc-worklists commitId=$ORTHANC_WORKLISTS_COMMIT_ID

########################## Orthanc WSI

FROM orthanc-plugin-builder-base AS build-plugin-wsi
COPY --from=orthancwsi . /local-sources/orthanc-wsi

ARG ORTHANC_WSI_COMMIT_ID
RUN --mount=type=cache,id=srx-his-orthanc-wsi-native-ccache-v1,target=/build-cache/ccache,sharing=locked \
    --mount=type=cache,id=srx-his-orthanc-wsi-viewer-third-party-downloads-v1,target=/sources/ViewerPlugin/ThirdPartyDownloads,sharing=locked \
    --mount=type=cache,id=srx-his-orthanc-wsi-tools-third-party-downloads-v1,target=/sources/Applications/ThirdPartyDownloads,sharing=locked \
    mkdir -p /downloads \
    && CCACHE_DIR=/build-cache/ccache \
       /scripts/build-or-download.sh version=$STABLE_OR_UNSTABLE target=orthanc-wsi commitId=$ORTHANC_WSI_COMMIT_ID

########################## Orthanc authorization

FROM orthanc-plugin-builder-base AS build-plugin-auth
COPY --from=orthancauthorization . /local-sources/orthanc-authorization

ARG ORTHANC_POLICY_PLUGIN_REVISION
RUN --mount=type=cache,id=srx-his-orthanc-authorization-native-ccache-v1,target=/build-cache/ccache,sharing=locked \
    --mount=type=cache,id=srx-his-orthanc-authorization-third-party-downloads-v1,target=/sources/ThirdPartyDownloads,sharing=locked \
    CCACHE_DIR=/build-cache/ccache \
    /scripts/build-or-download.sh version=$STABLE_OR_UNSTABLE target=orthanc-authorization commitId=$ORTHANC_POLICY_PLUGIN_REVISION

########################## Orthanc Neuro

FROM orthanc-plugin-builder-base AS build-plugin-neuro
COPY --from=orthancneuro . /local-sources/orthanc-neuro

ARG ORTHANC_NEURO_COMMIT_ID
RUN --mount=type=cache,id=srx-his-orthanc-neuro-native-ccache-v1,target=/build-cache/ccache,sharing=locked \
    --mount=type=cache,id=srx-his-orthanc-neuro-third-party-downloads-v1,target=/sources/ThirdPartyDownloads,sharing=locked \
    CCACHE_DIR=/build-cache/ccache \
    /scripts/build-or-download.sh version=$STABLE_OR_UNSTABLE target=orthanc-neuro commitId=$ORTHANC_NEURO_COMMIT_ID

########################## Orthanc STL

FROM orthanc-web-builder-base AS build-stl-o3dv-dependencies
COPY --from=online3dviewer package.json package-lock.json /dependency-src/
# The release path runs create_dist, not the separately-invoked upstream
# icon-font generator. Keep its exact locked packages available without
# compiling the unused ttf2woff2 native helper; esbuild is the one locked
# dependency whose install script the release build requires.
RUN --mount=type=cache,id=srx-his-npm-content-v1,target=/build-cache/npm,sharing=shared \
    cd /dependency-src && \
    npm ci --ignore-scripts --cache /build-cache/npm --prefer-offline && \
    npm rebuild esbuild

FROM build-stl-o3dv-dependencies AS build-stl-o3dv-dist
COPY --from=online3dviewer . /viewer-src
RUN cd /viewer-src && \
    ln --symbolic /dependency-src/node_modules node_modules && \
    npm run create_dist && \
    install --directory /stl-viewer-dist && \
    install --mode=0644 build/engine/o3dv.min.js /stl-viewer-dist/o3dv.min.js

FROM orthanc-web-builder-base AS build-stl-three-dependencies
COPY --from=threejs package.json package-lock.json /dependency-src/
RUN --mount=type=cache,id=srx-his-npm-content-v1,target=/build-cache/npm,sharing=shared \
    cd /dependency-src && \
    npm ci --cache /build-cache/npm --prefer-offline

FROM build-stl-three-dependencies AS build-stl-three-dist
COPY --from=threejs . /viewer-src
RUN cd /viewer-src && \
    ln --symbolic /dependency-src/node_modules node_modules && \
    npm run build && \
    install --directory /stl-viewer-dist && \
    install --mode=0644 build/three.module.js /stl-viewer-dist/three.module.js && \
    install --mode=0644 build/three.core.js /stl-viewer-dist/three.core.js && \
    install --mode=0644 examples/jsm/controls/OrbitControls.js /stl-viewer-dist/OrbitControls.js && \
    install --mode=0644 examples/jsm/loaders/STLLoader.js /stl-viewer-dist/STLLoader.js

FROM orthanc-plugin-builder-base AS build-plugin-stl
COPY --from=build-stl-o3dv-dist /stl-viewer-dist/o3dv.min.js /local-sources/stl-viewers/o3dv.min.js
COPY --from=build-stl-three-dist /stl-viewer-dist/ /local-sources/stl-viewers/three/
COPY --from=orthancstl . /local-sources/orthanc-stl

ARG ORTHANC_STL_COMMIT_ID
RUN --mount=type=cache,id=srx-his-orthanc-stl-native-ccache-v1,target=/build-cache/ccache,sharing=locked \
    --mount=type=cache,id=srx-his-orthanc-stl-third-party-downloads-v1,target=/sources/ThirdPartyDownloads,sharing=locked \
    CCACHE_DIR=/build-cache/ccache \
    /scripts/build-or-download.sh version=$STABLE_OR_UNSTABLE target=orthanc-stl commitId=$ORTHANC_STL_COMMIT_ID

########################## Stone Web Viewer

FROM wasm-builder-base AS build-wasm-stone-viewer

# HIS-0032 S1: run Stone's own WebAssembly build script directly, so edits to
# build-or-download.sh no longer invalidate this Emscripten build.
ARG ORTHANC_STONE_VIEWER_COMMIT_ID
RUN --mount=type=cache,id=srx-his-orthanc-stone-wasm-ccache-v1,target=/build-cache/ccache,sharing=locked \
    --mount=type=cache,id=srx-his-orthanc-stone-wasm-emscripten-v1,target=/build-cache/emscripten,sharing=locked \
    --mount=type=cache,id=srx-his-orthanc-stone-wasm-cmake-config-v1,target=/build-cache/cmake-config,sharing=locked \
    --mount=type=cache,id=srx-his-orthanc-stone-wasm-third-party-downloads-v1,target=/source/Applications/StoneWebViewer/WebAssembly/ThirdPartyDownloads,sharing=locked \
    cp -a /local-sources/orthanc-stone/. /source/ && \
    cd /source/Applications/StoneWebViewer/WebAssembly && \
    CCACHE_DIR=/build-cache/ccache \
    CMAKE_CONFIG_CACHE=/build-cache/cmake-config \
    EM_CACHE=/build-cache/emscripten \
    ORTHANC_FRAMEWORK_SOURCE=path \
    ORTHANC_FRAMEWORK_ROOT=/local-sources/orthanc/OrthancFramework/Sources \
    STONE_BRANCH=$ORTHANC_STONE_VIEWER_COMMIT_ID \
    bash ./docker-internal.sh Release


FROM orthanc-plugin-builder-base AS build-stone-viewer
COPY --from=orthancstone . /local-sources/orthanc-stone

ARG ORTHANC_STONE_VIEWER_COMMIT_ID

COPY --from=build-wasm-stone-viewer /target/StoneWebViewer/ /downloads/wasm-binaries/StoneWebViewer

RUN --mount=type=cache,id=srx-his-orthanc-stone-native-ccache-v1,target=/build-cache/ccache,sharing=locked \
    --mount=type=cache,id=srx-his-orthanc-stone-native-third-party-downloads-v1,target=/sources/Applications/StoneWebViewer/Plugin/ThirdPartyDownloads,sharing=locked \
    CCACHE_DIR=/build-cache/ccache \
    /scripts/build-or-download.sh version=$STABLE_OR_UNSTABLE target=orthanc-stone-so commitId=$ORTHANC_STONE_VIEWER_COMMIT_ID


########################## Orthanc Explorer 2

FROM orthanc-web-builder-base AS build-oe2-dependencies
COPY --from=orthancexplorer2 WebApplication/package.json WebApplication/package-lock.json /dependency-src/
RUN --mount=type=cache,id=srx-his-npm-content-v1,target=/build-cache/npm,sharing=shared \
    cd /dependency-src && \
    npm ci --cache /build-cache/npm --prefer-offline

FROM orthanc-web-plugin-builder-base AS build-oe2
COPY --from=build-oe2-dependencies /dependency-src/node_modules /local-sources/orthanc-explorer-2/WebApplication/node_modules
COPY --from=orthancexplorer2 . /local-sources/orthanc-explorer-2

ARG ORTHANC_OE2_COMMIT_ID
ARG ORTHANC_OE2_VERSION
RUN --mount=type=cache,id=srx-his-orthanc-explorer2-native-ccache-v1,target=/build-cache/ccache,sharing=locked \
    --mount=type=cache,id=srx-his-orthanc-explorer2-third-party-downloads-v1,target=/sources/orthanc-explorer-2/ThirdPartyDownloads,sharing=locked \
    --mount=type=cache,id=srx-his-npm-content-v1,target=/build-cache/npm,sharing=shared \
    CCACHE_DIR=/build-cache/ccache \
    NPM_CONFIG_CACHE=/build-cache/npm \
    SRX_WEB_DEPENDENCIES_PREINSTALLED=1 \
    /scripts/build-or-download.sh version=$STABLE_OR_UNSTABLE target=orthanc-explorer-2 commitId=$ORTHANC_OE2_COMMIT_ID extraArg1=$ORTHANC_OE2_VERSION

########################## Kitware's VolView for Orthanc

FROM orthanc-web-builder-base AS build-volview-dependencies
COPY --from=volview package.json package-lock.json /dependency-src/
RUN --mount=type=cache,id=srx-his-npm-content-v1,target=/build-cache/npm,sharing=shared \
    cd /dependency-src && \
    npm ci --cache /build-cache/npm --prefer-offline

FROM orthanc-web-plugin-builder-base AS build-plugin-volview
COPY --from=orthancvolview . /local-sources/orthanc-volview
COPY --from=build-volview-dependencies /dependency-src/node_modules /local-sources/volview/node_modules
COPY --from=volview . /local-sources/volview

ARG ORTHANC_VOLVIEW_COMMIT_ID
RUN --mount=type=cache,id=srx-his-orthanc-volview-native-ccache-v1,target=/build-cache/ccache,sharing=locked \
    --mount=type=cache,id=srx-his-orthanc-volview-third-party-downloads-v1,target=/sources/ThirdPartyDownloads,sharing=locked \
    --mount=type=cache,id=srx-his-npm-content-v1,target=/build-cache/npm,sharing=shared \
    CCACHE_DIR=/build-cache/ccache NPM_CONFIG_CACHE=/build-cache/npm SRX_WEB_DEPENDENCIES_PREINSTALLED=1 /scripts/build-or-download.sh version=$STABLE_OR_UNSTABLE target=orthanc-volview commitId=$ORTHANC_VOLVIEW_COMMIT_ID


########################## OHIF for Orthanc

# OHIF 3.13 builds with pnpm (its packageManager) and rsbuild, as in Orthanc's
# own OHIF-3.13.0 recipe (orthanc-ohif Resources/CreateOHIFDist); unlike
# upstream the lockfile stays frozen so the build never rewrites its inputs.
FROM orthanc-web-builder-base AS build-ohif-dist
COPY --from=ohifviewers . /viewer-src
WORKDIR /viewer-src
RUN --mount=type=cache,id=srx-his-npm-content-v1,target=/root/.npm,sharing=shared \
    --mount=type=cache,id=srx-his-pnpm-store-v1,target=/root/.local/share/pnpm/store,sharing=shared \
    corepack prepare pnpm@11.5.2 --activate && \
    pnpm install --frozen-lockfile && \
    APP_CONFIG=config/default.js QUICK_BUILD=true PUBLIC_URL=./ pnpm run show:config && \
    APP_CONFIG=config/default.js QUICK_BUILD=true PUBLIC_URL=./ pnpm run build && \
    sed -i "s|var worker = new Worker(workerUrl|var worker = new Worker(new URL(window.location.protocol + '//' + window.location.host + window.location.pathname.replace('microscopy', 'dicom-microscopy-viewer') + '/dataLoader.worker.min.js')|g" platform/app/dist/dicom-microscopy-viewer/dicomMicroscopyViewer.min.js && \
    sed -i 's|"/assets/android-chrome-|"./assets/android-chrome-|g' platform/app/dist/manifest.json && \
    mv platform/app/dist /ohif-dist

FROM orthanc-plugin-builder-base AS build-plugin-ohif
COPY --from=orthancohif . /local-sources/orthanc-ohif
COPY --from=build-ohif-dist /ohif-dist/ /local-sources/orthanc-ohif/OHIF/dist/

ARG ORTHANC_OHIF_COMMIT_ID
RUN --mount=type=cache,id=srx-his-orthanc-ohif-native-ccache-v1,target=/build-cache/ccache,sharing=locked \
    --mount=type=cache,id=srx-his-orthanc-ohif-third-party-downloads-v1,target=/sources/ThirdPartyDownloads,sharing=locked \
    CCACHE_DIR=/build-cache/ccache \
    /scripts/build-or-download.sh version=$STABLE_OR_UNSTABLE target=orthanc-ohif commitId=$ORTHANC_OHIF_COMMIT_ID

################################# the image that will run Orthanc dynamicaly linked (intermediate version without vcpkg builds)
FROM orthanc-runner-base AS orthanc-no-vcpkg

RUN mkdir -p /etc/orthanc
RUN mkdir -p /usr/share/orthanc/plugins-available && \
	ln --symbolic /usr/share/orthanc/plugins-available /usr/share/orthanc/plugins-disabled && \
	echo "plugins-disabled is deprecated, please source plugins from plugins-available instead" >/usr/share/orthanc/plugins-disabled.README
RUN mkdir -p /usr/share/orthanc/plugins/

COPY --from=build-orthanc /build/Orthanc /usr/local/bin/
# RUN ldd /usr/bin/Orthanc

# Native plugins are compiled once against the pinned upstream shared
# OrthancFramework producer. Ship that exact ABI and its source/toolchain
# manifest with the runtime image before loading any plugin.
COPY --from=build-orthanc-framework-native /opt/orthanc-framework/lib/libOrthancFramework.so* /usr/local/lib/
COPY --from=build-orthanc-framework-native /opt/orthanc-framework/manifest.json /usr/share/orthanc/provenance/orthanc-framework-manifest.json
RUN test -f /usr/local/lib/libOrthancFramework.so.1.13.0 && \
    test "$(find /usr/local/lib -maxdepth 1 -type f -name 'libOrthancFramework.so.*' | wc -l)" -eq 1 && \
    ldconfig

COPY --from=build-plugin-dicomweb /build/libOrthancDicomWeb.so /usr/share/orthanc/plugins-available/
COPY --from=build-plugin-wsi /build/libOrthancWSI.so /usr/share/orthanc/plugins-available/
COPY --from=build-plugin-wsi /downloads/OrthancWSIDicomToTiff /usr/local/bin/
COPY --from=build-plugin-wsi /downloads/OrthancWSIDicomizer /usr/local/bin/
COPY --from=build-plugin-auth /build/libOrthancAuthorization.so /usr/share/orthanc/plugins-available/
COPY --from=build-gdcm /build/libOrthancGdcm.so /usr/share/orthanc/plugins-available/
COPY --from=build-plugin-neuro /build/libOrthancNeuro.so /usr/share/orthanc/plugins-available/
COPY --from=build-stone-viewer /build/libStoneWebViewer.so /usr/share/orthanc/plugins-available/
COPY --from=build-oe2 /build/libOrthancExplorer2.so /usr/share/orthanc/plugins-available/
COPY --from=build-plugin-volview /build/libOrthancVolView.so /usr/share/orthanc/plugins-available/
COPY --from=build-plugin-ohif /build/libOrthancOHIF.so /usr/share/orthanc/plugins-available/
COPY --from=build-plugin-stl /build/libOrthancSTL.so /usr/share/orthanc/plugins-available/
COPY --from=build-plugin-worklists /build/libOrthancWorklists.so /usr/share/orthanc/plugins-available/

# Bind the exact active plugin set into the image before Orthanc can load it.
# The source lock records revisions; this image-owned manifest records the
# corresponding compiled bytes for release provenance and runtime readback.
RUN set -eu; \
    expected=/tmp/orthanc-active-plugins.expected; \
    actual=/tmp/orthanc-active-plugins.actual; \
    printf '%s\n' \
      'libOrthancAuthorization.so' \
      'libOrthancDicomWeb.so' \
      'libOrthancExplorer2.so' \
      'libOrthancGdcm.so' \
      'libOrthancNeuro.so' \
      'libOrthancOHIF.so' \
      'libOrthancSTL.so' \
      'libOrthancVolView.so' \
      'libOrthancWSI.so' \
      'libOrthancWorklists.so' \
      'libStoneWebViewer.so' >"$expected"; \
    find /usr/share/orthanc/plugins-available -maxdepth 1 -type f -name '*.so' \
      -printf '%f\n' | LC_ALL=C sort >"$actual"; \
    if [ "$(cat "$actual")" != "$(cat "$expected")" ]; then \
      echo 'ERROR: active Orthanc plugin image inventory drift' >&2; \
      echo 'Expected:' >&2; cat "$expected" >&2; \
      echo 'Actual:' >&2; cat "$actual" >&2; \
      exit 1; \
    fi; \
    ( \
      cd /usr/share/orthanc/plugins-available; \
      while IFS= read -r artifact; do sha256sum "$artifact"; done <"$expected" \
    ) > /usr/share/orthanc/provenance/active-plugin-sha256.txt; \
    test "$(wc -l </usr/share/orthanc/provenance/active-plugin-sha256.txt)" -eq 11; \
    rm -f "$expected" "$actual"; \
    echo 'ORTHANC_ACTIVE_PLUGIN_INVENTORY=PASS count=11'

RUN set -eu; \
    for artifact in \
      /usr/share/orthanc/plugins-available/*.so \
      /usr/local/bin/OrthancWSIDicomToTiff \
      /usr/local/bin/OrthancWSIDicomizer; \
    do \
      linkage="$(ldd "$artifact")"; \
      printf '%s\n' "$linkage"; \
      ! printf '%s\n' "$linkage" | grep -q 'not found'; \
      printf '%s\n' "$linkage" | grep -q 'libOrthancFramework.so.1.13.0'; \
    done; \
    echo ORTHANC_FRAMEWORK_LINKAGE=PASS

# Preserve the plugin availability of the former orthanc-plugins runtime while
# keeping Authorization explicit: its configuration is security-sensitive and
# is loaded by exact path from the generated Orthanc configuration.
RUN find /usr/share/orthanc/plugins-available -maxdepth 1 -type f -name '*.so' \
      ! -name 'libOrthancAuthorization.so' -exec ln -s {} /usr/share/orthanc/plugins/ \;

RUN chmod +x /usr/share/orthanc/plugins-available/*
RUN chmod +x /usr/local/bin/*


# Keep the standard certificate directory explicit for TLS clients.
ENV SSL_CERT_DIR=/etc/ssl/certs

SHELL ["/bin/bash", "-c"]
ENTRYPOINT ["/docker-entrypoint.sh"]
CMD ["/tmp/orthanc.json"]

ENV MALLOC_ARENA_MAX=5
COPY docker-entrypoint.sh /


# always create an 'orthanc' group (gid=999) and an orthanc user (uid=999)
# and grants him all permissions on files that can be modified by the docker-entrypoint.sh
# The default root users can still access these files too.
# for the /etc/hostid -> we must make sure the file exists to grant the permission
RUN groupadd --system orthanc --gid=999; \
    useradd --system --gid=orthanc --uid=999 --home-dir=/var/lib/orthanc --shell=/bin/false orthanc; \
    mkdir -p /var/lib/orthanc; \
    chown -R orthanc:orthanc /var/lib/orthanc; \
    chown -R orthanc:orthanc /tmp; \
    chown -R orthanc:orthanc /usr/share/orthanc/plugins; \
    chown -R orthanc:orthanc /usr/share/orthanc/plugins-available; \
    echo not-generated > /etc/hostid; \
    chown orthanc:orthanc /etc/hostid

