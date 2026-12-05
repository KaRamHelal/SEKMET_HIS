# syntax=docker/dockerfile:1.4
#--------------------------------------------
# Dev Stage - Assembles and Builds Frontend
#--------------------------------------------
# Ozone's own build resolves all 45 O3 sub-apps from the npm registry by
# published version - the workspace at frontend-o3/ (source for every one of
# them, imported and pinned) never gets touched. This build stage builds
# that workspace and packs it into local tarballs instead; see
# tools/pack-frontend-modules.mjs for why (and why not a local registry or a
# runtime import-map override - neither reaches the production `assemble`/
# `build` commands this stage runs). The `openmrs` CLI itself is also built
# from frontend-o3/openmrs-esm-core rather than npm-fetched by version - once
# the workspace is built, `node_modules/.bin/openmrs` (materialized by Yarn's
# node-modules linker) *is* the locally-built tool, so there is no separate
# install step for it either.
FROM --platform=$BUILDPLATFORM node:22-alpine@sha256:c610fcdfb1d5b4740dd70c284ed3cb16bb857e0f7166196e36a5501df7a3aa32 AS dev

RUN apk add --no-cache chromium

RUN mkdir -p /workspace /app
WORKDIR /workspace

# Install from the wrapper-generated, manifest-only context first. This layer
# changes only when a workspace package manifest or the root Yarn config/lock
# changes; the archive cache mount avoids a registry refetch when it does.
COPY --from=frontenddeps . .

# HUSKY=0: several imported packages' own postinstall runs "husky install",
# which assumes .git sits at that package's own directory - true when it was
# an independent repo, false now that .git is at this workspace's root.
# HUSKY=0 is husky's own documented way to skip git-hook setup at install time
# (no package.json edits needed - only skipping a hook step the image build
# does not need).
RUN --mount=type=cache,id=srx-his-yarn-archives,target=/workspace/.yarn/cache,sharing=locked \
    corepack enable && HUSKY=0 yarn install --immutable

# This guard proves the Turbo input boundary itself. It depends on the root
# Turbo policy, its fixture and the installed Turbo version, not on application
# source. Keep it before the source overlay so an ordinary MFE edit reuses the
# completed proof instead of installing a temporary fixture and calculating
# the same six dry-run graphs again.
COPY --from=frontendbuild turbo.json ./turbo.json
COPY --from=frontendbuild tools/test-frontend-task-cache-scope.sh ./tools/test-frontend-task-cache-scope.sh
RUN SRX_REAL_YARN=/usr/local/bin/yarn \
      sh /workspace/tools/test-frontend-task-cache-scope.sh \
      /workspace/node_modules/.bin/turbo

# Overlay application source only after dependency linking, so routine source
# and branding changes preserve the expensive install layer.
COPY --from=frontendsource . ./frontend-o3/
COPY --from=frontendbuild turbo.json ./turbo.json
COPY --from=frontendbuild tools ./tools/

WORKDIR /app
COPY spa-assemble-config.json .
COPY spa-build-config.json .

ARG SRX_FRONTEND_TASK_CACHE_PROBE=stable
ARG SRX_FRONTEND_TEST_FILTER
ARG SRX_FRONTEND_SKIP_TESTS=false
ARG CACHE_BUST

