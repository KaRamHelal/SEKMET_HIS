#!/bin/bash

set -e

# set the postgres database host, port, user and password according to the environment
# and pass them as arguments to the odoo process if not present in the config file
: ${HOST:=${DB_PORT_5432_TCP_ADDR:='db'}}
: ${PORT:=${DB_PORT_5432_TCP_PORT:=5432}}
: ${USER:=${DB_ENV_POSTGRES_USER:=${POSTGRES_USER:='odoo'}}}
: ${PASSWORD:=${DB_ENV_POSTGRES_PASSWORD:=${POSTGRES_PASSWORD:='odoo'}}}
: ${ODOO_DB_NAME:=${DB_NAME:='odoo'}}

: ${ODOO_ADDONS_PATH='/mnt/extra-addons/'}
: ${ADDONS_LIST:=$ADDONS}
DB_ARGS=()
function check_config() {
    param="$1"
    value="$2"
    if ! grep -q -E "^\s*\b${param}\b\s*=" "$ODOO_RC" ; then
        DB_ARGS+=("--${param}")
        DB_ARGS+=("${value}")
   fi;
}
if [ -d /etc/properties ]; then
    for file in /etc/properties/*; do
        name=$(basename "${file}")
        envsubst < ${file} > /etc/odoo/${name}
    done
fi

check_config "db_host" "$HOST"
check_config "db_port" "$PORT"
check_config "db_user" "$USER"
check_config "db_password" "$PASSWORD"

# env vars substitution for csv files in ${INITIALIZER_DATA_FILES_PATH} directory
if [ -d "${INITIALIZER_DATA_FILES_PATH}" ]; then
    for file in "${INITIALIZER_DATA_FILES_PATH}"/**/*.csv; do
        envsubst < "${file}" | sponge "${file}"
    done
fi

if [ -z "$ADDONS_LIST" ] && [ -f "${ODOO_ADDONS_PATH}/addons.txt" ]; then
    ADDONS_LIST=$(paste -sd, "${ODOO_ADDONS_PATH}/addons.txt")
fi

wait-for-it --timeout=3600 ${HOST}:${PORT}

# Install only the listed addons the database does not have yet. Odoo's -i on an
# installed module re-initializes it and reloads its noupdate data, which reset
# the seeded company, currencies and Initializer settings on every start
# (HIS-0020 D222). Upgrades are the release gate's explicit -u.
missing_addons() {
    local db_exists table installed addon missing=()
    db_exists=$(PGPASSWORD="$PASSWORD" psql -X -qAt -h "$HOST" -p "$PORT" -U "$USER" -d postgres \
        -v ON_ERROR_STOP=1 -c "SELECT 1 FROM pg_database WHERE datname = '${ODOO_DB_NAME}'") || return 1
    if [ "$db_exists" = 1 ]; then
        table=$(PGPASSWORD="$PASSWORD" psql -X -qAt -h "$HOST" -p "$PORT" -U "$USER" -d "$ODOO_DB_NAME" \
            -v ON_ERROR_STOP=1 -c "SELECT to_regclass('public.ir_module_module') IS NOT NULL") || return 1
        if [ "$table" = t ]; then
            installed=$(PGPASSWORD="$PASSWORD" psql -X -qAt -h "$HOST" -p "$PORT" -U "$USER" -d "$ODOO_DB_NAME" \
                -v ON_ERROR_STOP=1 -c "SELECT name FROM ir_module_module WHERE state = 'installed'") || return 1
        fi
    fi
    IFS=, read -ra requested <<<"$1"
    for addon in "${requested[@]}"; do
        [ -n "$addon" ] || continue
        grep -Fxq -- "$addon" <<<"${installed:-}" || missing+=("$addon")
    done
    (IFS=,; printf '%s\n' "${missing[*]}")
}

ADDON_ARGS=()
if [ -n "$ADDONS_LIST" ]; then
    MISSING_ADDONS=$(missing_addons "$ADDONS_LIST")
    if [ -n "$MISSING_ADDONS" ]; then
        ADDON_ARGS=(-i "$MISSING_ADDONS")
    fi
fi

case "$1" in
    -- | odoo)
        shift
        if [[ "$1" == "scaffold" ]] ; then
            exec python3 /opt/odoo/odoo-bin --config /etc/odoo/odoo.conf "$@"
        else
            exec python3 /opt/odoo/odoo-bin --config /etc/odoo/odoo.conf \
                --without-demo=all "${ADDON_ARGS[@]}" -d "${ODOO_DB_NAME}" "${DB_ARGS[@]}" "$@"
        fi
        ;;
    -*)
        exec python3 /opt/odoo/odoo-bin --config /etc/odoo/odoo.conf \
            --without-demo=all "${ADDON_ARGS[@]}" -d "${ODOO_DB_NAME}" "$@" "${DB_ARGS[@]}"
        ;;
    *)
        exec "$@"
esac

exit 1
