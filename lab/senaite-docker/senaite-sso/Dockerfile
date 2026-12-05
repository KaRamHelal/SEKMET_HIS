FROM senaitebase

# Copy Buildout
COPY requirements.txt buildout.cfg develop.cfg $SENAITE_INSTANCE_HOME/

# Copy the build dependencies and startup scripts
COPY build_deps.txt run_deps.txt  /

# ftw.oidcauth is first-party source in this repo (import-manifest.csv row
# lab/ftw.oidcauth). It used to be cloned from GitHub in the RUN below, which meant
# the image was built from upstream rather than from the tree - editing the imported
# source had no effect on what shipped, and the build required network access to
# github.com. Copied from the repo instead, via the `reporoot` named build context
# (deploy/compose/docker-compose-build-sso.yml).
COPY --from=ftwoidcauth . /home/senaite/senaitelims/src/ftw.oidcauth

# Replace the inherited base image's monkeypatch source in place. The SSO image
# is built directly from this Dockerfile, so rebuilding only the SSO service must
# not retain the older copy baked into mekomsolutions/senaite.
COPY --from=senaitemonkeypatches . /home/senaite/senaitelims/src/senaite.monkeypatches

# Install moreutils and gettext
RUN apt-get update \
    && apt-get install -y --no-install-recommends moreutils gettext \
    && rm -rf /var/lib/apt/lists/*

# Note: we concatenate all commands to avoid multiple layer generation and reduce the image size
RUN apt-get update \
    # Install system packages
    && apt-get install -y --no-install-recommends $(grep -vE "^\s*#" /build_deps.txt | tr "\n" " ") \
    && apt-get install -y --no-install-recommends $(grep -vE "^\s*#" /run_deps.txt | tr "\n" " ") \
    # ftw.oidcauth is COPYed from the repo above - no clone here.
    # Buildout
    && cd $SENAITE_INSTANCE_HOME \
    && pip install -r requirements.txt \
    && buildout \
    && ln -s $SENAITE_FILESTORAGE/ var/filestorage \
    && ln -s $SENAITE_BLOBSTORAGE/ var/blobstorage \
    && chown -R senaite:senaite $SENAITE_HOME $SENAITE_DATA \
    # Cleanup
    && apt-get purge -y --auto-remove $(grep -vE "^\s*#" /build_deps.txt  | tr "\n" " ") \
    && rm -rf /$SENAITE_HOME/buildout-cache \
    && rm -rf /var/lib/apt/lists/*
COPY docker-initialize.py docker-entrypoint.sh /

# Change working directory
WORKDIR $SENAITE_INSTANCE_HOME

# Mount external volume
VOLUME /data

# Expose instance port
EXPOSE 8080

ENTRYPOINT ["/docker-entrypoint.sh"]
CMD ["start"]
