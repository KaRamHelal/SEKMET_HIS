set -euo pipefail
CONNECT_OPENMRS="${CONNECT_OPENMRS:-1}"
CONNECT_ODOO="${CONNECT_ODOO:-1}"
RECOVER_FAILED=false

case "${1:-}" in
"") ;;
--recover-failed) RECOVER_FAILED=true ;;
*) echo "usage: $0 [--recover-failed]" >&2; exit 2 ;;
esac

connect_api="http://${CONNECT_HOST}:8083"

wait_for_connector() {
  local connector="$1" status="" http_code restart_requested=false
  local deadline=$((SECONDS + 120))

  while ((SECONDS < deadline)); do
    status="$(curl --fail --silent --show-error \
      "$connect_api/connectors/$connector/status" 2>/dev/null || true)"
    if jq -e '
      .connector.state == "RUNNING"
      and (.tasks | length) > 0
      and all(.tasks[]; .state == "RUNNING")
    ' <<<"$status" >/dev/null 2>&1; then
      echo "ANALYTICS_CONNECTOR=PASS connector=$connector state=RUNNING tasks=RUNNING"
      return 0
    fi

    if [ "$restart_requested" = false ] && jq -e '
      .connector.state == "FAILED"
      or any(.tasks[]?; .state == "FAILED")
    ' <<<"$status" >/dev/null 2>&1; then
      http_code="$(curl --silent --show-error --output /dev/null \
        --write-out '%{http_code}' --request POST \
        "$connect_api/connectors/$connector/restart?includeTasks=true&onlyFailed=true" \
        || true)"
      case "$http_code" in
        200|202|204)
          restart_requested=true
          echo "ANALYTICS_CONNECTOR_RESTART=REQUESTED connector=$connector status=$http_code"
          ;;
        409)
          echo "ANALYTICS_CONNECTOR_RESTART=RETRY connector=$connector reason=rebalance"
          ;;
        *)
          echo "ANALYTICS_CONNECTOR_RESTART=FAIL connector=$connector status=${http_code:-unavailable}" >&2
          return 1
          ;;
      esac
    fi
    sleep 2
  done

  echo "ANALYTICS_CONNECTOR=FAIL connector=$connector status=$(jq -c \
    '{connector: .connector.state, tasks: [.tasks[]? | {id, state}]}' \
    <<<"${status:-{}}" 2>/dev/null || printf unavailable)" >&2
  return 1
}

echo "Waiting for connect to be ready-----"
/opt/wait-for-it.sh "$CONNECT_HOST:8083"
if [[ $CONNECT_OPENMRS = "1" ]]
then
echo "Waiting for OpenMRS database to be ready-----"
/opt/wait-for-it.sh "$SOURCE_DB_HOST:$SOURCE_DB_PORT"
if [ "$RECOVER_FAILED" = false ]; then
curl --fail -i -X PUT -H "Accept:application/json" -H "Content-Type:application/json" http://${CONNECT_HOST}:8083/connectors/openmrs-connector/config/ \
        -d '{
               "connector.class": "io.debezium.connector.mysql.MySqlConnector",
               "tasks.max": "1",
               "database.hostname": "${file:/kafka/config/connect-distributed.properties:mysql.hostname}",
               "database.port": "${file:/kafka/config/connect-distributed.properties:mysql.port}",
               "database.user": "${file:/kafka/config/connect-distributed.properties:mysql.username}",
               "database.password": "${file:/kafka/config/connect-distributed.properties:mysql.password}",
               "database.server.id": "${file:/kafka/config/connect-distributed.properties:mysql.server.id}",
               "database.server.name": "${file:/kafka/config/connect-distributed.properties:mysql.server.name}",
               "database.include.list": "${file:/kafka/config/connect-distributed.properties:mysql.include.list}",
               "table.exclude.list": "${file:/kafka/config/connect-distributed.properties:table.exclude.list}",
               "database.history.kafka.bootstrap.servers": "${file:/kafka/config/connect-distributed.properties:mysql.kafka.bootstrap.servers}",
               "database.history.kafka.topic": "${file:/kafka/config/connect-distributed.properties:mysql.histroy.topic}",
               "converters": "timestampConverter,boolean",
               "boolean.type": "io.debezium.connector.mysql.converters.TinyIntOneToBooleanConverter",
               "timestampConverter.type": "oryanmoshe.kafka.connect.util.TimestampConverter",
               "timestampConverter.format.time": "HH:mm:ss",
               "timestampConverter.format.date": "YYYY-MM-dd",
               "timestampConverter.format.datetime": "yyyy-MM-dd HH:mm:ss",
               "timestampConverter.debug": "false",
               "snapshot.mode": "when_needed"
     }'
fi
wait_for_connector openmrs-connector
fi 


if [[ $CONNECT_ODOO = "1" ]]
then
echo "Waiting for Odoo database to be ready-----"
/opt/wait-for-it.sh "$ODOO_DB_HOST:$ODOO_DB_PORT"
if [ "$RECOVER_FAILED" = false ]; then
curl --fail -i -X PUT -H "Accept:application/json" -H "Content-Type:application/json" http://${CONNECT_HOST}:8083/connectors/odoo-connector/config/ \
        -d  '{
                "connector.class": "io.debezium.connector.postgresql.PostgresConnector",
                "tasks.max": "1",
                "database.hostname": "${file:/kafka/config/connect-distributed.properties:odoo.db.hostname}",
                "database.port": "${file:/kafka/config/connect-distributed.properties:odoo.db.port}",
                "database.user": "${file:/kafka/config/connect-distributed.properties:odoo.db.username}",
                "database.password": "${file:/kafka/config/connect-distributed.properties:odoo.db.password}",
                "database.dbname" : "odoo",
                "topic.prefix": "odoo",
                "plugin.name": "pgoutput",
                "database.server.name": "${file:/kafka/config/connect-distributed.properties:odoo.db.server.name}",
                "table.include.list": "public\\.(?!base_import_).*",
                "converters": "timestampConverter",
                "timestampConverter.type": "oryanmoshe.kafka.connect.util.TimestampConverter",
                "timestampConverter.format.time": "HH:mm:ss",
                "timestampConverter.format.date": "YYYY-MM-dd",
                "timestampConverter.format.datetime": "yyyy-MM-dd HH:mm:ss",
                "timestampConverter.debug": "false",
                "key.converter": "org.apache.kafka.connect.json.JsonConverter",
                "key.converter.schemas.enable": "true",
                "heartbeat.interval.ms": "5000",
                "slot.name": "odoo_debezium",
                "publication.name": "odoo_publication",
                "decimal.handling.mode": "double"
    }'
fi
wait_for_connector odoo-connector
fi
