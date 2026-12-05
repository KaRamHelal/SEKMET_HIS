# Orthanc image build (SEKMET)

This tree holds the one SEKMET Orthanc image recipe, `docker/orthanc/`. The
image compiles Orthanc and every enabled plugin from the sibling `imaging/`
source roots against the Debian system libraries (HIS-0032), so each Orthanc
process links one DCMTK, OpenSSL and curl.

- Build it only through the release wrapper on the VPS
  (`bash deploy/srx-compose.sh build`); the bake definition is
  `deploy/build/docker-bake.hcl`. Never build it locally.
- `docker/orthanc/orthanc.json` is the only Orthanc configuration owner.
- Upstream's Windows, macOS, local-build and integration-test paths were purged
  (HIS-0032 D10); `release-notes-docker-images.md` is kept as upstream history.
- Architecture: `docs/architecture/radiology-pacs.md`. Provenance:
  `PROVENANCE.md`.
