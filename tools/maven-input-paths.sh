#!/usr/bin/env bash
# Canonical tracked-input boundary for the source-built Maven artifact graph.

srx_maven_input_paths() {
  case "${ENABLE_ORTHANC:-true}" in
    true|false) ;;
    *) echo "ERROR: ENABLE_ORTHANC must be true or false" >&2; return 2 ;;
  esac

  SRX_MAVEN_INPUT_PATHS=(
    pom.xml .mvn
    deploy/application-component-lock.json
    deploy/build/maven-artifacts.Dockerfile deploy/build/docker-bake.hcl
    deploy/eip-mysql-reconcile.sh
    deploy/keycloak-db-reconcile.sh
    deploy/branding
    deploy/config/orthanc/permissions.json
    deploy/compose/zz-orthanc.conf.template
    tools/collect-runtime-artifacts.sh
    tools/export-maven-build-context.sh
    tools/maven-cache-lineage.py
    tools/maven-input-paths.sh
    tools/maven-input-revision.sh
    tools/prepare-maven-incremental-outputs.sh
    tools/verify-openmrs-distro-provenance.sh
    tools/verify-openmrs-omod-outputs.sh
    platform integration reporting
    imaging/pom.xml
    erp/pom.xml erp/odoo-archive-lot-numbers erp/odoo-auto-rounding
    erp/odoo-initializer erp/odoo-sso-user-roles
    analytics/pom.xml analytics/ozone-analytics analytics/ozone-analytics-queries
    analytics/ozone-flink-jobs analytics/debezium-timestamp-converter
    lab/pom.xml
    ozone/pom.xml ozone/ozone ozone/ozone-demo-data
    ozone/ozone-docker-compose ozone/ozone-docker-embedded
    ':(exclude)platform/openmrs-core/Dockerfile'
    ':(exclude)platform/openmrs-core/Dockerfile.runtime'
    ':(exclude)platform/openmrs-core/startup.sh'
    ':(exclude)platform/openmrs-core/startup-init.sh'
    ':(exclude)platform/openmrs-core/startup-dev.sh'
    ':(exclude)platform/openmrs-core/wait-for-it.sh'
    # The Reference Application reactor consumes only its Maven POMs, distro
    # sources and frontend assembly descriptor/config.  Its image/runtime,
    # monitoring and imported release-workflow files have separate owners (or
    # are not assembled by this repository) and must not invalidate the Maven
    # artifact graph.
    ':(exclude)platform/openmrs-distro-referenceapplication/.github'
    ':(exclude)platform/openmrs-distro-referenceapplication/.dockerignore'
    ':(exclude)platform/openmrs-distro-referenceapplication/.gitignore'
    ':(exclude)platform/openmrs-distro-referenceapplication/Dockerfile'
    ':(exclude)platform/openmrs-distro-referenceapplication/PROVENANCE.md'
    ':(exclude)platform/openmrs-distro-referenceapplication/README.md'
    ':(exclude)platform/openmrs-distro-referenceapplication/certbot'
    ':(exclude)platform/openmrs-distro-referenceapplication/docker-compose-no-volumes.yml'
    ':(exclude)platform/openmrs-distro-referenceapplication/docker-compose.grafana.yml'
    ':(exclude)platform/openmrs-distro-referenceapplication/docker-compose.override.yml'
    ':(exclude)platform/openmrs-distro-referenceapplication/docker-compose.ssl.yml'
    ':(exclude)platform/openmrs-distro-referenceapplication/docker-compose.yml'
    ':(exclude)platform/openmrs-distro-referenceapplication/gateway'
    ':(exclude)platform/openmrs-distro-referenceapplication/monitoring'
    ':(exclude)platform/openmrs-distro-referenceapplication/tests'
    ':(exclude)platform/openmrs-distro-referenceapplication/frontend/Dockerfile'
    ':(exclude)platform/openmrs-distro-referenceapplication/frontend/config-core_demo.json'
    ':(exclude)platform/openmrs-distro-referenceapplication/frontend/nginx.conf'
    ':(exclude)platform/openmrs-distro-referenceapplication/frontend/spa-build-config.json'
    ':(exclude)platform/openmrs-distro-referenceapplication/frontend/startup.sh'
  )
  if [ "${ENABLE_ORTHANC:-true}" != true ]; then
    SRX_MAVEN_INPUT_PATHS+=(':(exclude)integration/eip-openmrs-orthanc')
  fi
}
