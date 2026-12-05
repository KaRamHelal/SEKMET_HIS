FROM python:3.9-slim-bookworm@sha256:a02e9c5406c416c504d6c9a1a306ff4080c3173f1008d192f953bd20382a2d5c

ARG SRX_SOURCE_REVISION=unknown
LABEL org.opencontainers.image.revision=$SRX_SOURCE_REVISION

RUN groupadd --gid 10001 sekmet \
    && useradd --uid 10001 --gid 10001 --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin sekmet
WORKDIR /opt/sekmet-authority
COPY --chown=10001:10001 platform/sekmet-authority-portal/authority.py ./authority.py
COPY --chown=10001:10001 contracts/sekmet-iam ./contracts/sekmet-iam
USER 10001:10001
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s --retries=12 CMD ["python3", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/healthz', timeout=2)"]
ENTRYPOINT ["python3", "/opt/sekmet-authority/authority.py"]
