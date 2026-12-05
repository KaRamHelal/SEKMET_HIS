#!/bin/sh
set -eu

ANALYTICS_STATE_REVISION="$(cat /app/ANALYTICS_STATE_REVISION)"
export ANALYTICS_STATE_REVISION

exec java ${JAVA_OPTS:-} -jar /app/streaming-etl-job.jar
