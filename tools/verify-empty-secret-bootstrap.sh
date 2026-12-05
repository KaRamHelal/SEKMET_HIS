#!/usr/bin/env bash
# Prove that a full generated-secret rotation can only seed fresh app owners.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PROJECT=ozone-docker-compose

[ -f "$ROOT/deploy/srx-compose.sh" ] || {
  echo "SECRET_BOOTSTRAP_BOUNDARY=FAIL reason=live-repository-required root=$ROOT" >&2
  exit 78
}
[ "${SRX_DEPLOYMENT_SCOPE:-live}" = live ] || {
  echo "SECRET_BOOTSTRAP_BOUNDARY=FAIL reason=live-scope-required" >&2
  exit 78
}

containers="$(docker ps -aq --filter "label=com.docker.compose.project=$PROJECT" | wc -l)"
volumes="$(docker volume ls -q --filter "label=com.docker.compose.project=$PROJECT" | wc -l)"
networks="$(docker network ls -q --filter "label=com.docker.compose.project=$PROJECT" | wc -l)"
if [ "$containers" -ne 0 ] || [ "$volumes" -ne 0 ] || [ "$networks" -ne 0 ]; then
  echo "SECRET_BOOTSTRAP_BOUNDARY=FAIL reason=application-state-exists containers=$containers volumes=$volumes networks=$networks" >&2
  exit 79
fi

if [ -e "${SRX_STATE_ROOT:-/opt/srx-his-state}/active-release.env" ]; then
  echo "SECRET_BOOTSTRAP_BOUNDARY=FAIL reason=active-release-state-exists" >&2
  exit 79
fi

echo "SECRET_BOOTSTRAP_BOUNDARY=PASS application_state=absent"
