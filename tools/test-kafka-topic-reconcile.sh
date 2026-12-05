#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
fixture="$(mktemp -d /tmp/srx-kafka-topic-test.XXXXXX)"
bin="$fixture/bin"
mkdir -p "$bin"

cat >"$bin/kafka-topics.sh" <<'SH'
#!/usr/bin/env bash
set -euo pipefail
printf 'topics %s\n' "$*" >>"$CALL_LOG"
case " $* " in
  *" --list "*)
    printf 'alpha\n'
    [ "$MODE" = missing ] || printf 'beta\n'
    ;;
  *" --create "*) ;;
  *) echo "unexpected kafka-topics invocation: $*" >&2; exit 2 ;;
esac
SH
cat >"$bin/kafka-configs.sh" <<'SH'
#!/usr/bin/env bash
set -euo pipefail
printf 'configs %s\n' "$*" >>"$CALL_LOG"
case " $* " in
  *" --describe "*)
    printf 'All configs for topic alpha are:\n  retention.ms=31556736000 sensitive=false\n  delete.retention.ms=86400000 sensitive=false\n'
    if [ "$MODE" != missing ]; then
      value=31556736000
      [ "$MODE" != drift ] || value=604800000
      printf 'All configs for topic beta are:\n  retention.ms=%s sensitive=false\n  delete.retention.ms=86400000 sensitive=false\n' "$value"
    fi
    ;;
  *" --alter "*) ;;
  *) echo "unexpected kafka-configs invocation: $*" >&2; exit 2 ;;
esac
SH
chmod 0755 "$bin/kafka-topics.sh" "$bin/kafka-configs.sh"

run_case() {
  local mode="$1" expected_calls="$2" expected_marker="$3"
  local log="$fixture/$mode.log" output
  output="$(MODE="$mode" CALL_LOG="$log" KAFKA_BIN="$bin" \
    ANALYTICS_CREATE_TOPICS=alpha,beta bash "$ROOT/deploy/kafka-topic-reconcile.sh")"
  [ "$(wc -l <"$log")" -eq "$expected_calls" ] || {
    echo "$mode used an unexpected Kafka JVM command count" >&2; cat "$log" >&2; exit 1;
  }
  grep -Fq "$expected_marker" <<<"$output"
  ! grep -Eq -- '--delete|srx_connect_|dbhistory' "$log"
  if grep -F -- ' --alter ' "$log" | grep -Eq -- '--partitions|--replication-factor'; then
    echo "$mode altered topic shape" >&2
    exit 1
  fi
}

run_case stable 2 'created=0 altered=0 unchanged=2'
run_case missing 3 'created=1 altered=0 unchanged=1'
run_case drift 3 'created=0 altered=1 unchanged=1'

echo "KAFKA_TOPIC_RECONCILE_TEST=PASS"
