# Superset SSO source and patch provenance

This directory is a complete offline build input. The Superset SSO image build
does not clone from GitHub and does not pull `mekomsolutions/superset-sso`.

## Immutable upstream inputs

- Apache Superset 4.0.1 is vendored separately at
  `analytics/apache-superset`, pinned to commit
  `3b8bc9b2bd9ee9c10de72bd39859d68676b255fa`.
- The public Mekom/Ozone SSO implementation is preserved byte-for-byte under
  `upstream/ozone-d091d71f49c12d1a34bc300e380b4cec9b090095/`, from
  `ozone-his/ozone-analytics` commit
  `d091d71f49c12d1a34bc300e380b4cec9b090095`.
- Mekom's later published compatibility image is pinned as
  `mekomsolutions/superset-sso:4.0.1-1.0.0` with Linux/amd64 manifest digest
  `sha256:b88e8b5b8fcedb61483a45fd67eadc01209b999c604208f13fd338ba32209fde`.
  Its three overlay files are preserved byte-for-byte under
  `upstream/oci-4.0.1-1.0.0/`.

The public `mekomsolutions/superset-docker` repository contains only a README.
The published image's `superset-init.sh` is byte-identical to the public Ozone
commit. Its later `security.py` and `superset_config.py` are not present in any
public Mekom or Ozone commit, so their immutable OCI bytes are retained here
instead of being reconstructed or silently attributed to public Git history.

`SOURCE.lock` records the source URLs and immutable identifiers.
`UPSTREAM.sha256` authenticates every vendored upstream file without network
access.

## SRX divergence

The exact upstream files are never edited. SRX changes live only in
`patches/`, and the image Dockerfile applies those patches to a temporary copy
of `upstream/oci-4.0.1-1.0.0/`. The `srx/` directory is a review fixture, not a
second authority: `tools/check-superset-sso-source.sh` reconstructs it from the
upstream bytes plus patches and fails on any difference.

This arrangement makes the source build reproducible if GitHub, Docker Hub, or
Mekom disappear while keeping every local behavior change explicit.

The SRX production patch adapts the retained overlay's Celery configuration to
the lowercase keys consumed by the pinned Superset 4.0.1/Celery 5.3.6 family
and assigns its Redis broker and result databases explicitly. Browser telemetry
is disabled separately in the pinned Apache frontend build input; it is not a
runtime override or a dependency on a live upstream service.

The SRX hospital-administrator patch creates one exact dashboard-author role
from named Superset permissions and the imported Analytics datasource grants.
It deliberately grants no SQL Lab, database connection, security, user/role,
dataset-definition or scheduled-report administration and is reconciled on
both cold and retained metadata databases.

The SRX single-provider sign-in patch sends an unauthenticated visit to a
deep link (a launcher desk, bookmark or shared chart) straight to the one
configured Keycloak provider with its `next` target, instead of stopping on
the provider chooser with an "Access is Denied" flash, and lets logout run
without a Superset session.

The SRX logout redirect patch returns logout to `LOGOUT_REDIRECT_URL`, the
Superset root that the identity reconciler registers as the only
`sekmet-analytics` post-logout redirect. Upstream returned to `/login/`,
which Keycloak rejects with "Invalid redirect uri", leaving the Keycloak
session open.
