variable "REPO_ROOT" {
  default = "."
}

variable "SRX_RELEASE_TAG" {
  default = "development"
}

variable "SRX_SOURCE_REVISION" {
  default = "unknown"
}

variable "SRX_MAVEN_INPUT_REVISION" {
  default = "unknown"
}

variable "SRX_MAVEN_SOURCE_CONTEXT" {
  default = "."
}

variable "SRX_RUNTIME_ARTIFACTS_CONTEXT" {
  default = "."
}

variable "SRX_MAVEN_TEST_MODE" {
  default = "package"
}

variable "SRX_MAVEN_THREADS" {
  # T4 is the standard release reactor parallelism across all modes.
  default = "4"
}

variable "SRX_FRONTEND_DEPS_CONTEXT" {
  default = "."
}

variable "SRX_FRONTEND_BUILD_CONTEXT" {
  default = "."
}

variable "SRX_FRONTEND_TEST_FILTER" {
  default = ""
}

variable "ENABLE_ORTHANC" {
  default = "false"
}

group "source-dag" {
  targets = [
    "runtime-artifacts", "openmrs", "eip-client", "fhir-odoo", "demo-data",
    "senaite-base", "senaite", "analytics", "analytics-connect",
    "analytics-connect-setup", "superset"
  ]
}

group "source-dag-with-orthanc" {
  targets = [
    "runtime-artifacts", "openmrs", "eip-client", "fhir-odoo", "demo-data",
    "senaite-base", "senaite", "analytics", "analytics-connect",
    "analytics-connect-setup", "superset", "orthanc", "orthanc-auth-service"
  ]
}

target "runtime-artifacts" {
  context    = "${SRX_MAVEN_SOURCE_CONTEXT}"
  dockerfile = "deploy/build/maven-artifacts.Dockerfile"
  target     = "runtime-artifacts"
  args = {
    SRX_MAVEN_INPUT_REVISION = "${SRX_MAVEN_INPUT_REVISION}"
    SRX_SOURCE_REVISION      = "${SRX_SOURCE_REVISION}"
    SRX_MAVEN_TEST_MODE      = "${SRX_MAVEN_TEST_MODE}"
    SRX_MAVEN_THREADS        = "${SRX_MAVEN_THREADS}"
    ENABLE_ORTHANC           = "${ENABLE_ORTHANC}"
  }
  tags = ["srx-his/runtime-artifacts:${SRX_RELEASE_TAG}"]
  labels = {
    "org.opencontainers.image.revision" = "${SRX_SOURCE_REVISION}"
  }
}

target "openmrs" {
  context    = "${REPO_ROOT}/platform/openmrs-core"
  dockerfile = "Dockerfile.runtime"
  contexts = {
    artifacts = "target:runtime-artifacts"
  }
  tags = ["srx-his/openmrs:${SRX_RELEASE_TAG}"]
  labels = {
    "org.opencontainers.image.revision" = "${SRX_SOURCE_REVISION}"
  }
}

# Scoped release rebuilds reuse the immutable runtime-artifacts image seeded
# from the complete active release. Full `source-dag` builds continue to use
# target:runtime-artifacts above and therefore rebuild the complete reactor.
target "openmrs-runtime" {
  context    = "${REPO_ROOT}/platform/openmrs-core"
  dockerfile = "Dockerfile.runtime"
  contexts = {
    artifacts = "${SRX_RUNTIME_ARTIFACTS_CONTEXT}"
  }
  tags = ["srx-his/openmrs:${SRX_RELEASE_TAG}"]
  labels = {
    "org.opencontainers.image.revision" = "${SRX_SOURCE_REVISION}"
  }
}

target "eip-client" {
  context = "${REPO_ROOT}/integration/eip-client"
  contexts = {
    artifacts = "target:runtime-artifacts"
  }
  tags = ["srx-his/eip-client:${SRX_RELEASE_TAG}"]
  labels = {
    "org.opencontainers.image.revision" = "${SRX_SOURCE_REVISION}"
  }
}

target "fhir-odoo" {
  context = "${REPO_ROOT}/integration/fhir-odoo"
  contexts = {
    artifacts = "target:runtime-artifacts"
  }
  tags = ["srx-his/fhir-odoo:${SRX_RELEASE_TAG}"]
  labels = {
    "org.opencontainers.image.revision" = "${SRX_SOURCE_REVISION}"
  }
}

target "demo-data" {
  context = "${REPO_ROOT}/ozone/ozone-demo-data"
  contexts = {
    artifacts = "target:runtime-artifacts"
  }
  tags = ["srx-his/demo-data:${SRX_RELEASE_TAG}"]
  labels = {
    "org.opencontainers.image.revision" = "${SRX_SOURCE_REVISION}"
  }
}

