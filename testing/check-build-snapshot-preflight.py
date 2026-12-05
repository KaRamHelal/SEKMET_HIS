#!/usr/bin/env python3
"""Bind build preflight Git reads to the same lock as VPS source sync."""

from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
wrapper = (ROOT / "deploy/srx-compose.sh").read_text(encoding="utf-8")
release_state = (ROOT / "tools/release-state.py").read_text(encoding="utf-8")

assert (
    'SOURCE_SYNC_LOCK="${SRX_SOURCE_SYNC_LOCK:-$STATE_ROOT/source-sync.lock}"' in wrapper
    or 'SOURCE_SYNC_LOCK=/opt/srx-his-state/source-sync.lock' in wrapper
)

outer = wrapper.split(
    'if [ "$build_command" = true ] && [ "${SRX_BUILD_SNAPSHOT:-0}" != 1 ]; then',
    1,
)[1].split("\nfi\n", 1)[0]
markers = [
    'flock 6',
    'git -C "$REPO_ROOT" status --porcelain=v1 --untracked-files=all',
    'source_revision="$(git -C "$REPO_ROOT" rev-parse HEAD)"',
    'snapshot="$BUILD_WORKTREES/.snapshot"',
    'git -C "$snapshot" switch --detach "$source_revision"',
    'python3 "$snapshot/tools/application-component-graph.py" check',
    'flock -u 6',
    'bash "$snapshot/deploy/srx-compose.sh" "${build_args[@]}"',
]
positions = [outer.index(marker) for marker in markers]
assert positions == sorted(positions), f"unsafe build snapshot order: {positions}"
assert 'python3 "$REPO_ROOT/tools/application-component-graph.py" check' not in outer
assert 'worktree remove --force "$snapshot"' not in outer
assert 'SRX_BUILD_SNAPSHOT=REUSED source=$source_revision path=$snapshot' in outer
assert outer.count("run_release_step snapshot-cleanliness require_snapshot_clean") == 2
assert re.search(
    r'docker buildx bake \\\n\s+--allow=fs\.read="\$REPO_ROOT" \\\n'
    r'\s+--builder "\$BUILDX_BUILDER"',
    wrapper,
), "Buildx Bake lacks read-only access to the immutable source snapshot"

# Orthanc remains part of the normal build and deployment graph. Deployment
# test mode changes failure collection, not the requested/default selection.
assert ': "${ENABLE_ORTHANC:=true}"' in wrapper
assert ': "${ENABLE_ORTHANC:=false}"' not in wrapper

# One explicit mode travels through the same snapshot/build/deploy-release
# implementation. It never retries by omitting Orthanc and never makes the
# exact candidate acceptance-ineligible merely because collection is enabled.
assert "--deployment-test" in wrapper
assert 'SRX_DEPLOYMENT_TEST=1' in wrapper
assert 'SRX_DEPLOYMENT_TEST_LEDGER' in wrapper
assert 'development_keep_going_orthanc' not in wrapper
assert '--development-keep-going-orthanc' not in wrapper
assert 'orthanc-keep-going-fallback' not in wrapper
assert 'deploy-release "$candidate_release"' not in wrapper
assert wrapper.count('bash "$snapshot/deploy/srx-compose.sh" deploy-release-internal "$release_tag"') == 1
assert wrapper.count('bash "$deploy_snapshot/deploy/srx-compose.sh" deploy-release-internal "$deploy_release_id"') == 1
# Only build --skip-content (HIS-0020 D215) makes a release acceptance
# ineligible; deployment-test collection never does.
assert wrapper.count('SRX_RELEASE_ACCEPTANCE_ELIGIBLE=false') == 1
content_mode = wrapper[wrapper.index("apply_content_mode() {"):]
content_mode = content_mode[:content_mode.index("\n}\n")]
skip_branch = content_mode[:content_mode.index("  else\n")]
assert 'export SRX_RELEASE_ACCEPTANCE_ELIGIBLE=false' in skip_branch
deployment_test_block = wrapper[wrapper.index('if [ "$deployment_test" = true ]; then'):]
deployment_test_block = deployment_test_block[:deployment_test_block.index("\nfi\n")]
assert 'SRX_RELEASE_ACCEPTANCE_ELIGIBLE' not in deployment_test_block
deprojection = wrapper.index("run_deploy_release_step orthanc-service-deprojection")
convergence = wrapper.index(
    "run_deploy_release_step compose-convergence converge_release_compose",
    deprojection,
)
assert deprojection < convergence
assert "converge_release_compose()" in wrapper
assert "first_up_status=0" in wrapper
assert '"${orthanc_cleanup_compose[@]}" rm --stop --force' in wrapper
assert "eip-openmrs-orthanc orthanc orthanc-auth-service" in wrapper
assert "orthanc_cleanup_file_args+=(-f" in wrapper
assert wrapper.count("--remove-orphans") >= 2

# Development ineligibility is durable release evidence, not only a console
# warning, and Golden publication rejects it before any registry mutation.
assert '"acceptanceEligible": acceptance_eligible' in release_state
assert 'plan.get("acceptanceEligible", True)' in release_state

print(
    "BUILD_SNAPSHOT_PREFLIGHT=PASS source_sync_serialized=true "
    "graph_owner=snapshot persistent_worktree=true"
)
