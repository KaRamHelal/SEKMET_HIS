#!/usr/bin/env bash
# Reconcile OpenMRS and active D20 EIP databases on cold or warm MariaDB volumes.
set -euo pipefail

: "${MYSQL_HOST:?missing MYSQL_HOST}"
: "${MYSQL_ROOT_PASSWORD:?missing MYSQL_ROOT_PASSWORD}"

reconcile_values() {
  local label=$1 db=$2 user=$3 password=$4

  [ -n "$db" ] && [ -n "$user" ] && [ -n "$password" ] || {
    echo "missing database variables for $label" >&2
    return 2
  }
  [[ "$db" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]] || { echo "unsafe database name: $db" >&2; return 2; }
  [[ "$user" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]] || { echo "unsafe database user: $user" >&2; return 2; }
  [[ "$password" =~ ^[A-Za-z0-9]+$ ]] || { echo "database password must use canonical OpenBao alphanumeric format" >&2; return 2; }

  mariadb --protocol=tcp --host="$MYSQL_HOST" --user=root --password="$MYSQL_ROOT_PASSWORD" <<SQL
CREATE DATABASE IF NOT EXISTS \`$db\` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS '$user'@'%' IDENTIFIED BY '$password';
ALTER USER '$user'@'%' IDENTIFIED BY '$password';
CREATE USER IF NOT EXISTS '$user'@'localhost' IDENTIFIED BY '$password';
ALTER USER '$user'@'localhost' IDENTIFIED BY '$password';
GRANT ALL PRIVILEGES ON \`$db\`.* TO '$user'@'%';
GRANT ALL PRIVILEGES ON \`$db\`.* TO '$user'@'localhost';
FLUSH PRIVILEGES;
SQL
  echo "MYSQL_DB_RECONCILE=PASS route=$label database=$db user=$user"
}

reconcile_eip() {
  local suffix=$1 db_var="EIP_DB_NAME_${1}" user_var="EIP_DB_USER_${1}" password_var="EIP_DB_PASSWORD_${1}"
  reconcile_values "$suffix" "${!db_var:-}" "${!user_var:-}" "${!password_var:-}"
}

reconcile_values OPENMRS "${OPENMRS_DB_NAME:-}" "${OPENMRS_DB_USER:-}" "${OPENMRS_DB_PASSWORD:-}"
reconcile_eip ODOO
reconcile_eip SENAITE
case "${ENABLE_ORTHANC:-true}" in
  true) reconcile_eip ORTHANC ;;
  false) ;;
  *) echo "ENABLE_ORTHANC must be true or false" >&2; exit 2 ;;
esac
