# syntax=docker/dockerfile:1.7
FROM docker:27.5.1-cli@sha256:851f91d241214e7c6db86513b270d58776379aacc5eb9c4a87e5b47115e3065c AS docker-cli

FROM maven:3.9.16-eclipse-temurin-17@sha256:a8746f15d5bb26b5b8bacb056cc76211553850f4c71d16aff845cfa004cbc197 AS maven-test-toolchain

RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 rsync unzip \
    && rm -rf /var/lib/apt/lists/*

COPY --from=docker-cli /usr/local/bin/docker /usr/local/bin/docker
# Flink tests run compose locally; Testcontainers' own compose helper image is too old for Docker 29.
COPY --from=docker-cli /usr/local/libexec/docker/cli-plugins/docker-compose /usr/local/libexec/docker/cli-plugins/docker-compose

FROM maven-test-toolchain AS reactor

WORKDIR /input
COPY . .

ARG SRX_MAVEN_INPUT_REVISION
RUN test -n "$SRX_MAVEN_INPUT_REVISION"
# SRX_MAVEN_TEST_MODE:
#   package (default) -DskipTests. Test sources compile and attached test JARs
#           are published, but Surefire/Failsafe test execution is skipped.
#   run     Rejected here. Docker-backed tests execute through the existing
#           deploy/srx-compose.sh exact-snapshot diagnostic boundary, never in
#           a BuildKit RUN without a Docker daemon.
#
# `-Dmaven.test.skip=true` is prohibited. Maven Jar Plugin binds that property
# to skipping test-JAR generation, while many modules in this reactor consume
# sibling test JARs even when test execution is disabled. There is no weaker
# compile alias: `package` is the one non-executing artifact contract.
#
# SRX_MAVEN_THREADS:
#   Module-level production parallelism. T4 is the standard release default
#   across every reactor mode.
#
#   Before Shade unification, -T 4 was pathological: a 25.7-minute serial
#   baseline became a 42-minute stalled run dominated by repeated
#   dependency-reduced-pom.xml writes in the shaded EIP modules.
#
#   The old mixed Shade versions were fixed separately. The next T4 candidate
#   instead exposed Maven Resolver named-lock timeouts. Maven 3.9.16 carries
#   Resolver 1.9.27; parallel candidates enable lock-owner diagnostics while
#   retaining Resolver's real lock factory, mapper and timeout. A complete T4
#   and a cold T6 subsequently passed; T4 is kept as the balanced default.
#   Test isolation, fixed-port and shared-state defects are repaired in their
#   owning tests rather than hidden by serial reactor execution. Warned
#   non-thread-safe mojos remain recorded residual risk rather than being
#   treated as repaired by concurrency alone.
# The persistent Maven worktree deliberately retains module targets for
# compilation cache reuse. The Ozone distro target is different: its Ant
# assembly copies and renames content-package directories in place, so an
# The preparation script resets only packaging outputs that cannot be safely
# updated in place. Compiled module targets and dependency caches remain.
ARG SRX_MAVEN_TEST_MODE=package
ARG SRX_MAVEN_THREADS=4
ARG ENABLE_ORTHANC=false
# The imported reference-application parent keeps its configuration and
# frontend distributions behind profiles. They must participate in this
# reactor: Ozone depends on their ZIPs, and otherwise Maven silently resolves
# the same-version published ZIPs instead of artifacts built from this tree.
RUN --mount=type=cache,id=srx-his-maven-repository,target=/root/.m2,sharing=locked \
    --mount=type=cache,id=srx-his-maven-worktree-v1,target=/work,sharing=locked \
    mvn --version \
    && java -version \
    && find "$MAVEN_HOME/lib" -maxdepth 1 -type f -name 'maven-resolver-*.jar' \
      -printf 'resolver-jar=%f\n' | sort \
    && \
    case "$SRX_MAVEN_TEST_MODE" in \
      package) srx_test_flags='-DskipTests'; srx_package_flags='-Dformatter.skip=true -Dimpsort.skip=true'; srx_threads="$SRX_MAVEN_THREADS" ;; \
      run) echo 'ERROR: Maven test mode runs through deploy/srx-compose.sh outside BuildKit' >&2; exit 2 ;; \
      *) echo "ERROR: SRX_MAVEN_TEST_MODE must be package or run" >&2; exit 2 ;; \
    esac \
    && if [ "$srx_threads" != 4 ]; then echo 'ERROR: every Maven reactor mode must use T4' >&2; exit 2; fi \
    && srx_resolver_flags='' \
    && if [ "$srx_threads" -gt 1 ]; then \
      srx_resolver_flags='-Daether.named.diagnostic.enabled=true'; \
    fi \
    && srx_profiles='distro,frontend' \
    && case "$ENABLE_ORTHANC" in false) ;; true) srx_profiles="$srx_profiles,orthanc" ;; *) echo 'ENABLE_ORTHANC must be true or false' >&2; exit 2 ;; esac \
    && echo "reactor: test_mode=$SRX_MAVEN_TEST_MODE threads=$srx_threads profiles=$srx_profiles resolver_diagnostics=$([ "$srx_threads" -gt 1 ] && echo enabled || echo disabled)" \
    && python3 /input/tools/maven-cache-lineage.py migrate /work \
      --test-mode "$SRX_MAVEN_TEST_MODE" --profiles "$srx_profiles" \
    && rsync -rlpgoD --checksum --delete \
      --exclude='target/' --exclude='node_modules/' --exclude='node/' \
      --exclude='.srx-maven-input-revision' /input/ /work/ \
    && bash /work/tools/prepare-maven-incremental-outputs.sh \
      /work prepare "$SRX_MAVEN_TEST_MODE" "$srx_profiles" /work/.srx-maven-selected-projects \
    && cd /work \
    && srx_projects="$(paste -sd, /work/.srx-maven-selected-projects)" \
    && test -n "$srx_projects" \
    && if grep -Fxq '@full' /work/.srx-maven-selected-projects; then \
         srx_project_args=''; echo 'MAVEN_REACTOR_SCOPE=FULL reason=unseeded-or-invalid-lineage'; \
       else \
         srx_project_args="-pl $srx_projects -am"; \
         echo "MAVEN_REACTOR_SCOPE=SELECTIVE projects=$(wc -l < /work/.srx-maven-selected-projects)"; \
       fi \
    && srx_maven_status=0 \
    && { mvn -B -T "$srx_threads" --fail-at-end -P "$srx_profiles" $srx_project_args $srx_test_flags -Darchetype.test.skip=true $srx_resolver_flags --no-transfer-progress \
        -Dproject.build.sourceEncoding=UTF-8 $srx_package_flags \
        -Djacoco.skip=true -Dmaven.javadoc.skip=true -Dmaven.source.skip=true \
        -Dspotless.check.skip=true -Dspotless.apply.skip=true -Dlicense.skip=true \
        -Dsrx.source.revision="$SRX_MAVEN_INPUT_REVISION" install \
        || srx_maven_status=$?; } \
    && if [ "$srx_maven_status" -ne 0 ]; then \
      echo "MAVEN_REACTOR=FAIL status=$srx_maven_status" >&2; \
      exit "$srx_maven_status"; \
    fi \
    && bash tools/verify-openmrs-omod-outputs.sh /work \
    && bash tools/verify-openmrs-distro-provenance.sh /work \
    && bash tools/prepare-maven-incremental-outputs.sh /work finalize \
    && bash tools/collect-runtime-artifacts.sh \
      /work /runtime "$SRX_MAVEN_INPUT_REVISION"

# Release stamping is deliberately after compilation. A new Git revision with
# identical Maven inputs reuses the reactor layer and changes only this bundle.
ARG SRX_SOURCE_REVISION
RUN test -n "$SRX_SOURCE_REVISION" \
    && printf '%s\n' "$SRX_SOURCE_REVISION" > /runtime/SOURCE_REVISION \
    && cd /runtime \
    && find . -type f ! -name SHA256SUMS -print0 \
      | sort -z \
      | xargs -0 sha256sum > SHA256SUMS

FROM scratch AS runtime-artifacts
COPY --from=reactor /runtime /