# The dependency context already contains the exact root and workspace package
# manifests copied from this same immutable snapshot. Overlaying source does
# not change Yarn's workspace view, so repeating `yarn install` here only
# relinks the same dependency graph. The generated node_modules state from the
# content-addressed install layer remains authoritative. Yarn's package script
# runner cannot locate these imported workspaces in its generated linker map.
# Run the same declared package scripts through npm's workspace runner, exactly
# as tools/turbo-bin/yarn already does for every Turbo task. Yarn remains the
# only installer and lock authority; npm never resolves or installs anything.
# Keep the post-overlay operations in one step. This does not sacrifice
# source-level reuse: the source COPY already invalidated every former
# downstream layer. The Turbo mount retains per-workspace build output.
# Chromium and all test tooling remain in this dev stage.
#
# These two applications were restored to the production SPA after previously
# being excluded with LegacyUI. Their behavioral suites run before the complete
# Turbo graph so a package that merely bundles cannot masquerade as working.
# Turbo excludes esm-core's recursive aggregate script because its leaf
# workspaces are already graph tasks. Both failures and dependent cancellations
# fail this image step.
#
# Not node_modules/.bin/openmrs: Yarn materialises bin entries at install time,
# before the locally-built CLI's dist/cli.js exists. run-openmrs-cli.mjs asks
# Yarn for the workspace location and executes the built CLI directly.
#
# The Angular cache mount is scoped to esm-form-entry-app because it is the one
# workspace still built by `ng build` (webpack + AOT) rather than rspack or swc,
# and it costs 11-17 minutes of every cold graph on its own. Turbo caches that
# task all-or-nothing; Angular's own cache makes a Turbo *miss* incremental
# instead of from scratch. It is only useful when persisted, hence the mount:
# the CLI resolves `cache.path` from angular.json against that package root, and
# .angular is already gitignored so it never enters Turbo's task inputs.
RUN --mount=type=cache,id=srx-his-yarn-archives,target=/workspace/.yarn/cache,sharing=locked \
    --mount=type=cache,id=srx-his-turbo-cache,target=/workspace/.turbo/cache,sharing=locked \
    --mount=type=cache,id=srx-his-angular-cache,target=/workspace/frontend-o3/openmrs-esm-patient-chart/packages/esm-form-entry-app/.angular/cache,sharing=locked \
    cd /workspace && \
    test -f /workspace/node_modules/.yarn-state.yml && \
    node /workspace/tools/check-workspaces.mjs && \
    node /workspace/tools/check-nesting-path-assumptions.mjs && \
    node /workspace/tools/check-disabled-tests.mjs /workspace/frontend-o3 && \
    PATH="/workspace/tools/turbo-bin:$PATH" \
      SRX_REAL_YARN=/usr/local/bin/yarn \
      SRX_FRONTEND_NODE_VERSION="$(node --version)" \
      SRX_FRONTEND_TEST_FILTER="$SRX_FRONTEND_TEST_FILTER" \
      SRX_FRONTEND_SKIP_TESTS="$SRX_FRONTEND_SKIP_TESTS" \
      sh /workspace/tools/run-frontend-test-gates.sh && \
    test -n "$SRX_FRONTEND_TASK_CACHE_PROBE" && \
    PATH="/workspace/tools/turbo-bin:$PATH" \
      SRX_REAL_YARN=/usr/local/bin/yarn \
      SRX_FRONTEND_NODE_VERSION="$(node --version)" \
      npm run build:frontend && \
    node /workspace/tools/pack-frontend-modules.mjs \
      --root /workspace \
      --spa-config /app/spa-assemble-config.json \
      --out-dir /app/tarballs \
      --rewritten-config /app/spa-assemble-config.local.json && \
    cd /app && \
    node /workspace/tools/run-openmrs-cli.mjs --root /workspace -- \
      assemble --manifest --mode config --config spa-assemble-config.local.json --target ./spa && \
    node /workspace/tools/run-openmrs-cli.mjs --root /workspace -- \
      build --build-config spa-build-config.json --target ./spa && \
    test -f ./spa/index.html

#--------------------------------------------
# Runtime Stage - Published Image
#--------------------------------------------
FROM nginx:1.31-alpine@sha256:db35bfc6b2951e7f8a72db5db120288c127ffaeeb4a6d4b95a26fead017d5913

RUN apk update && \
    apk upgrade && \
    # add more utils for sponge and envsubst
    apk add --no-cache moreutils

# clear any default files installed by nginx
RUN rm -rf /usr/share/nginx/html/*

COPY startup.sh /usr/local/bin/startup.sh
RUN chmod +x /usr/local/bin/startup.sh

COPY nginx.conf /etc/nginx/nginx.conf

COPY --from=dev /app/spa /usr/share/nginx/html
COPY config-core_demo.json /usr/share/nginx/html

CMD ["/usr/local/bin/startup.sh"]