target "senaite-base" {
  context = "${REPO_ROOT}/lab/senaite-docker/senaite"
  contexts = {
    ploneinitializer      = "${REPO_ROOT}/lab/plone.initializer"
    senaiteindexer        = "${REPO_ROOT}/lab/senaite.indexer"
    senaitemonkeypatches  = "${REPO_ROOT}/lab/senaite.monkeypatches"
    senaitecore           = "${REPO_ROOT}/lab/senaite.core"
    senaitelims           = "${REPO_ROOT}/lab/senaite.lims"
    senaiteapplisting     = "${REPO_ROOT}/lab/senaite.app.listing"
    senaiteappspotlight   = "${REPO_ROOT}/lab/senaite.app.spotlight"
    senaiteappsupermodel  = "${REPO_ROOT}/lab/senaite.app.supermodel"
    senaiteimpress        = "${REPO_ROOT}/lab/senaite.impress"
    senaitejsonapi        = "${REPO_ROOT}/lab/senaite.jsonapi"
  }
  tags = ["srx-his/senaite-base:${SRX_RELEASE_TAG}"]
  labels = {
    "org.opencontainers.image.revision" = "${SRX_SOURCE_REVISION}"
  }
}

target "senaite" {
  context = "${REPO_ROOT}/lab/senaite-docker/senaite-sso"
  contexts = {
    senaitebase            = "target:senaite-base"
    ftwoidcauth             = "${REPO_ROOT}/lab/ftw.oidcauth"
    senaitemonkeypatches    = "${REPO_ROOT}/lab/senaite.monkeypatches"
  }
  tags = ["srx-his/senaite:${SRX_RELEASE_TAG}"]
  labels = {
    "org.opencontainers.image.revision" = "${SRX_SOURCE_REVISION}"
  }
}

target "orthanc-auth-service" {
  context    = "${REPO_ROOT}/imaging/orthanc-auth-service/sources"
  dockerfile = "Dockerfile.orthanc-auth-service"
  tags = ["srx-his/orthanc-auth-service:${SRX_RELEASE_TAG}"]
  labels = {
    "org.opencontainers.image.revision" = "${SRX_SOURCE_REVISION}"
  }
}

target "orthanc-runner-base" {
  context    = "${REPO_ROOT}/imaging/orthanc-builder/docker/orthanc"
  dockerfile = "Dockerfile.runner-base"
  tags       = ["srx-his/orthanc-runner-base:${SRX_RELEASE_TAG}"]
}

target "orthanc-builder-base" {
  context    = "${REPO_ROOT}/imaging/orthanc-builder/docker/orthanc"
  dockerfile = "Dockerfile.builder-base"
  contexts = {
    orthancrunnerbase = "target:orthanc-runner-base"
  }
  tags = ["srx-his/orthanc-builder-base:${SRX_RELEASE_TAG}"]
}

target "orthanc-wasm-builder" {
  context    = "${REPO_ROOT}/imaging/orthanc-wasm-builder/wasm-builder"
  dockerfile = "Dockerfile"
  contexts = {
    emsdk = "${REPO_ROOT}/imaging/emsdk"
  }
  tags       = ["srx-his/orthanc-wasm-builder:${SRX_RELEASE_TAG}"]
}

target "orthanc" {
  context    = "${REPO_ROOT}/imaging/orthanc-builder/docker/orthanc"
  dockerfile = "Dockerfile"
  target     = "orthanc-no-vcpkg"
  contexts = {
    orthancrunnerbase     = "target:orthanc-runner-base"
    orthancbuilderbase    = "target:orthanc-builder-base"
    orthancwasmbuilder    = "target:orthanc-wasm-builder"
    orthanccore           = "${REPO_ROOT}/imaging/orthanc-core"
    orthancgdcm           = "${REPO_ROOT}/imaging/orthanc-gdcm"
    orthancdicomweb       = "${REPO_ROOT}/imaging/orthanc-dicomweb"
    orthancwsi            = "${REPO_ROOT}/imaging/orthanc-wsi"
    orthancauthorization  = "${REPO_ROOT}/imaging/orthanc-authorization"
    orthancneuro          = "${REPO_ROOT}/imaging/orthanc-neuro"
    orthancstl            = "${REPO_ROOT}/imaging/orthanc-stl"
    orthancexplorer2      = "${REPO_ROOT}/imaging/orthanc-explorer-2"
    orthancvolview        = "${REPO_ROOT}/imaging/orthanc-volview"
    orthancohif           = "${REPO_ROOT}/imaging/orthanc-ohif"
    orthancstone          = "${REPO_ROOT}/imaging/orthanc-stone-web-viewer"
    orthancworklists      = "${REPO_ROOT}/imaging/orthanc-worklists"
    ohifviewers           = "${REPO_ROOT}/imaging/ohif-viewers"
    volview               = "${REPO_ROOT}/imaging/volview"
    online3dviewer        = "${REPO_ROOT}/imaging/online3dviewer"
    threejs               = "${REPO_ROOT}/imaging/threejs"
  }
  args = {
    STABLE_OR_UNSTABLE              = "stable"
    ORTHANC_COMMIT_ID               = "b36046cb4d3ec9fbac36a02c6c8959e02da88d27"
    ORTHANC_GDCM_COMMIT_ID          = "b15ff195a779cbe123eba8b4689176adec81ff08"
    ORTHANC_DW_COMMIT_ID            = "224313c6c5da2103bbe98fe2955f6dc92e69c14c"
    ORTHANC_WSI_COMMIT_ID           = "0f6e1a37cf877decfe59b34c6497268bbe0495da"
    ORTHANC_POLICY_PLUGIN_REVISION  = "121d89eec59144110c112a6848a28caf2b6e7326"
    ORTHANC_NEURO_COMMIT_ID         = "10dd63ac633f3a02a606c3de4ef9257ecbc8eea3"
    ORTHANC_STONE_VIEWER_COMMIT_ID  = "e27c6103f9c09c980b89109f8acc982cb9137327"
    ORTHANC_OE2_COMMIT_ID           = "48c5be52eed6a31246a5800a381b0cd227274929"
    ORTHANC_OE2_VERSION             = "1.15.0"
    ORTHANC_VOLVIEW_COMMIT_ID       = "4a952f17f6012cfb7a8d46469f8fa56143d81ddf"
    ORTHANC_OHIF_COMMIT_ID          = "94f24c3ceec8583d9cfcd13ca8baa07054262ede"
    ORTHANC_STL_COMMIT_ID           = "2fa2c04ce1ac233ecf107ceb963e693fe5a9040a"
    ORTHANC_WORKLISTS_COMMIT_ID     = "631eba1590e20959ebc2ea82d696373e0e72af09"
  }
  tags = ["srx-his/orthanc:${SRX_RELEASE_TAG}"]
  labels = {
    "org.opencontainers.image.revision" = "${SRX_SOURCE_REVISION}"
  }
}

