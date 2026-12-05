# Use an official Python runtime as a parent image
FROM python:2.7-slim-buster@sha256:6c1ffdff499e29ea663e6e67c9b6b9a3b401d554d2c9f061f9a45344e3992363

ARG SENAITE_PLONE_VERSIONS_SHA256=9bd4ae7d284b0a22eb89b0b208bcbd6a48d47aa40ee571555d7836fa69a35198
ARG SENAITE_ZOPE_VERSIONS_SHA256=e1b3469d5621d3e1524dc74209890c4eadca610287e11f40d49bf620d52aa7bd
ARG SENAITE_ZOPE_PROD_VERSIONS_SHA256=6424eec92221ed545a6dceddc088899b4bcc186f2e83d52865d3c81332840fa6

# Set one or more individual labels
LABEL maintainer="Mekom Solutions"
LABEL email="info@mekomsolutions.com"
LABEL senaite.core.version="v2.5.0"

# Set environment variables
ENV PLONE_MAJOR=5.2 \
  PLONE_VERSION=5.2.14 \
  PLONE_SHA256=2e0d79f86967ece60cc5da19d77e15c64131a75dc54cb40682041df31cbe33fc \
  PLONE_UNIFIED_INSTALLER=Plone-5.2.14-UnifiedInstaller-1.0 \
  SENAITE_HOME=/home/senaite \
  SENAITE_USER=senaite \
  SENAITE_INSTANCE_HOME=/home/senaite/senaitelims \
  SENAITE_DATA=/data \
  SENAITE_FILESTORAGE=/data/filestorage \
  SENAITE_BLOBSTORAGE=/data/blobstorage

# Create the senaite user
RUN useradd --system -m -d $SENAITE_HOME -U -u 500 $SENAITE_USER

# Create directories
RUN mkdir -p $SENAITE_INSTANCE_HOME $SENAITE_FILESTORAGE $SENAITE_BLOBSTORAGE

# Copy Buildout
COPY resources/requirements.txt resources/versions.cfg resources/pin-overrides.cfg resources/buildout.cfg resources/develop.cfg $SENAITE_INSTANCE_HOME/

#RUN chown -R senaite:senaite $SENAITE_INSTANCE_HOME $SENAITE_FILESTORAGE $SENAITE_BLOBSTORAGE

# Copy the build dependencies and startup scripts
COPY resources/build_deps.txt resources/run_deps.txt /

