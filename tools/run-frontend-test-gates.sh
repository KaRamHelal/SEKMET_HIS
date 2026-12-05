#!/usr/bin/env sh
# Keep the production frontend build's test policy in one auditable boundary.
# Comprehensive suites belong to the independent frontend-tests target. An
# explicit false is retained only for intentional diagnosis of the old coupled
# path; ordinary production candidate formation defaults to skipping them.
set -eu

case "${SRX_FRONTEND_SKIP_TESTS:-true}" in
  false)
    npm run test:frontend
    npm --workspace=@mekomsolutions/esm-patient-medical-supply-orders-app \
      run test -- --runInBand
    CHROME_BIN=/usr/bin/chromium-browser \
      npm --workspace=@openmrs/esm-form-entry-app run test -- \
      --browsers=ChromeHeadlessNoSandbox
    ;;
  true)
    if [ -n "${SRX_FRONTEND_TEST_FILTER:-}" ]; then
      echo "ERROR: SRX_FRONTEND_SKIP_TESTS=true cannot be combined with SRX_FRONTEND_TEST_FILTER" >&2
      exit 2
    fi
    echo "SRX_FRONTEND_TESTS=SKIPPED_BY_PRODUCTION_BUILD_POLICY"
    ;;
  *)
    echo "ERROR: SRX_FRONTEND_SKIP_TESTS must be 'true' or 'false'" >&2
    exit 2
    ;;
esac