target "analytics" {
  context    = "${REPO_ROOT}/analytics/ozone-flink-jobs"
  dockerfile = "Dockerfile.runtime"
  contexts = {
    artifacts = "target:runtime-artifacts"
  }
  tags = ["srx-his/analytics:${SRX_RELEASE_TAG}"]
  labels = {
    "org.opencontainers.image.revision" = "${SRX_SOURCE_REVISION}"
  }
}

# Release-forming scoped Analytics rebuilds change only the runtime image and
# reuse the immutable Maven artifacts exported from the complete active release.
# Full source-dag builds continue to use the target:runtime-artifacts owner.
target "analytics-runtime" {
  context    = "${REPO_ROOT}/analytics/ozone-flink-jobs"
  dockerfile = "Dockerfile.runtime"
  contexts = {
    artifacts = "${SRX_RUNTIME_ARTIFACTS_CONTEXT}"
  }
  tags = ["srx-his/analytics:${SRX_RELEASE_TAG}"]
  labels = {
    "org.opencontainers.image.revision" = "${SRX_SOURCE_REVISION}"
  }
}

target "analytics-connect" {
  context    = "${REPO_ROOT}"
  dockerfile = "deploy/build/analytics-connect.Dockerfile"
  contexts = {
    artifacts = "target:runtime-artifacts"
  }
  tags = ["srx-his/analytics-connect:${SRX_RELEASE_TAG}"]
  labels = {
    "org.opencontainers.image.revision" = "${SRX_SOURCE_REVISION}"
  }
}

target "analytics-connect-setup" {
  context = "${REPO_ROOT}/analytics/ozone-flink-jobs/development/setup-connect"
  tags = ["srx-his/analytics-connect-setup:${SRX_RELEASE_TAG}"]
  labels = {
    "org.opencontainers.image.revision" = "${SRX_SOURCE_REVISION}"
  }
}

target "superset" {
  context    = "${REPO_ROOT}/analytics/apache-superset"
  dockerfile = "Dockerfile"
  target     = "srx-superset"
  contexts = {
    ssooverlay = "${REPO_ROOT}/analytics/superset-sso"
  }
  tags = ["srx-his/superset:${SRX_RELEASE_TAG}"]
  labels = {
    "org.opencontainers.image.revision" = "${SRX_SOURCE_REVISION}"
  }
}

# Diagnostic only, and deliberately outside the source-dag group and
# deploy/local-source-images.txt: a complete release neither builds nor
# requires it. It runs every frontend test gate without fail-fast and writes
# a durable per-gate log plus a summary printed to the build log. It never
# touches the release frontend image's layers or cache.
target "frontend-tests" {
  context    = "${REPO_ROOT}"
  dockerfile = "deploy/build/frontend-tests.Dockerfile"
  target     = "export"
  contexts = {
    frontendsource = "${REPO_ROOT}/frontend-o3"
    frontenddeps   = "${SRX_FRONTEND_DEPS_CONTEXT}"
    frontendbuild  = "${SRX_FRONTEND_BUILD_CONTEXT}"
  }
  args = {
    SRX_FRONTEND_TEST_FILTER = "${SRX_FRONTEND_TEST_FILTER}"
  }
  # An image rather than a local export: a local output writes outside the
  # bake file's directory, which BuildKit only permits under an explicit
  # fs.write escalation. The summary is printed to stdout by the runner, so
  # the build log already carries the verdict; `docker cp` from this image
  # retrieves the per-gate logs when the detail is needed.
  tags = ["srx-his/frontend-tests:${SRX_RELEASE_TAG}"]
}
