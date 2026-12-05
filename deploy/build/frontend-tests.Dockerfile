# syntax=docker/dockerfile:1.4
#--------------------------------------------
# Frontend test inventory - diagnostic only
#--------------------------------------------
# A parallel, isolated chain that runs the frontend test gates and nothing
# else. It never builds, packs, assembles or exports the production SPA, and
# it is deliberately not referenced by deploy/local-source-images.txt, so a
# complete release neither builds nor requires it.
#
# It exists because the production frontend image runs the gates as one step
# in a chain that aborts at the first failing gate. That is correct for a
# release gate and useless for taking an inventory: the run stops before the
# separately gated medical-supply and Angular suites are reached, and its
# output survives only as interleaved BuildKit log lines.
#
# This chain runs all three gates unconditionally, keeps a durable per-gate
# log, and exports the logs to the host. It intentionally exits zero even when
# tests fail - the verdict lives in summary.txt, and a non-zero exit would
# discard the very logs the run exists to produce.
#
# The install layer below mirrors the production dev stage on purpose. It is
# a deliberate copy rather than a shared base: keeping this chain isolated is
# worth more than removing ten duplicated lines, because it guarantees a
# diagnostic run can never perturb the release image's layers or cache.
FROM --platform=$BUILDPLATFORM node:22-alpine@sha256:c610fcdfb1d5b4740dd70c284ed3cb16bb857e0f7166196e36a5501df7a3aa32 AS tests

RUN apk add --no-cache chromium

RUN mkdir -p /workspace /out
WORKDIR /workspace

COPY --from=frontenddeps . .

RUN --mount=type=cache,id=srx-his-yarn-archives,target=/workspace/.yarn/cache,sharing=locked \
    corepack enable && HUSKY=0 yarn install --immutable

COPY --from=frontendsource . ./frontend-o3/
COPY --from=frontendbuild turbo.json ./turbo.json
COPY --from=frontendbuild tools ./tools/

# frontendsource and frontenddeps come from the same immutable snapshot, and
# frontenddeps already contains every workspace package manifest. The source
# overlay therefore does not change Yarn's graph; reuse the installed linker
# state instead of repeating an identical immutable install.

ARG SRX_FRONTEND_TEST_FILTER
ARG CACHE_BUST

RUN --mount=type=cache,id=srx-his-yarn-archives,target=/workspace/.yarn/cache,sharing=locked \
    --mount=type=cache,id=srx-his-turbo-cache,target=/workspace/.turbo/cache,sharing=locked \
    --mount=type=cache,id=srx-his-angular-cache,target=/workspace/frontend-o3/openmrs-esm-patient-chart/packages/esm-form-entry-app/.angular/cache,sharing=locked \
    cd /workspace && \
    test -f /workspace/node_modules/.yarn-state.yml && \
    PATH="/workspace/tools/turbo-bin:$PATH" \
      SRX_REAL_YARN=/usr/local/bin/yarn \
      SRX_FRONTEND_NODE_VERSION="$(node --version)" \
      SRX_FRONTEND_TEST_FILTER="$SRX_FRONTEND_TEST_FILTER" \
      sh /workspace/tools/run-frontend-test-inventory.sh /out

# Log stage: holds only the per-gate logs and summary. The runner also prints
# the summary to stdout, so the build log carries the verdict on its own; this
# image is how the full per-gate detail is retrieved, via `docker cp`.
FROM scratch AS export
COPY --from=tests /out /
