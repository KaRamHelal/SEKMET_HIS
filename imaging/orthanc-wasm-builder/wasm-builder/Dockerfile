FROM debian:trixie-20260918-slim@sha256:a99cfc517144bc59b1978475ec53b46ecabec7e43635402ee5b77cc54cd1b20a

LABEL org.opencontainers.image.authors="Sebastien Jodogne <s.jodogne@gmail.com>" \
      org.opencontainers.image.description="Build environment for WebAssembly" \
      org.opencontainers.image.vendor="The Orthanc project"

# "python3-clang-19" (with "libclang1-19") and "python3-pystache" are necessary for
# "ParseWebAssemblyExports.py" in Stone Web viewer.
RUN --mount=type=cache,id=srx-his-orthanc-wasm-apt-archives-v1,target=/var/cache/apt,sharing=locked \
    --mount=type=cache,id=srx-his-orthanc-wasm-apt-lists-v1,target=/var/lib/apt/lists,sharing=locked \
    rm -f /etc/apt/apt.conf.d/docker-clean && \
    apt-get -y update && \
    DEBIAN_FRONTEND=noninteractive apt-get -y install --no-install-recommends \
      bzip2 \
      ca-certificates \
      ccache \
      cmake \
      git \
      libclang1-19 \
      ninja-build \
      patch \
      python3 \
      python3-clang-19 \
      python3-pystache \
      unzip \
      xz-utils

COPY --from=emsdk . /opt/emsdk-source
ADD ./download-emscripten.sh /root/download-emscripten.sh
ARG EMSDK_NODE_SHA_AMD64=14b342e71204f811bde6153be8e04b62aef63c236fef92b55f9c83154b409647
ARG EMSDK_NODE_SHA_ARM64=01443c1e1a29e531ccad5a46fefa6df490d2189c49f7955904aecdbb0fe86fdc
ARG EMSDK_WASM_SHA=a51dd2829bdf725d268974728e032533b106ea01cb482a62288ec12627a7abbe
RUN --mount=type=cache,id=srx-his-orthanc-emsdk-downloads-v1,target=/build-cache/emsdk-downloads,sharing=locked \
    arch="$(dpkg --print-architecture)" \
    && case "$arch" in amd64) node_archive=node-v24.19.0-linux-x64.tar.xz; node_sha="$EMSDK_NODE_SHA_AMD64" ;; arm64) node_archive=node-v24.19.0-linux-arm64.tar.xz; node_sha="$EMSDK_NODE_SHA_ARM64" ;; *) echo "unsupported architecture: $arch" >&2; exit 2 ;; esac \
    && mkdir -p /opt/emsdk/downloads \
    && cp -a /build-cache/emsdk-downloads/. /opt/emsdk/downloads/ \
    && EMSDK_KEEP_DOWNLOADS=1 bash /root/download-emscripten.sh "6.0.10" \
    && echo "$node_sha  /opt/emsdk/downloads/$node_archive" | sha256sum -c - \
    && echo "$EMSDK_WASM_SHA  /opt/emsdk/downloads/666337b525e673e769121856d175f6f52b8ead64-wasm-binaries.tar.xz" | sha256sum -c - \
    && cp "/opt/emsdk/downloads/$node_archive" "/build-cache/emsdk-downloads/$node_archive.tmp" \
    && mv "/build-cache/emsdk-downloads/$node_archive.tmp" "/build-cache/emsdk-downloads/$node_archive" \
    && cp "/opt/emsdk/downloads/666337b525e673e769121856d175f6f52b8ead64-wasm-binaries.tar.xz" "/build-cache/emsdk-downloads/666337b525e673e769121856d175f6f52b8ead64-wasm-binaries.tar.xz.tmp" \
    && mv "/build-cache/emsdk-downloads/666337b525e673e769121856d175f6f52b8ead64-wasm-binaries.tar.xz.tmp" "/build-cache/emsdk-downloads/666337b525e673e769121856d175f6f52b8ead64-wasm-binaries.tar.xz" \
    && rm -f "/opt/emsdk/downloads/$node_archive" "/opt/emsdk/downloads/666337b525e673e769121856d175f6f52b8ead64-wasm-binaries.tar.xz"
