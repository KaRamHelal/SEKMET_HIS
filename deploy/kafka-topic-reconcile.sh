#!/usr/bin/env bash
# Reconcile only declared Analytics data-topic existence and retention.
set -euo pipefail

: "${ANALYTICS_CREATE_TOPICS:?ANALYTICS_CREATE_TOPICS is required}"
KAFKA_BIN="${KAFKA_BIN:-/kafka/bin}"
KAFKA_BOOTSTRAP_SERVER="${KAFKA_BOOTSTRAP_SERVER:-kafka:9092}"
KAFKA_TOPIC_RETENTION_MS="${KAFKA_TOPIC_RETENTION_MS:-31556736000}"

IFS=',' read -r -a declared_topics <<< "$ANALYTICS_CREATE_TOPICS"
declare -A declared=() existing=() retention=()
for topic in "${declared_topics[@]}"; do
  [ -n "$topic" ] || { echo "KAFKA_TOPIC_RECONCILE=FAIL reason=empty-topic" >&2; exit 2; }
  [[ "$topic" =~ ^[A-Za-z0-9._-]+$ ]] || { echo "KAFKA_TOPIC_RECONCILE=FAIL reason=invalid-topic topic=$topic" >&2; exit 2; }
  [ -z "${declared[$topic]:-}" ] || { echo "KAFKA_TOPIC_RECONCILE=FAIL reason=duplicate-topic topic=$topic" >&2; exit 2; }
  declared[$topic]=1
done

while IFS= read -r topic; do
  [ -z "$topic" ] || existing[$topic]=1
done < <("$KAFKA_BIN/kafka-topics.sh" --bootstrap-server "$KAFKA_BOOTSTRAP_SERVER" --list)

current_topic=""
while IFS= read -r line; do
  if [[ "$line" =~ ^(All|Dynamic)[[:space:]]configs[[:space:]]for[[:space:]]topic[[:space:]](.+)[[:space:]]are:$ ]]; then
    current_topic="${BASH_REMATCH[2]}"
  elif [ -n "$current_topic" ] &&
    [[ "$line" =~ ^[[:space:]]*retention\.ms=([0-9]+)([[:space:],]|$) ]]; then
    retention[$current_topic]="${BASH_REMATCH[1]}"
  fi
done < <("$KAFKA_BIN/kafka-configs.sh" --bootstrap-server "$KAFKA_BOOTSTRAP_SERVER" --entity-type topics --describe --all)

created=0
altered=0
unchanged=0
for topic in "${declared_topics[@]}"; do
  if [ -z "${existing[$topic]:-}" ]; then
    "$KAFKA_BIN/kafka-topics.sh" --bootstrap-server "$KAFKA_BOOTSTRAP_SERVER" \
      --create --topic "$topic" --partitions 1 --replication-factor 1 \
      --config "retention.ms=$KAFKA_TOPIC_RETENTION_MS"
    created=$((created + 1))
  elif [ "${retention[$topic]:-}" != "$KAFKA_TOPIC_RETENTION_MS" ]; then
    "$KAFKA_BIN/kafka-configs.sh" --bootstrap-server "$KAFKA_BOOTSTRAP_SERVER" \
      --entity-type topics --entity-name "$topic" --alter \
      --add-config "retention.ms=$KAFKA_TOPIC_RETENTION_MS"
    altered=$((altered + 1))
  else
    unchanged=$((unchanged + 1))
  fi
done

echo "KAFKA_TOPIC_RECONCILE=PASS declared=${#declared_topics[@]} created=$created altered=$altered unchanged=$unchanged"
