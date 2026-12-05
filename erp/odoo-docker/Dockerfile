# syntax=docker/dockerfile:1.7
FROM python:3.10-slim@sha256:a78e4529630cfe8c5199cafd6e0c28ee1579a13f86274396d8b6b2d80367aa3a

# Generate locale C.UTF-8 for postgres and general locale data
ENV LANG C.UTF-8
# Odoo core, upstream odoo/odoo, pinned to a SHA on the 17.0 maintenance branch.
#
# This used to fetch refs/heads/17.0 from mekomsolutions/odoo - a fork, on a
# moving branch head resolved at image-build time. The fork existed for exactly
# one commit: seven lines in odoo/modules/loading.py adding the
# post_startup_hook that odoo_initializer depends on. Its branch was also 3,180
# commits behind upstream 17.0.
#
# We take upstream and carry those seven lines ourselves (patches/), so the
# divergence is visible and reviewable in our own tree. Same Odoo version -
# 17.0 either way; this is patch level within the maintenance branch.
ARG ODOO_REF=b57873f13ec45685ec299616e7bdc457f8df29fc
ARG WKHTMLTOPDF_SHA_AMD64=98ba0d157b50d36f23bd0dedf4c0aa28c7b0c50fcdcdc54aa5b6bbba81a3941d
ARG WKHTMLTOPDF_SHA_ARM64=b6606157b27c13e044d0abbe670301f88de4e1782afca4f9c06a5817f3e03a9c

# Install dependencies
RUN apt update && apt install -y git npm postgresql-client python3-dev libxml2-dev libxslt1-dev libldap2-dev libsasl2-dev \
    libtiff5-dev zlib1g-dev libfreetype6-dev wait-for-it xvfb libfontconfig moreutils fontconfig wget \
    liblcms2-dev libwebp-dev libharfbuzz-dev libfribidi-dev libxcb1-dev libpq-dev gettext-base unzip patch xfonts-75dpi xfonts-base
# infrastructure: wkhtmltopdf is a third-party PDF rendering binary Odoo shells out
# to for report generation - a runtime tool like the JDK or Node, not application
# source, so the locked decision keeps it upstream. Version-pinned in the URL.
# Not yet offline: this is another fetch W6's artifact mirror has to serve.
RUN arch=$(arch | sed s/aarch64/arm64/ | sed s/x86_64/amd64/) && \
    case "$arch" in amd64) checksum="$WKHTMLTOPDF_SHA_AMD64" ;; arm64) checksum="$WKHTMLTOPDF_SHA_ARM64" ;; *) echo "unsupported architecture: $arch" >&2; exit 2 ;; esac && \
    wget https://github.com/wkhtmltopdf/packaging/releases/download/0.12.6.1-3/wkhtmltox_0.12.6.1-3.bookworm_${arch}.deb && \
    echo "$checksum  wkhtmltox_0.12.6.1-3.bookworm_${arch}.deb" | sha256sum -c - && \
    dpkg -i wkhtmltox_0.12.6.1-3.bookworm_${arch}.deb &&  cp /usr/local/bin/wkhtmltopdf /usr/bin && cp /usr/local/bin/wkhtmltoimage /usr/bin
# Keep build-time dependency resolution deterministic and retain downloaded
# artifacts in the one shared VPS BuildKit cache across Odoo source rebuilds.
# The base image already owns pip, setuptools and wheel; do not upgrade them
# from mutable package indexes during an application build.
RUN --mount=type=cache,id=srx-his-odoo-pip,target=/root/.cache/pip,sharing=locked \
    pip3 install \
        phonenumbers==9.0.38 \
        python-jose==3.5.0 \
        ecdsa==0.19.2 \
        rsa==4.9.1 \
        pyasn1==0.6.4 \
        six==1.17.0 \
        Cython==3.0.0 \
        greenlet==1.1.2 \
    && pip3 install gevent==21.8.0 --no-build-isolation
RUN --mount=type=cache,id=srx-his-odoo-npm,target=/root/.npm,sharing=locked \
    npm install -g rtlcss@4.3.0 --prefer-offline --no-audit --no-fund

RUN mkdir -p /opt/odoo
COPY patches/ /tmp/patches/
COPY requirements-srx.txt /tmp/requirements-srx.txt

# Copy dependency metadata before application source. Both installs share the
# persistent VPS BuildKit pip cache; their image layers remain locked to the
# exact requirements files.
COPY --from=odoocore requirements.txt /tmp/odoo-requirements.txt
RUN --mount=type=cache,id=srx-his-odoo-pip,target=/root/.cache/pip,sharing=locked \
    pip3 install -r /tmp/odoo-requirements.txt
RUN --mount=type=cache,id=srx-his-odoo-pip,target=/root/.cache/pip,sharing=locked \
    pip3 install --no-deps -r /tmp/requirements-srx.txt

# `patch` exits non-zero when a hunk does not apply, which fails the build on
# purpose. An upstream refactor of load_modules must not silently produce an
# Odoo without the hook: odoo_initializer would then load no configuration at
# all, and that surfaces as a mysteriously empty Odoo rather than a build error.
# The two assertions after it are belt and braces - the file must still parse,
# and the hook must actually be present.
# Odoo core comes from our own tree (erp/odoo-core, import-manifest.csv, pinned to the
# D16 SHA). It used to be fetched here as
#   wget https://github.com/odoo/odoo/archive/${ODOO_REF}.zip
# which meant the ERP application core - the largest single body of code in the running
# system - was the one input not held in the repo, and this image could not be built
# without network access to github.com. 08-odoo-core-pin.md left vendoring as the
# remaining step; this is it.
COPY --from=odoocore . /opt/odoo/

# The filtered srxerp context carries erp/addons plus only its OCA and SRX
# symlink targets. Maven-built Ozone addons arrive through /mnt/extra-addons;
# raw placeholder manifests and deferred legacy ERP sources never enter this
# image path. Landing source addons at /opt/srx-erp is deliberate because the
# distro volume is mounted over /mnt/extra-addons at runtime.
COPY --from=srxerp . /opt/srx-erp/

RUN cd /opt/odoo \
    && for p in /tmp/patches/*.patch; do echo "applying $p" && patch -p1 < "$p"; done \
    && python3 -c "import ast; ast.parse(open('/opt/odoo/odoo/modules/loading.py').read())" \
    && grep -q post_startup_hook /opt/odoo/odoo/modules/loading.py \
    && rm -rf /tmp/patches

# Expose Odoo services
EXPOSE 8069 8071 8072
VOLUME ["/var/lib/odoo"]

# Set the default config file
RUN mkdir -p /etc/odoo /mnt/extra-addons
COPY resources/odoo.conf /etc/properties/odoo.conf
ENV ODOO_RC /etc/odoo/odoo.conf

# Copy entrypoint script
COPY resources/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

ENTRYPOINT ["/entrypoint.sh"]
CMD ["odoo"]
