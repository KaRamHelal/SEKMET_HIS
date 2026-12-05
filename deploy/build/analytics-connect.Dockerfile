# syntax=docker/dockerfile:1.7
ARG DEBEZIUM_CONNECT_IMAGE=debezium/connect@sha256:d6d5249e9678ea633302239e2461833585afdd2dc2b1e6a32c8f9aaf5bb8af76
FROM ${DEBEZIUM_CONNECT_IMAGE}

# Built by the authoritative reactor from the pinned GPL-2.0 source under
# analytics/debezium-timestamp-converter; no imported binary JAR is used.
COPY --from=artifacts /analytics/TimestampConverter.jar \
  /kafka/connect/debezium-connector-mysql/TimestampConverter.jar
COPY --from=artifacts /analytics/TimestampConverter.jar \
  /kafka/connect/debezium-connector-postgres/TimestampConverter.jar