# Debian buster went EOL and dropped off the live mirrors; repoint apt at
# archive.debian.org so `apt-get update` keeps resolving buster's packages.
RUN sed -i \
  -e 's|deb.debian.org/debian |archive.debian.org/debian |g' \
  -e 's|security.debian.org/debian-security|archive.debian.org/debian-security|g' \
  -e '/buster-updates/d' \
  /etc/apt/sources.list \
  && sed -i '/Check-Valid-Until/d' /etc/apt/apt.conf.d/* 2>/dev/null; \
  echo 'Acquire::Check-Valid-Until "false";' > /etc/apt/apt.conf.d/99no-check-valid-until

# Note: we concatenate all commands to avoid multiple layer generation and reduce the image size
RUN apt-get update \
  # Install system packages
  && apt-get install -y --no-install-recommends $(grep -vE "^\s*#" /build_deps.txt | tr "\n" " ") \
  && apt-get install -y --no-install-recommends $(grep -vE "^\s*#" /run_deps.txt | tr "\n" " ") \
  # Fetch unified installer
  # NOTE: the three git checkouts below are pinned to the SHAs recorded in
  # /import-manifest.csv (lab/plone.initializer, lab/senaite.indexer,
  # lab/senaite.monkeypatches). They were "git checkout main" - a moving branch
  # head resolved at image-build time, which meant two builds a week apart could
  # produce different systems. tools/check-docker-pins.sh keeps them in step.
  # infrastructure: the Plone unified installer is the runtime platform SENAITE runs
  # on, not application source - the same category as the JDK, Node or nginx, which
  # the locked decision keeps upstream. It is version-pinned (PLONE_VERSION) and the
  # download is MD5-verified on the next line, so it is reproducible. What it is not
  # yet is offline: this is one of the fetches W6's artifact mirror has to serve.
  # tools/check-provenance.sh treats it as deliberate on the strength of this comment,
  # so if it ever stops being infrastructure, delete the annotation and the sweep will
  # flag it again.
  && wget -O Plone.tgz https://launchpad.net/plone/$PLONE_MAJOR/$PLONE_VERSION/+download/$PLONE_UNIFIED_INSTALLER.tgz \
  && echo "$PLONE_SHA256  Plone.tgz" | sha256sum -c - \
  && tar -xzf /Plone.tgz \
  && cp -rv $PLONE_UNIFIED_INSTALLER/base_skeleton/* $SENAITE_INSTANCE_HOME \
  && cp -v $PLONE_UNIFIED_INSTALLER/buildout_templates/buildout.cfg $SENAITE_INSTANCE_HOME/buildout-base.cfg \
  # Runtime custom.cfg must be resolvable without public network access. Keep
  # the exact official Plone/Zope version sets in the immutable image and make
  # every nested Buildout extend local before the first image buildout.
  && mkdir -p $SENAITE_INSTANCE_HOME/offline-versions \
  && wget -O $SENAITE_INSTANCE_HOME/offline-versions/plone-5.2.14.cfg \
    https://dist.plone.org/release/5.2.14/versions.cfg \
  && echo "$SENAITE_PLONE_VERSIONS_SHA256  $SENAITE_INSTANCE_HOME/offline-versions/plone-5.2.14.cfg" | sha256sum -c - \
  && wget -O $SENAITE_INSTANCE_HOME/offline-versions/zope-4.8.10.cfg \
    https://zopefoundation.github.io/Zope/releases/4.8.10/versions.cfg \
  && echo "$SENAITE_ZOPE_VERSIONS_SHA256  $SENAITE_INSTANCE_HOME/offline-versions/zope-4.8.10.cfg" | sha256sum -c - \
  && wget -O $SENAITE_INSTANCE_HOME/offline-versions/versions-prod.cfg \
    https://zopefoundation.github.io/Zope/releases/4.8.10/versions-prod.cfg \
  && echo "$SENAITE_ZOPE_PROD_VERSIONS_SHA256  $SENAITE_INSTANCE_HOME/offline-versions/versions-prod.cfg" | sha256sum -c - \
  && sed -i \
    's|https://dist.plone.org/release/5.2.14/versions.cfg|offline-versions/plone-5.2.14.cfg|' \
    $SENAITE_INSTANCE_HOME/buildout-base.cfg \
  && sed -i \
    's|https://zopefoundation.github.io/Zope/releases/4.8.10/versions.cfg|zope-4.8.10.cfg|' \
    $SENAITE_INSTANCE_HOME/offline-versions/plone-5.2.14.cfg \
  && rm -rf $PLONE_UNIFIED_INSTALLER Plone.tgz

# plone.initializer, senaite.indexer and senaite.monkeypatches are first-party source
# in this repo (import-manifest.csv rows lab/plone.initializer, lab/senaite.indexer,
# lab/senaite.monkeypatches). They used to be cloned from GitHub here at pinned SHAs -
# which meant the image was built from upstream rather than from the tree, so editing
# the imported source had no effect on what shipped, and the build needed network
# access to github.com. Copied from the repo instead, via the `reporoot` named build
# context (deploy/compose/docker-compose-build.yml).
COPY --from=ploneinitializer .      /home/senaite/senaitelims/src/plone.initializer
COPY --from=senaiteindexer .        /home/senaite/senaitelims/src/senaite.indexer
COPY --from=senaitemonkeypatches .  /home/senaite/senaitelims/src/senaite.monkeypatches
COPY --from=senaitecore .           /home/senaite/senaitelims/src/senaite.core
COPY --from=senaitelims .           /home/senaite/senaitelims/src/senaite.lims
COPY --from=senaiteapplisting .     /home/senaite/senaitelims/src/senaite.app.listing
COPY --from=senaiteappspotlight .   /home/senaite/senaitelims/src/senaite.app.spotlight
COPY --from=senaiteappsupermodel .  /home/senaite/senaitelims/src/senaite.app.supermodel
COPY --from=senaiteimpress .        /home/senaite/senaitelims/src/senaite.impress
COPY --from=senaitejsonapi .        /home/senaite/senaitelims/src/senaite.jsonapi

# Buildout
RUN cd $SENAITE_INSTANCE_HOME \
  && pip install -r requirements.txt \
  # develop.cfg only adds dev-tooling parts (mrbob, checkdocs, tox, isort,
  # releaser, i18ndude) that the running image never calls - and one of
  # them (case-conversion, via bobtemplates.plone) hits the same "PyPI
  # sdist has no setup.py" failure as magnitude did. buildout.cfg alone
  # still builds the zeo/instance/console_scripts parts docker-entrypoint.sh
  # and docker-initialize.py actually use.
  && buildout -c buildout.cfg \
  && ln -s $SENAITE_FILESTORAGE/ var/filestorage \
  && ln -s $SENAITE_BLOBSTORAGE/ var/blobstorage \
  && chown -R senaite:senaite $SENAITE_HOME $SENAITE_DATA \
  # Cleanup
  && apt-get purge -y --auto-remove $(grep -vE "^\s*#" /build_deps.txt  | tr "\n" " ") \
  && rm -rf /$SENAITE_HOME/buildout-cache \
  && rm -rf /var/lib/apt/lists/*

COPY resources/docker-initialize.py resources/docker-entrypoint.sh /

# Change working directory
WORKDIR $SENAITE_INSTANCE_HOME

# Mount external volume
VOLUME /data

# Expose instance port
EXPOSE 8080

ENTRYPOINT ["/docker-entrypoint.sh"]
CMD ["start"]
