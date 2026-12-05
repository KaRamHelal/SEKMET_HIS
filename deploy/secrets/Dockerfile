FROM golang:1.25.8-alpine3.23@sha256:8e02eb337d9e0ea459e041f1ee5eece41cbb61f1d83e7d883a3e2fb4862063fa AS builder
ARG OPENBAO_VERSION=2.6.1
ARG OPENBAO_COMMIT=ba7ad8861d0578cd4da4f7b9e5a6756d30484f8f
RUN apk add --no-cache bash git make
WORKDIR /src
COPY security/openbao/ ./
RUN CGO_ENABLED=0 go build -trimpath \
  -ldflags "-X github.com/openbao/openbao/version.fullVersion=${OPENBAO_VERSION} -X github.com/openbao/openbao/version.GitCommit=${OPENBAO_COMMIT}" \
  -o /out/bao .

FROM alpine:3.24.1@sha256:28bd5fe8b56d1bd048e5babf5b10710ebe0bae67db86916198a6eec434943f8b
RUN apk add --no-cache ca-certificates dumb-init libcap su-exec \
 && addgroup -S openbao \
 && adduser -S -G openbao openbao \
 && mkdir -p /openbao/config /openbao/data /openbao/file /openbao/logs \
 && chown -R openbao:openbao /openbao
COPY --from=builder /out/bao /usr/local/bin/bao
COPY --chmod=0755 security/openbao/scripts/docker/docker-entrypoint.sh /usr/local/bin/openbao-entrypoint.sh
COPY --chmod=0755 deploy/secrets/entrypoint.sh /usr/local/bin/docker-entrypoint.sh
ENTRYPOINT ["/usr/local/bin/docker-entrypoint.sh"]
CMD ["server"]
