#!/usr/bin/env python3
"""Bind the default Orthanc image to the Director-approved RC3 inventory."""

import csv
import json
import re

from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
DOCKERFILE = ROOT / "imaging/orthanc-builder/docker/orthanc/Dockerfile"
BUILDER = ROOT / "imaging/orthanc-builder/docker/orthanc/build-or-download.sh"
WORKLISTS_PLUGIN = ROOT / "imaging/orthanc-worklists/Plugin.cpp"
OHIF_VIEWERS = ROOT / "imaging/ohif-viewers"
VOLVIEW = ROOT / "imaging/volview"
VOLVIEW_APP = VOLVIEW / "src/components/App.vue"
VOLVIEW_DICOM_WEB_API = VOLVIEW / "src/core/dicom-web-api.ts"
VOLVIEW_FETCH = VOLVIEW / "src/utils/fetch.ts"
VOLVIEW_REQUEST_POOL = VOLVIEW / "src/core/streaming/requestPool.ts"
VOLVIEW_TOKEN = VOLVIEW / "src/utils/token.ts"
VOLVIEW_INDEX = VOLVIEW / "index.html"
VOLVIEW_VUETIFY = VOLVIEW / "src/plugins/vuetify.js"
OHIF_INDEX = OHIF_VIEWERS / "platform/app/public/html-templates/index.html"
OHIF_TAILWIND = OHIF_VIEWERS / "platform/ui/src/tailwind.css"
STONE_PDF_VIEWER = (
    ROOT
    / "imaging/orthanc-stone-web-viewer/Applications/StoneWebViewer/WebApplication/pdf-viewer.js"
)
ORTHANC_PROXY = ROOT / "deploy/compose/zz-orthanc.conf.template"
ORTHANC_CONFIG = (
    ROOT / "ozone/ozone/distro/configs/orthanc/initializer_config/orthanc.json"
)
SRX_COMPOSE = ROOT / "deploy/srx-compose.sh"
D20_RUNTIME_VERIFIER = ROOT / "tools/verify-d20-runtime.sh"
ORTHANC_EIP_POM = ROOT / "integration/eip-openmrs-orthanc/openmrs-orthanc/pom.xml"
BUILDER_BASE = ROOT / "imaging/orthanc-builder/docker/orthanc/Dockerfile.builder-base"
RUNNER_BASE = ROOT / "imaging/orthanc-builder/docker/orthanc/Dockerfile.runner-base"
WASM_BUILDER = ROOT / "imaging/orthanc-wasm-builder/wasm-builder/Dockerfile"
WASM_LSB_DOWNLOAD = (
    ROOT / "imaging/orthanc-wasm-builder/wasm-builder/download-lsb.sh"
)
ORTHANC_SERVER_CMAKE = ROOT / "imaging/orthanc-core/OrthancServer/CMakeLists.txt"
ORTHANC_COMPILER_CMAKE = (
    ROOT
    / "imaging/orthanc-core/OrthancFramework/Resources/CMake/Compiler.cmake"
)
ORTHANC_DICOM_TLS = (
    ROOT
    / "imaging/orthanc-core/OrthancFramework/Sources/DicomNetworking/Internals/DicomTls.cpp"
)
ORTHANC_INITIALIZATION = (
    ROOT / "imaging/orthanc-core/OrthancServer/Sources/OrthancInitialization.cpp"
)
ORTHANC_PROTOBUF_PATH_REWRITER = (
    ROOT
    / "imaging/orthanc-core/OrthancServer/Resources/PreventProtobufDirectoryLeaks.py"
)
DCMTK_CONFIGURATION = (
    ROOT
    / "imaging/orthanc-core/OrthancFramework/Resources/CMake/DcmtkConfigurationStatic-3.6.9.cmake"
)
E2FSPROGS_PATCH = (
    ROOT
    / "imaging/orthanc-core/OrthancFramework/Resources/Patches/e2fsprogs-1.47.4.patch"
)
AUTHORIZATION_CMAKE = ROOT / "imaging/orthanc-authorization/CMakeLists.txt"
AUTHORIZATION_PLUGIN = ROOT / "imaging/orthanc-authorization/Plugin/Plugin.cpp"
AUTHORIZATION_PERMISSION_PARSER = (
    ROOT / "imaging/orthanc-authorization/Plugin/PermissionParser.cpp"
)
NEURO_CMAKE = ROOT / "imaging/orthanc-neuro/CMakeLists.txt"
NEURO_FRAME_DECODER = (
    ROOT / "imaging/orthanc-neuro/Sources/Framework/IDicomFrameDecoder.cpp"
)
NEURO_UNIT_TEST_MAIN = (
    ROOT / "imaging/orthanc-neuro/Sources/UnitTestsSources/UnitTestsMain.cpp"
)
AUTH_SERVICE = (
    ROOT / "imaging/orthanc-auth-service/sources/Dockerfile.orthanc-auth-service"
)
AUTH_SERVICE_SOURCES = ROOT / "imaging/orthanc-auth-service/sources/orthanc_auth_service"
FRAMEWORK_SHARED = (
    ROOT / "imaging/orthanc-core/OrthancFramework/SharedLibrary/CMakeLists.txt"
)
STONE_PIXMAN_PATCH = (
    ROOT
    / "imaging/orthanc-stone-web-viewer/OrthancStone/Resources/CMake/PixmanConfiguration.patch"
)
VTK_CONFIGURATION = (
    ROOT / "imaging/orthanc-stl/Resources/CMake/LibVtkConfiguration.cmake"
)
VTK_PATCH = (
    ROOT
    / "imaging/orthanc-stl/Resources/CMake/vtk-7.1.1-upstream-warnings.patch"
)
STL_CMAKE = ROOT / "imaging/orthanc-stl/CMakeLists.txt"
STL_THREE_VIEWER = ROOT / "imaging/orthanc-stl/WebApplications/three.js"
STL_O3DV_VIEWER = ROOT / "imaging/orthanc-stl/WebApplications/o3dv.js"
WSI_VIEWER = ROOT / "imaging/orthanc-wsi/ViewerPlugin/WebApplication/viewer.js"
WSI_VIEWER_HTML = ROOT / "imaging/orthanc-wsi/ViewerPlugin/WebApplication/viewer.html"
OE2_PLUGIN = ROOT / "imaging/orthanc-explorer-2/Plugin/Plugin.cpp"
OE2_ORTHANC_API = (
    ROOT / "imaging/orthanc-explorer-2/WebApplication/src/orthancApi.js"
)
OE2_RESOURCE_BUTTON_GROUP = (
    ROOT
    / "imaging/orthanc-explorer-2/WebApplication/src/components/ResourceButtonGroup.vue"
)
ORTHANC_EIP_MAIN = (
    ROOT / "integration/eip-openmrs-orthanc/openmrs-orthanc/src/main"
)
BAKE = ROOT / "deploy/build/docker-bake.hcl"
BACKUP_CLI = (
    ROOT
    / "deploy/restic-compose-backup/src/restic_compose_backup/cli.py"
)
BACKUP_CONTAINERS = (
    ROOT
    / "deploy/restic-compose-backup/src/restic_compose_backup/containers.py"
)
BACKUP_COMPOSE = (
    ROOT / "ozone/ozone-docker-compose/docker-compose-backup.yml"
)
D20_COMPOSE = ROOT / "deploy/compose/docker-compose-d20.yml"
ORTHANC_COMPOSE = (
    ROOT / "ozone/ozone-docker-compose/docker-compose-orthanc.yml"
)
ORTHANC_EIP_COMPOSE = (
    ROOT
    / "ozone/ozone-docker-compose/docker-compose-eip-openmrs-orthanc.yml"
)
IMPORT_MANIFEST = ROOT / "import-manifest.csv"
IMPORT_EXECUTABLE_MODES = ROOT / "import-executable-modes.tsv"
PIN_SPEC = ROOT / "tools/pin-spec.txt"
COMPONENT_LOCK = ROOT / "deploy/application-component-lock.json"
STACK_CONTRACT = ROOT / "deploy/stack-contract.json"
LEGAL_SOURCES = ROOT / "deploy/branding/legal_sources/index.html"
DEAD_ORTHANC_ROOTS = (
    "imaging/orthanc-docker",
    "imaging/orthanc-java",
    "imaging/orthanc-aws-s3",
    "imaging/orthanc-indexer",
    "imaging/orthanc-mysql",
    "imaging/orthanc-odbc",
    "imaging/orthanc-postgresql",
    "imaging/orthanc-tcia",
    "imaging/orthanc-transfers",
    "imaging/orthanc-webviewer",
    "imaging/orthanc-stone-rt-sample",
    "imaging/pacs-integration",
    "imaging/openmrs-module-radiologyapp",
    "integration/eip-routes-ris",
)
EXPECTED_ORTHANC_SOURCES = {
    "imaging/orthanc-builder": ("ad1605f40f30c3f8577e88526ab973c916fc0e08", "26.9.1"),
    "imaging/orthanc-core": ("b36046cb4d3ec9fbac36a02c6c8959e02da88d27", "1.13.0"),
    "imaging/orthanc-authorization": ("121d89eec59144110c112a6848a28caf2b6e7326", "0.12.0"),
    "imaging/orthanc-dicomweb": ("224313c6c5da2103bbe98fe2955f6dc92e69c14c", "1.24"),
    "imaging/orthanc-explorer-2": ("48c5be52eed6a31246a5800a381b0cd227274929", "1.15.0"),
    "imaging/orthanc-stone-web-viewer": ("e27c6103f9c09c980b89109f8acc982cb9137327", "3.0+e27c6103f9c0"),
    "imaging/orthanc-ohif": ("94f24c3ceec8583d9cfcd13ca8baa07054262ede", "1.8"),
    "imaging/ohif-viewers": ("f6367c03c59ce2c70f159e99d6036b7f65def74a", "3.13.10"),
    "imaging/orthanc-wsi": ("0f6e1a37cf877decfe59b34c6497268bbe0495da", "4.0"),
    "imaging/orthanc-worklists": ("631eba1590e20959ebc2ea82d696373e0e72af09", "0.9.2"),
    "imaging/orthanc-stl": ("2fa2c04ce1ac233ecf107ceb963e693fe5a9040a", "1.4"),
    "imaging/orthanc-volview": ("4a952f17f6012cfb7a8d46469f8fa56143d81ddf", "1.3"),
    "imaging/volview": ("6c6cead61efea4fcc2305af3284304e6ae84ce26", "4.5.1"),
    "imaging/orthanc-gdcm": ("b15ff195a779cbe123eba8b4689176adec81ff08", "1.8"),
    "imaging/orthanc-neuro": ("10dd63ac633f3a02a606c3de4ef9257ecbc8eea3", "1.1"),
    "imaging/orthanc-auth-service": ("cb1368fc8f5f1dd38e23abdafe5c9f0a9aa31518", "26.8.1"),
}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(f"ORTHANC_BUILD_SCOPE_CONTRACT=FAIL {message}")


def malformed_unified_diff_hunks(patch: str) -> list[str]:
    """Return hunk headers whose declared old/new line counts are wrong."""
    lines = patch.splitlines()
    failures = []
    header = re.compile(
        r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(?: .*)?$"
    )
    index = 0
    while index < len(lines):
        match = header.match(lines[index])
        if match is None:
            index += 1
            continue

        expected_old = int(match.group(2) or "1")
        expected_new = int(match.group(4) or "1")
        actual_old = 0
        actual_new = 0
        hunk_header = lines[index]
        index += 1
        while index < len(lines):
            line = lines[index]
            if line.startswith(("@@ ", "diff ")):
                break
            if (
                line.startswith("--- ")
                and index + 1 < len(lines)
                and lines[index + 1].startswith("+++ ")
            ):
                break
            if line == r"\ No newline at end of file":
                index += 1
                continue
            if line.startswith(" "):
                actual_old += 1
                actual_new += 1
            elif line.startswith("-"):
                actual_old += 1
            elif line.startswith("+"):
                actual_new += 1
            else:
                break
            index += 1

        if (actual_old, actual_new) != (expected_old, expected_new):
            failures.append(
                f"{hunk_header} declares {expected_old}/{expected_new} "
                f"lines but contains {actual_old}/{actual_new}"
            )
    return failures


dockerfile = DOCKERFILE.read_text(encoding="utf-8")
builder = BUILDER.read_text(encoding="utf-8")
worklists_plugin = WORKLISTS_PLUGIN.read_text(encoding="utf-8")
builder_base = BUILDER_BASE.read_text(encoding="utf-8")
runner_base = RUNNER_BASE.read_text(encoding="utf-8")
wasm_builder = WASM_BUILDER.read_text(encoding="utf-8")
orthanc_server_cmake = ORTHANC_SERVER_CMAKE.read_text(encoding="utf-8")
orthanc_compiler_cmake = ORTHANC_COMPILER_CMAKE.read_text(encoding="utf-8")
orthanc_dicom_tls = ORTHANC_DICOM_TLS.read_text(encoding="utf-8")
orthanc_initialization = ORTHANC_INITIALIZATION.read_text(encoding="utf-8")
dcmtk_configuration = DCMTK_CONFIGURATION.read_text(encoding="utf-8")
e2fsprogs_patch = E2FSPROGS_PATCH.read_text(encoding="utf-8")
authorization_cmake = AUTHORIZATION_CMAKE.read_text(encoding="utf-8")
authorization_plugin = AUTHORIZATION_PLUGIN.read_text(encoding="utf-8")
authorization_permission_parser = AUTHORIZATION_PERMISSION_PARSER.read_text(
    encoding="utf-8"
)
neuro_cmake = NEURO_CMAKE.read_text(encoding="utf-8")
neuro_frame_decoder = NEURO_FRAME_DECODER.read_text(encoding="utf-8")
neuro_unit_test_main = NEURO_UNIT_TEST_MAIN.read_text(encoding="utf-8")
auth_service = AUTH_SERVICE.read_text(encoding="utf-8")
auth_service_sources = "\n".join(
    path.read_text(encoding="utf-8")
    for path in sorted(AUTH_SERVICE_SOURCES.rglob("*.py"))
)
framework_shared = FRAMEWORK_SHARED.read_text(encoding="utf-8")
stone_pixman_patch = STONE_PIXMAN_PATCH.read_text(encoding="utf-8")
volview_package = json.loads((VOLVIEW / "package.json").read_text(encoding="utf-8"))
volview_lock = json.loads((VOLVIEW / "package-lock.json").read_text(encoding="utf-8"))
volview_vite = (VOLVIEW / "vite.config.ts").read_text(encoding="utf-8")
volview_app = VOLVIEW_APP.read_text(encoding="utf-8")
volview_dicom_web_api = VOLVIEW_DICOM_WEB_API.read_text(encoding="utf-8")
volview_fetch = VOLVIEW_FETCH.read_text(encoding="utf-8")
volview_request_pool = VOLVIEW_REQUEST_POOL.read_text(encoding="utf-8")
volview_token = (
    VOLVIEW_TOKEN.read_text(encoding="utf-8") if VOLVIEW_TOKEN.exists() else ""
)
volview_index = VOLVIEW_INDEX.read_text(encoding="utf-8")
volview_vuetify = VOLVIEW_VUETIFY.read_text(encoding="utf-8")
ohif_index = OHIF_INDEX.read_text(encoding="utf-8")
ohif_tailwind = OHIF_TAILWIND.read_text(encoding="utf-8")
stone_pdf_viewer = STONE_PDF_VIEWER.read_text(encoding="utf-8")
orthanc_proxy = ORTHANC_PROXY.read_text(encoding="utf-8")
orthanc_config = ORTHANC_CONFIG.read_text(encoding="utf-8")
# HIS-0032 F44: system DCMTK's CharLS fork and GDCM's system CharLS 2 export
# the same JpegLs* symbols; GDCM decoding JPEG-LS crashes Orthanc.
gdcm_config = re.search(r'"Gdcm" : \{.*?\n  \}', orthanc_config, re.S)
require(
    gdcm_config is not None
    and '"RestrictTransferSyntaxes"' in gdcm_config.group(0)
    and "1.2.840.10008.1.2.4.80" not in gdcm_config.group(0)
    and "1.2.840.10008.1.2.4.81" not in gdcm_config.group(0),
    "GDCM is not restricted away from JPEG-LS (F44 CharLS symbol collision)",
)
srx_compose = SRX_COMPOSE.read_text(encoding="utf-8")
d20_runtime_verifier = D20_RUNTIME_VERIFIER.read_text(encoding="utf-8")
orthanc_eip_pom = ORTHANC_EIP_POM.read_text(encoding="utf-8")
vtk_configuration = VTK_CONFIGURATION.read_text(encoding="utf-8")
vtk_patch = VTK_PATCH.read_text(encoding="utf-8") if VTK_PATCH.exists() else ""
stl_cmake = STL_CMAKE.read_text(encoding="utf-8")
stl_three_viewer = STL_THREE_VIEWER.read_text(encoding="utf-8")
stl_o3dv_viewer = STL_O3DV_VIEWER.read_text(encoding="utf-8")
wsi_viewer = WSI_VIEWER.read_text(encoding="utf-8")
wsi_viewer_html = WSI_VIEWER_HTML.read_text(encoding="utf-8")
oe2_plugin = OE2_PLUGIN.read_text(encoding="utf-8")
oe2_orthanc_api = OE2_ORTHANC_API.read_text(encoding="utf-8")
oe2_resource_button_group = OE2_RESOURCE_BUTTON_GROUP.read_text(encoding="utf-8")
orthanc_eip_sources = "\n".join(
    path.read_text(encoding="utf-8")
    for path in sorted(ORTHANC_EIP_MAIN.rglob("*"))
    if path.is_file()
)
bake = BAKE.read_text(encoding="utf-8")
backup_cli = BACKUP_CLI.read_text(encoding="utf-8")
backup_containers = BACKUP_CONTAINERS.read_text(encoding="utf-8")
backup_compose = BACKUP_COMPOSE.read_text(encoding="utf-8")
d20_compose = D20_COMPOSE.read_text(encoding="utf-8")
orthanc_compose = ORTHANC_COMPOSE.read_text(encoding="utf-8")
orthanc_eip_compose = ORTHANC_EIP_COMPOSE.read_text(encoding="utf-8")
with IMPORT_MANIFEST.open(newline="", encoding="utf-8") as stream:
    import_rows = {row["target_path"]: row for row in csv.DictReader(stream)}
stack_contract = json.loads(STACK_CONTRACT.read_text(encoding="utf-8"))
component_lock = json.loads(COMPONENT_LOCK.read_text(encoding="utf-8"))
pin_spec = PIN_SPEC.read_text(encoding="utf-8")
import_executable_modes = IMPORT_EXECUTABLE_MODES.read_text(encoding="utf-8")
legal_sources = LEGAL_SOURCES.read_text(encoding="utf-8")

for target, (commit, version) in EXPECTED_ORTHANC_SOURCES.items():
    require(target in import_rows, f"active source is absent from import manifest: {target}")
    require(
        import_rows[target]["pinned_commit_sha"] == commit
        and import_rows[target]["declared_version"] == version,
        f"active source pin is not the approved homogeneous family: {target}",
    )
for target in DEAD_ORTHANC_ROOTS:
    require(not (ROOT / target).exists(), f"dormant radiology source remains: {target}")
    require(target not in import_rows, f"dormant radiology source remains pinned: {target}")
orthanc_inputs = stack_contract["buildUnits"]["orthanc"]["inputs"]
require(
    "imaging/orthanc-worklists" in orthanc_inputs,
    "Worklists source is absent from the Orthanc build-unit inputs",
)
worklists_lock = [
    owner
    for owner in component_lock["sourceOwners"]
    if owner.get("target") == "imaging/orthanc-worklists"
]
require(
    len(worklists_lock) == 1
    and worklists_lock[0].get("commit") == "631eba1590e20959ebc2ea82d696373e0e72af09"
    and worklists_lock[0].get("version") == "0.9.2"
    and worklists_lock[0].get("license") == "AGPL-3.0",
    "Worklists component lock is absent or not exact",
)
require(
    "imaging/orthanc-worklists|orthanc-server|orthanc-worklists|sha|631eba1590e20959ebc2ea82d696373e0e72af09|C-override"
    in pin_spec,
    "Worklists source pin is absent or mutable",
)
require(
    "imaging/orthanc-worklists\tResources/SyncOrthancFolder.py"
    in import_executable_modes,
    "Worklists executable-mode provenance is absent",
)
require(
    legal_sources.count("Orthanc Worklists</strong> 0.9.2") == 2
    and legal_sources.count(
        "https://github.com/orthanc-server/orthanc-worklists/tree/631eba1590e20959ebc2ea82d696373e0e72af09"
    ) == 2
    and legal_sources.count("AGPL-3.0") >= 2,
    "bilingual Worklists version, licence and exact source disclosure is absent",
)
for target in DEAD_ORTHANC_ROOTS:
    require(target not in orthanc_inputs, f"dormant radiology input remains live: {target}")
require("ZipLoaderThreads" not in orthanc_config, "Orthanc 1.13 removed ZipLoaderThreads")
require(
    '"OtherBinaryMode": "ArrayOfValues"' in orthanc_config,
    "DICOMweb binary JSON behavior is not pinned to ArrayOfValues",
)

orthanc_target = bake.split('target "orthanc" {', 1)[1].split(
    'target "analytics" {', 1
)[0]
orthanc_contexts = orthanc_target.split("  contexts = {", 1)[1].split(
    "\n  }\n  args = {", 1
)[0]
orthanc_args = orthanc_target.split("  args = {", 1)[1].split(
    "\n  }\n  tags =", 1
)[0]
require(
    "orthancworklists" in orthanc_contexts
    and "${REPO_ROOT}/imaging/orthanc-worklists" in orthanc_contexts
    and 'ORTHANC_WORKLISTS_COMMIT_ID' in orthanc_args,
    "Orthanc bake target does not receive the exact Worklists source and revision",
)
orthanc_auth_target = bake.split('target "orthanc-auth-service" {', 1)[1].split(
    'target "orthanc-runner-base" {', 1
)[0]
orthanc_runner_base_target = bake.split('target "orthanc-runner-base" {', 1)[
    1
].split('target "orthanc-builder-base" {', 1)[0]
orthanc_builder_base_target = bake.split('target "orthanc-builder-base" {', 1)[
    1
].split('target "orthanc-wasm-builder" {', 1)[0]
orthanc_wasm_builder_target = bake.split('target "orthanc-wasm-builder" {', 1)[
    1
].split('target "orthanc" {', 1)[0]

for marker, message in (
    (
        "FROM orthanc-server-builder-base AS build-orthanc",
        "the Orthanc server does not have an isolated toolchain/source stage",
    ),
    (
        "FROM orthanc-builder-base AS build-orthanc-framework-native",
        "the native framework producer stage is missing",
    ),
    (
        "FROM orthanc-builder-base AS orthanc-plugin-builder-base",
        "the source-free native plugin base is missing",
    ),
):
    require(marker in dockerfile, message)

shared_base = dockerfile.split("FROM orthancbuilderbase AS orthanc-builder-base", 1)[
    1
].split("FROM orthanc-builder-base AS orthanc-server-builder-base", 1)[0]
server_toolchain = dockerfile.split(
    "FROM orthanc-builder-base AS orthanc-server-builder-base", 1
)[1].split("FROM orthanc-server-builder-base AS build-orthanc", 1)[0]
server_stage = dockerfile.split("FROM orthanc-server-builder-base AS build-orthanc", 1)[
    1
].split("FROM orthanc-builder-base AS build-orthanc-framework-native", 1)[0]
framework_stage = dockerfile.split(
    "FROM orthanc-builder-base AS build-orthanc-framework-native", 1
)[1].split("FROM orthanc-builder-base AS orthanc-plugin-builder-base", 1)[0]
plugin_base = dockerfile.split(
    "FROM orthanc-builder-base AS orthanc-plugin-builder-base", 1
)[1].split("FROM orthancwasmbuilder AS wasm-builder-base", 1)[0]
wasm_base = dockerfile.split(
    "FROM orthancwasmbuilder AS wasm-builder-base", 1
)[1].split("FROM orthancrunnerbase AS orthanc-runner-base", 1)[0]
runtime = dockerfile.split(
    "FROM orthanc-runner-base AS orthanc-no-vcpkg", 1
)[1]

require(
    "/local-sources/" not in shared_base,
    "the shared builder base must not couple unrelated source owners",
)
require(
    "COPY --from=orthanccore . /local-sources/orthanc" in server_stage,
    "the server stage must own the complete pinned Orthanc source",
)
require(
    "COPY --from=orthanccore OrthancFramework /local-sources/orthanc/OrthancFramework"
    in framework_stage,
    "the native framework producer must receive only OrthancFramework",
)
require(
    "COPY --from=build-orthanc-framework-native /opt/orthanc-framework /opt/orthanc-framework"
    in plugin_base,
    "the plugin base must receive the immutable native framework install tree",
)
require(
    "/local-sources/" not in plugin_base,
    "the plugin base must not inherit framework or plugin source",
)
for base_name, base in (("shared", shared_base), ("WASM", wasm_base)):
    for forbidden in (
        "ARG_AWS_ACCESS_KEY_ID",
        "ARG_AWS_SECRET_ACCESS_KEY",
        "AWS_ACCESS_KEY_ID",
        "AWS_SECRET_ACCESS_KEY",
        "awscli",
        "/.aws",
    ):
        require(forbidden not in base, f"{base_name} base retains {forbidden}")

stage_sources = {
    "build-gdcm": ("orthanc-plugin-builder-base", "orthancgdcm", "orthanc-gdcm"),
    "build-plugin-dicomweb": ("orthanc-plugin-builder-base", "orthancdicomweb", "orthanc-dicomweb"),
    "build-plugin-wsi": ("orthanc-plugin-builder-base", "orthancwsi", "orthanc-wsi"),
    "build-plugin-auth": ("orthanc-plugin-builder-base", "orthancauthorization", "orthanc-authorization"),
    "build-plugin-neuro": ("orthanc-plugin-builder-base", "orthancneuro", "orthanc-neuro"),
    "build-plugin-stl": ("orthanc-plugin-builder-base", "orthancstl", "orthanc-stl"),
    "build-stone-viewer": ("orthanc-plugin-builder-base", "orthancstone", "orthanc-stone"),
    "build-oe2": ("orthanc-web-plugin-builder-base", "orthancexplorer2", "orthanc-explorer-2"),
    "build-plugin-volview": ("orthanc-web-plugin-builder-base", "orthancvolview", "orthanc-volview"),
    "build-plugin-ohif": ("orthanc-plugin-builder-base", "orthancohif", "orthanc-ohif"),
    "build-plugin-worklists": ("orthanc-plugin-builder-base", "orthancworklists", "orthanc-worklists"),
}
for stage, (base, context, destination) in stage_sources.items():
    start = f"FROM {base} AS {stage}"
    require(start in dockerfile, f"missing isolated {stage} stage")
    stage_body = dockerfile.split(start, 1)[1].split("\nFROM ", 1)[0]
    require(
        f"COPY --from={context} . /local-sources/{destination}" in stage_body,
        f"{stage} is missing its exact source owner",
    )

for context, destination, stage in (
    ("volview", "volview", "build-plugin-volview"),
):
    start = f"FROM {stage_sources[stage][0]} AS {stage}"
    stage_body = dockerfile.split(start, 1)[1].split("\nFROM ", 1)[0]
    require(
        f"COPY --from={context} . /local-sources/{destination}" in stage_body,
        f"{stage} is missing supporting source {context}",
    )

required_runtime_artifacts = (
    "libOrthancDicomWeb.so",
    "libOrthancWSI.so",
    "OrthancWSIDicomToTiff",
    "OrthancWSIDicomizer",
    "libOrthancAuthorization.so",
    "libOrthancGdcm.so",
    "libOrthancNeuro.so",
    "libStoneWebViewer.so",
    "libOrthancExplorer2.so",
    "libOrthancVolView.so",
    "libOrthancOHIF.so",
    "libOrthancSTL.so",
    "libOrthancWorklists.so",
)
for artifact in required_runtime_artifacts:
    require(artifact in runtime, f"default runtime is missing {artifact}")

active_runtime_plugins = (
    "libOrthancAuthorization.so",
    "libOrthancDicomWeb.so",
    "libOrthancExplorer2.so",
    "libOrthancGdcm.so",
    "libOrthancNeuro.so",
    "libOrthancOHIF.so",
    "libOrthancSTL.so",
    "libOrthancVolView.so",
    "libOrthancWSI.so",
    "libStoneWebViewer.so",
    "libOrthancWorklists.so",
)
for plugin in active_runtime_plugins:
    require(
        f"      '{plugin}'" in runtime,
        f"fail-closed active plugin inventory is missing {plugin}",
    )
require(
    "/usr/share/orthanc/provenance/active-plugin-sha256.txt" in runtime
    and "ORTHANC_ACTIVE_PLUGIN_INVENTORY=PASS count=11" in runtime
    and "find /usr/share/orthanc/plugins-available -maxdepth 1 -type f -name '*.so'"
    in runtime,
    "the final image does not persist and fail closed on its exact active plugin inventory",
)

require(
    'elif [[ $target == "orthanc-worklists" ]]' in builder,
    "Worklists has no existing-builder source target",
)
worklists_build = builder.split('elif [[ $target == "orthanc-worklists" ]]', 1)[1].split(
    "elif [[", 1
)[0]
require(
    "Orthanc::SetDefaultDicomEncoding(Orthanc::Encoding_Latin1);"
    in worklists_plugin,
    "Worklists does not use the native Orthanc 1.13 default encoding enum",
)
for marker in (
    "cp -a /local-sources/orthanc-worklists/.",
    "cmake_with_system_orthanc",
    "-DALLOW_DOWNLOADS=OFF",
    "-DUSE_SYSTEM_ORTHANC_SDK=OFF",
    "-DORTHANC_PLUGIN_VERSION=0.9.2",
    'cmake --build "$buildRootPath" --parallel 6',
):
    require(marker in worklists_build, f"Worklists build target is missing {marker}")
require(
    "#if ORTHANC_FRAMEWORK_VERSION_IS_ABOVE(1, 12, 11)" in worklists_plugin
    and "#  include <ElapsedTimer.h>" in worklists_plugin
    and "Orthanc::ElapsedTimer timer;" in worklists_plugin
    and "Orthanc::Toolbox::ElapsedTimer timer;" in worklists_plugin,
    "Worklists is missing the upstream Orthanc 1.13 ElapsedTimer compatibility",
)
require(
    "download libOrthancWorklists.so" not in worklists_build,
    "Worklists build target can bypass pinned source through a binary download",
)
require(
    "ORTHANC_DEFAULT_DICOM_ENCODING" not in worklists_build,
    "Worklists build target passes an unconsumed default-encoding cache variable",
)
require('"Worklists"' in orthanc_config, "Orthanc Worklists section is absent")
worklists_config = orthanc_config.split('"Worklists"', 1)[1].split(
    '\n  }', 1
)[0]
for marker in (
    '"Enable": true',
    '"SaveInOrthancDatabase": true',
    '"SetStudyInstanceUidIfMissing": true',
    '"DeleteWorklistsOnStableStudy": false',
    '"DeleteWorklistsDelay": 0',
):
    require(marker in worklists_config, f"Orthanc Worklists policy is missing {marker}")
require(
    '"Directory"' not in worklists_config,
    "Worklists configuration introduces a parallel directory store",
)
require(
    '"DicomServerEnabled" : false' in orthanc_config,
    "IMG-01 unexpectedly enables Orthanc DICOM ingress",
)
require(
    'test "$(wc -l <"$manifest")" -eq 11' in d20_runtime_verifier
    and "SaveInOrthancDatabase" in d20_runtime_verifier
    and "DeleteWorklistsOnStableStudy" in d20_runtime_verifier,
    "D20 runtime does not read back the exact Worklists inventory and persistence policy",
)

excluded_runtime_artifacts = (
    "libModalityWorklists.so",
    "libServeFolders.so",
    "libHousekeeper.so",
    "libConnectivityChecks.so",
    "libDelayedDeletion.so",
    "libMultitenantDicom.so",
    "libOrthancPostgreSQL",
    "libOrthancMySQL",
    "libOrthancOdbc",
    "libOrthancTransfers.so",
    "libOrthancWebViewer.so",
    "libOrthancTcia.so",
    "libOrthancIndexer.so",
    "libOrthancAwsS3Storage.so",
    "libOrthancJava.so",
    "OrthancJavaSDK.jar",
    "OrthancFHIR.jar",
)
for artifact in excluded_runtime_artifacts:
    require(artifact not in runtime, f"excluded runtime artifact remains: {artifact}")

for dead_marker in (
    "orthanc-pg",
    "orthanc-mysql",
    "orthanc-odbc",
    "orthanc-java",
    "orthanc-indexer",
    "orthanc-tcia",
    "orthanc-transfers",
    "orthanc-webviewer",
    "orthanc-s3",
    "orthanc-google-storage",
    "orthanc-azure-storage",
    "orthanc-object-storage",
):
    require(
        all(dead_marker not in source for source in (dockerfile, builder)),
        f"deleted Orthanc target remains buildable: {dead_marker}",
    )

for flag in (
    "BUILD_MODALITY_WORKLISTS",
    "BUILD_SERVE_FOLDERS",
    "BUILD_CONNECTIVITY_CHECKS",
    "BUILD_HOUSEKEEPER",
    "BUILD_DELAYED_DELETION",
    "BUILD_MULTITENANT_DICOM",
):
    require(f"-D{flag}=OFF" in builder, f"core sample is not disabled: {flag}")

require("default-jre" not in runtime, "Java runtime remains in the default image")
require("LD_PRELOAD" not in runtime, "Java preload remains in the default image")
require("FROM orthanc-builder-base as " not in dockerfile, "FROM/AS casing warning remains")
require(
    "FROM orthanc-framework-builder-base" not in dockerfile,
    "native plugins still inherit the complete framework source tree",
)

require("ccache" in builder_base, "native builder is missing ccache")
require("ccache" in wasm_builder, "WASM builder is missing ccache")
require(
    builder_base.count("apt-get --assume-yes install") == 1,
    "native builder dependencies are split across redundant apt transactions",
)
require(
    "srx-his-npm-content-v1" in dockerfile,
    "web plugin package downloads bypass the persistent npm content cache",
)
require(
    "cmake_with_system_orthanc" in builder,
    "native plugins are missing the upstream system-framework boundary",
)
for argument in (
    "-DORTHANC_FRAMEWORK_SOURCE=system",
    "-DORTHANC_FRAMEWORK_ROOT=\"$orthancFrameworkInclude\"",
    "-DORTHANC_FRAMEWORK_LIBDIR=\"$orthancFrameworkLibrary\"",
    "-DORTHANC_FRAMEWORK_USE_SHARED=ON",
):
    require(argument in builder, f"system framework argument is missing: {argument}")
require(
    "cmake_with_local_orthanc" not in builder,
    "native plugins still compile the framework source in every stage",
)
require(
    'target == "orthanc-framework-native"' in builder,
    "the upstream native framework producer target is missing",
)
for name, source, required_count in (
    ("framework unit tests", framework_shared, 1),
    ("VTK", vtk_configuration, 2),
):
    for launcher in (
        "-DCMAKE_C_COMPILER_LAUNCHER=${CMAKE_C_COMPILER_LAUNCHER}",
        "-DCMAKE_CXX_COMPILER_LAUNCHER=${CMAKE_CXX_COMPILER_LAUNCHER}",
    ):
        require(
            source.count(launcher) >= required_count,
            f"{name} nested compilation bypasses {launcher}",
        )

require(
    vtk_configuration.count("CMAKE_GENERATOR Ninja") >= 2,
    "nested VTK builds still fight the parent GNU Make jobserver",
)
for policy in ("CMP0072", "CMP0075"):
    require(
        vtk_configuration.count(f"-DCMAKE_POLICY_DEFAULT_{policy}=NEW") >= 2,
        f"nested VTK build does not select the current {policy} behavior",
    )
require(
    "-DUSE_SYSTEM_ORTHANC_SDK=OFF -DUSE_SYSTEM_OPENJPEG=OFF $sourcesRootPath/Applications"
    not in builder,
    "WSI tools receive an option that their CMake project does not own",
)

cache_owners = {
    "build-orthanc": "server-native",
    "build-orthanc-framework-native": "framework-native",
    "build-gdcm": "gdcm-native",
    "build-plugin-dicomweb": "dicomweb-native",
    "build-plugin-wsi": "wsi-native",
    "build-plugin-auth": "authorization-native",
    "build-plugin-neuro": "neuro-native",
    "build-plugin-stl": "stl-native",
    "build-stone-viewer": "stone-native",
    "build-oe2": "explorer2-native",
    "build-plugin-volview": "volview-native",
    "build-plugin-ohif": "ohif-native",
}
for stage, owner in cache_owners.items():
    stage_marker = f" AS {stage}\n"
    require(stage_marker in dockerfile, f"missing cache-owning stage {stage}")
    stage_body = dockerfile.split(stage_marker, 1)[1].split("\nFROM ", 1)[0]
    cache_id = f"srx-his-orthanc-{owner}-ccache-v1"
    require(cache_id in stage_body, f"{stage} is missing cache {cache_id}")
    require("CCACHE_DIR=/build-cache/ccache" in stage_body, f"{stage} does not activate ccache")

wasm_stage_marker = "FROM wasm-builder-base AS build-wasm-stone-viewer\n"
stone_wasm_stage = dockerfile.split(wasm_stage_marker, 1)[1].split("\nFROM ", 1)[0]
require(
    "srx-his-orthanc-stone-wasm-ccache-v1" in stone_wasm_stage,
    "Stone WASM is missing its persistent compiler cache",
)
require(
    "srx-his-orthanc-stone-wasm-emscripten-v1" in stone_wasm_stage,
    "Stone WASM is missing its persistent Emscripten system cache",
)

for runtime_fragment in (
    "libOrthancFramework.so.1.13.0",
    "orthanc-framework-manifest.json",
    "ldconfig",
    "/usr/local/bin/OrthancWSIDicomToTiff",
    "/usr/local/bin/OrthancWSIDicomizer",
    "ORTHANC_FRAMEWORK_LINKAGE=PASS",
):
    require(runtime_fragment in runtime, f"runtime framework gate is missing {runtime_fragment}")

require(
    "BASE_IMAGE_TAG" not in dockerfile and "BASE_IMAGE_TAG" not in orthanc_args,
    "release-derived BASE_IMAGE_TAG remains in the source-closed build",
)
require(
    "${SRX_RELEASE_TAG}" not in orthanc_args,
    "the overall release tag remains an Orthanc compilation argument",
)

for source in (dockerfile, bake):
    require(
        "ORTHANC_AUTH_COMMIT_ID" not in source
        and "ORTHANC_AUTH_REVISION" not in source
        and "ORTHANC_ACCESS_PLUGIN_REVISION" not in source,
        "the Authorization revision is still misclassified as a secret-like input",
    )
    require(
        "ORTHANC_POLICY_PLUGIN_REVISION" in source,
        "the canonical Authorization revision input is missing",
    )

for excluded_context in (
    "orthancpostgresql",
    "orthancmysql",
    "orthancodbc",
    "orthanctransfers",
    "orthancwebviewer",
    "orthancindexer",
    "orthancjava",
    "orthanctcia",
    "orthancawss3",
):
    require(
        excluded_context not in orthanc_contexts,
        f"excluded normal-target context remains: {excluded_context}",
    )

for excluded_arg in (
    "ORTHANC_PG_COMMIT_ID",
    "ORTHANC_MYSQL_COMMIT_ID",
    "ORTHANC_TRANSFERS_COMMIT_ID",
    "ORTHANC_OWV_COMMIT_ID",
    "ORTHANC_ODBC_COMMIT_ID",
    "ORTHANC_INDEXER_COMMIT_ID",
    "ORTHANC_TCIA_COMMIT_ID",
    "ORTHANC_AWS_STORAGE_COMMIT_ID",
    "ORTHANC_JAVA_COMMIT_ID",
):
    require(
        excluded_arg not in orthanc_args,
        f"excluded normal-target build argument remains: {excluded_arg}",
    )

# Batch-level checks intentionally report every independent regression in one
# invocation. Expensive Orthanc builds must not be spent discovering one
# statically visible defect at a time.
batch_failures = []


def batch_require(condition: bool, message: str) -> None:
    if not condition:
        batch_failures.append(message)


batch_require(
    "FROM orthanc-builder-base AS orthanc-server-builder-base" in dockerfile
    and "FROM orthanc-server-builder-base AS build-orthanc" in dockerfile,
    "the Orthanc server toolchain is not isolated from the shared plugin base",
)
batch_require(
    "protobuf-compiler" not in builder_base
    and "protobuf-compiler" in server_toolchain
    and "--no-install-recommends" in server_toolchain
    and server_toolchain.count("apt-get --assume-yes install") == 1,
    "the server-only Protocol Buffers compiler is missing or shared by every plugin",
)
batch_require(
    "libprotobuf-dev" not in builder_base and "libprotobuf-dev" in server_toolchain,
    "the Orthanc server relies on an implicit Protocol Buffers development package",
)
batch_require(
    "srx-his-orthanc-server-third-party-downloads-v1" in server_stage
    and "target=/sources/OrthancServer/ThirdPartyDownloads,sharing=locked"
    in server_stage,
    "Orthanc server third-party source archives lack a persistent owner cache",
)
batch_require(
    "srx-his-orthanc-framework-third-party-downloads-v1" in framework_stage
    and "target=/local-sources/orthanc/OrthancFramework/SharedLibrary/ThirdPartyDownloads,sharing=locked"
    in framework_stage,
    "native framework third-party source archives lack a persistent owner cache",
)

server_build = builder.split('elif [[ $target == "orthanc" ]]', 1)[1].split(
    'elif [[ $target == "orthanc-authorization"', 1
)[0]
batch_require(
    "-G Ninja" in server_build
    and 'cmake --build "$buildRootPath" --parallel 6' in server_build
    and "make -j 4" not in server_build,
    "the long Orthanc server build does not use the approved Ninja j6 boundary",
)


framework_build = builder.split('if [[ $target == "orthanc-framework-native"', 1)[
    1
].split('elif [[ $target == "orthanc"', 1)[0]
batch_require(
    "-DUSE_SYSTEM_CURL=OFF" not in framework_build
    and "-DUSE_SYSTEM_DCMTK=OFF" not in framework_build
    and "-DUSE_SYSTEM_OPENSSL=OFF" not in framework_build,
    "native framework producer departs from the upstream GNU/Linux dynamic ABI",
)
# HIS-0032: one native library stack per process. Every Orthanc target links
# the trixie system DCMTK/OpenSSL/curl/OpenJPEG/NIfTI and GDCM; the only
# DCMTK besides it is Stone's browser-side WebAssembly build at the same 3.6.9.
stone_wasm_internal = (
    ROOT
    / "imaging/orthanc-stone-web-viewer/Applications/StoneWebViewer/WebAssembly/docker-internal.sh"
).read_text(encoding="utf-8")
gdcm_build = builder.split('elif [[ $target == "orthanc-gdcm" ]]', 1)[1].split(
    "elif [[", 1
)[0]
batch_require(
    all(
        f"-DUSE_SYSTEM_{library}=OFF" not in builder
        for library in ("DCMTK", "OPENSSL", "CURL", "CIVETWEB", "OPENJPEG", "NIFTILIB", "GDCM")
    )
    and "-DUSE_SYSTEM_GDCM=ON" in gdcm_build
    and "ARG BASE_DEBIAN_IMAGE=trixie-20260918-slim@sha256:a99cfc517144bc59b1978475ec53b46ecabec7e43635402ee5b77cc54cd1b20a"
    in runner_base
    and "FROM debian:$BASE_DEBIAN_IMAGE" in runner_base
    and all(
        package in runner_base
        for package in ("libdcmtk19", "libssl3t64", "libcurl4t64", "libcivetweb1", "libgdcm3.0t64", "libopenjp2-7")
    )
    and "-DDCMTK_STATIC_VERSION=3.6.9" in stone_wasm_internal,
    "an Orthanc target reintroduces a bundled native stack beside the system libraries",
)
batch_require(
    '"cmakeInputs": "Release shared system-plugin ABI; system DCMTK, OpenSSL, curl and CivetWeb"'
    in framework_build,
    "native framework manifest does not describe its exact dynamic dependency ABI",
)

unit_test_project = framework_shared.split("externalproject_add(UnitTests", 1)[1].split(
    "add_dependencies(UnitTests", 1
)[0]
for unused_argument in (
    "-DALLOW_DOWNLOADS:BOOL=${ALLOW_DOWNLOADS}",
    "-DSTATIC_BUILD:BOOL=${STATIC_BUILD}",
    "-DUSE_SYSTEM_GOOGLE_TEST:BOOL=${USE_SYSTEM_GOOGLE_TEST}",
):
    batch_require(
        unused_argument not in unit_test_project,
        f"framework UnitTests still receive conditionally unused argument {unused_argument}",
    )
batch_require(
    "${UnitTestsGoogleTestArguments}" in unit_test_project,
    "framework UnitTests lack conditional Google Test arguments",
)


for dormant_dependency in (
    "apt-transport-https",
    "apt-utils",
    "awscli",
    "default-jdk",
    "default-libmysqlclient-dev",
    "libboost-all-dev",
    "maven",
    "mercurial",
    "nodejs",
    "npm",
    "postgresql-server-dev-all",
    "python3-dev",
    "unixodbc-dev",
):
    batch_require(
        dormant_dependency not in builder_base,
        f"shared native builder retains owner-specific dependency {dormant_dependency}",
    )
for dormant_runtime_dependency in (
    "libcpprest",
    "libcrypto++",
    "libmariadb3",
    "libpq5",
    "unixodbc",
):
    batch_require(
        dormant_runtime_dependency not in runner_base,
        f"Orthanc runtime retains deleted-plugin dependency {dormant_runtime_dependency}",
    )
batch_require(
    "--no-install-recommends" in builder_base,
    "shared native builder still installs recommended-package noise",
)
for boost_component in (
    "libboost-date-time-dev",
    "libboost-filesystem-dev",
    "libboost-iostreams-dev",
    "libboost-locale-dev",
    "libboost-program-options-dev",
    "libboost-regex-dev",
    "libboost-system-dev",
    "libboost-thread-dev",
):
    batch_require(
        boost_component in builder_base,
        f"shared native builder is missing exact Boost component {boost_component}",
    )
batch_require(
    "/third-party-downloads" not in builder_base,
    "shared native builder still preloads object-storage-only archives",
)

for stage_marker in (
    "FROM orthanc-builder-base AS orthanc-web-builder-base",
    "FROM orthanc-web-builder-base AS orthanc-web-plugin-builder-base",
):
    batch_require(stage_marker in dockerfile, f"missing owner-specific stage {stage_marker}")
for web_stage in (
    "build-oe2",
    "build-plugin-volview",
):
    batch_require(
        f"FROM orthanc-web-plugin-builder-base AS {web_stage}" in dockerfile,
        f"{web_stage} does not use the isolated web toolchain",
    )
batch_require(
    "FROM node:24.21.0-trixie-slim@sha256:8ec5d7557396cfe32d21c3f9c13072355ceab22b584578ca4bb28af31120cffe AS orthanc-node-toolchain"
    in dockerfile,
    "isolated web toolchain is not pinned to the Node 24 LTS trixie shared web base",
)
web_toolchain = dockerfile.split(
    "FROM orthanc-builder-base AS orthanc-web-builder-base", 1
)[1].split("FROM orthanc-builder-base AS orthanc-server-builder-base", 1)[0]
batch_require(
    "COPY --from=orthanc-node-toolchain /usr/local/bin/node /usr/local/bin/node"
    in web_toolchain
    and "COPY --from=orthanc-node-toolchain /usr/local/lib/node_modules/ /usr/local/lib/node_modules/"
    in web_toolchain
    and "corepack enable" in web_toolchain
    and "yarn" not in web_toolchain
    and "apt-get" not in web_toolchain
    and "npm install --global" not in web_toolchain,
    "isolated web toolchain still installs the oversized Debian npm dependency graph",
)
batch_require(
    "COPY --from=orthanc-node-toolchain /usr/local/bin/npm" not in web_toolchain
    and "COPY --from=orthanc-node-toolchain /usr/local/bin/npx" not in web_toolchain
    and "COPY --from=orthanc-node-toolchain /usr/local/bin/corepack"
    not in web_toolchain
    and "ln -sfn ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm"
    in web_toolchain
    and "ln -sfn ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx"
    in web_toolchain
    and "ln -sfn ../lib/node_modules/corepack/dist/corepack.js /usr/local/bin/corepack"
    in web_toolchain,
    "Docker COPY dereferences the Node package-manager launchers away from their modules",
)

web_dependency_stages = {
    "build-stl-o3dv-dependencies": (
        "online3dviewer",
        "package.json package-lock.json",
        "npm ci --ignore-scripts --cache /build-cache/npm --prefer-offline",
    ),
    "build-stl-three-dependencies": (
        "threejs",
        "package.json package-lock.json",
        "npm ci --cache /build-cache/npm --prefer-offline",
    ),
    "build-oe2-dependencies": (
        "orthancexplorer2",
        "WebApplication/package.json WebApplication/package-lock.json",
        "npm ci --cache /build-cache/npm --prefer-offline",
    ),
    "build-volview-dependencies": (
        "volview",
        "package.json package-lock.json",
        "npm ci --cache /build-cache/npm --prefer-offline",
    ),
}
for stage, (context, manifests, install) in web_dependency_stages.items():
    marker = f"FROM orthanc-web-builder-base AS {stage}\n"
    batch_require(marker in dockerfile, f"missing lockfile-isolated stage {stage}")
    stage_body = dockerfile.split(marker, 1)[1].split("\nFROM ", 1)[0]
    batch_require(
        f"COPY --from={context} {manifests} /dependency-src/" in stage_body
        and install in stage_body
        and f"COPY --from={context} ." not in stage_body,
        f"{stage} is coupled to application source instead of dependency manifests",
    )

stl_o3dv_dependency_stage = dockerfile.split(
    "FROM orthanc-web-builder-base AS build-stl-o3dv-dependencies\n", 1
)[1].split("\nFROM ", 1)[0]
batch_require(
    "npm rebuild esbuild" in stl_o3dv_dependency_stage
    and "npm rebuild ttf2woff2" not in stl_o3dv_dependency_stage,
    "Online3DViewer release dependencies still initialize unused icon-font native tooling",
)

stl_o3dv_dist_marker = (
    "FROM build-stl-o3dv-dependencies AS build-stl-o3dv-dist\n"
)
stl_three_dist_marker = (
    "FROM build-stl-three-dependencies AS build-stl-three-dist\n"
)
batch_require(
    stl_o3dv_dist_marker in dockerfile and stl_three_dist_marker in dockerfile,
    "STL viewer distribution producers are not isolated from plugin compilation",
)
if stl_o3dv_dist_marker in dockerfile and stl_three_dist_marker in dockerfile:
    stl_o3dv_dist = dockerfile.split(stl_o3dv_dist_marker, 1)[1].split(
        "\nFROM ", 1
    )[0]
    stl_three_dist = dockerfile.split(stl_three_dist_marker, 1)[1].split(
        "\nFROM ", 1
    )[0]
    batch_require(
        "COPY --from=online3dviewer . /viewer-src" in stl_o3dv_dist
        and "npm run create_dist" in stl_o3dv_dist
        and "/stl-viewer-dist/o3dv.min.js" in stl_o3dv_dist,
        "Online3DViewer does not produce one reusable pinned STL artifact",
    )
    batch_require(
        "COPY --from=threejs . /viewer-src" in stl_three_dist
        and "npm run build" in stl_three_dist
        and "/stl-viewer-dist/three.module.js" in stl_three_dist
        and "/stl-viewer-dist/three.core.js" in stl_three_dist,
        "Three.js does not produce the reusable pinned STL artifact set",
    )

stl_stage = dockerfile.split(
    "FROM orthanc-plugin-builder-base AS build-plugin-stl\n", 1
)[1].split("\nFROM ", 1)[0] if (
    "FROM orthanc-plugin-builder-base AS build-plugin-stl\n" in dockerfile
) else ""
batch_require(
    "COPY --from=build-stl-o3dv-dist /stl-viewer-dist/o3dv.min.js "
    "/local-sources/stl-viewers/o3dv.min.js" in stl_stage
    and "COPY --from=build-stl-three-dist /stl-viewer-dist/ "
    "/local-sources/stl-viewers/three/" in stl_stage
    and "COPY --from=online3dviewer" not in stl_stage
    and "COPY --from=threejs" not in stl_stage
    and "NPM_CONFIG_CACHE" not in stl_stage,
    "STL plugin compilation still owns or reinstalls its web dependency graph",
)

stl_build = builder.split('elif [[ $target == "orthanc-stl" ]]', 1)[1].split(
    'elif [[ $target == "orthanc-explorer-2" ]]', 1
)[0]
batch_require(
    "npm install" not in stl_build
    and "npm ci" not in stl_build
    and "npm run" not in stl_build
    and "/local-sources/stl-viewers/o3dv.min.js" in stl_build
    and "/local-sources/stl-viewers/three/" in stl_build
    and 'cmake --build "$buildRootPath" --parallel 6' in stl_build,
    "STL plugin build does not consume prebuilt viewer artifacts before its j6 native build",
)


for stage, dependency_copy, source_copy in (
    (
        "build-oe2",
        "COPY --from=build-oe2-dependencies /dependency-src/node_modules "
        "/local-sources/orthanc-explorer-2/WebApplication/node_modules",
        "COPY --from=orthancexplorer2 . /local-sources/orthanc-explorer-2",
    ),
    (
        "build-plugin-volview",
        "COPY --from=build-volview-dependencies /dependency-src/node_modules "
        "/local-sources/volview/node_modules",
        "COPY --from=volview . /local-sources/volview",
    ),
):
    marker = f"FROM orthanc-web-plugin-builder-base AS {stage}\n"
    stage_body = dockerfile.split(marker, 1)[1].split("\nFROM ", 1)[0]
    batch_require(
        dependency_copy in stage_body
        and source_copy in stage_body
        and stage_body.index(dependency_copy) < stage_body.index(source_copy)
        and "SRX_WEB_DEPENDENCIES_PREINSTALLED=1" in stage_body,
        f"{stage} does not consume its lockfile-isolated dependency tree before source",
    )

ohif_workspace = (OHIF_VIEWERS / "pnpm-workspace.yaml").read_text(encoding="utf-8")
ohif_lock = (OHIF_VIEWERS / "pnpm-lock.yaml").read_text(encoding="utf-8")
ohif_workspace_packages = ohif_workspace.split("packages:\n", 1)[1].split("\n\n", 1)[0]
batch_require(
    "platform/*" not in ohif_workspace_packages
    and "platform/docs" not in ohif_workspace_packages
    and {
        "  - platform/app",
        "  - platform/cli",
        "  - platform/core",
        "  - platform/i18n",
        "  - platform/ui",
        "  - platform/ui-next",
    }.issubset(ohif_workspace_packages.splitlines())
    and "\n  platform/docs:\n" not in ohif_lock
    and "docusaurus" not in ohif_lock,
    "OHIF viewer dependency closure still includes the documentation-only workspace",
)

ohif_dist = dockerfile.split(
    "FROM orthanc-web-builder-base AS build-ohif-dist\n", 1
)[1].split("\nFROM ", 1)[0]
ohif_stage = dockerfile.split(
    "FROM orthanc-plugin-builder-base AS build-plugin-ohif\n", 1
)[1].split("\nFROM ", 1)[0]
batch_require(
    "COPY --from=ohifviewers . /viewer-src" in ohif_dist
    and "corepack prepare pnpm@11.5.2 --activate" in ohif_dist
    and "pnpm install --frozen-lockfile && " in ohif_dist
    and "APP_CONFIG=config/default.js QUICK_BUILD=true PUBLIC_URL=./ pnpm run build"
    in ohif_dist
    and "srx-his-pnpm-store-v1" in ohif_dist
    and "bun " not in ohif_dist
    and "COPY --from=build-ohif-dist /ohif-dist/ /local-sources/orthanc-ohif/OHIF/dist/"
    in ohif_stage
    and "/local-sources/ohif-viewers" not in ohif_stage,
    "OHIF is not built once from the pinned pnpm lockfile without its documentation workspace",
)

batch_require(
    "use_preinstalled_web_dependencies()" in builder
    and builder.count("if ! use_preinstalled_web_dependencies") == 2
    and "Preinstalled web dependency tree is missing" in builder
    and "pushd /local-sources/volview" in builder
    and "cp -a /local-sources/volview/. /tmp/" not in builder,
    "web plugin builds do not fail closed while reusing isolated dependencies",
)
batch_require(
    "/download-cache" not in dockerfile
    and "srx-his-orthanc-s3-third-party-downloads-v1" not in dockerfile,
    "the pruned S3 plugin's dedicated third-party download cache remains in the active build graph",
)

retained_download_caches = {
    "build-gdcm": (("gdcm", "/sources/ThirdPartyDownloads"),),
    "build-plugin-dicomweb": (("dicomweb", "/sources/ThirdPartyDownloads"),),
    "build-plugin-wsi": (
        ("wsi-viewer", "/sources/ViewerPlugin/ThirdPartyDownloads"),
        ("wsi-tools", "/sources/Applications/ThirdPartyDownloads"),
    ),
    "build-plugin-auth": (("authorization", "/sources/ThirdPartyDownloads"),),
    "build-plugin-neuro": (("neuro", "/sources/ThirdPartyDownloads"),),
    "build-plugin-stl": (("stl", "/sources/ThirdPartyDownloads"),),
    "build-stone-viewer": (
        ("stone-native", "/sources/Applications/StoneWebViewer/Plugin/ThirdPartyDownloads"),
    ),
    "build-oe2": (
        ("explorer2", "/sources/orthanc-explorer-2/ThirdPartyDownloads"),
    ),
    "build-plugin-volview": (("volview", "/sources/ThirdPartyDownloads"),),
    "build-plugin-ohif": (("ohif", "/sources/ThirdPartyDownloads"),),
}
for stage, caches in retained_download_caches.items():
    stage_marker = f" AS {stage}\n"
    stage_body = dockerfile.split(stage_marker, 1)[1].split("\nFROM ", 1)[0]
    for owner, target in caches:
        batch_require(
            f"id=srx-his-orthanc-{owner}-third-party-downloads-v1" in stage_body
            and f"target={target},sharing=locked" in stage_body,
            f"{stage} lacks persistent third-party source cache {owner}",
        )
batch_require(
    "id=srx-his-orthanc-stone-wasm-third-party-downloads-v1" in stone_wasm_stage
    and "target=/source/Applications/StoneWebViewer/WebAssembly/ThirdPartyDownloads,sharing=locked"
    in stone_wasm_stage,
    "Stone WASM third-party source archives lack a persistent owner cache",
)

wasm_dependencies = wasm_builder.split("COPY --from=emsdk", 1)[0]
batch_require(
    wasm_dependencies.count("apt-get -y update") == 1
    and wasm_dependencies.count("apt-get -y install") == 1
    and "--no-install-recommends" in wasm_dependencies
    and " nano " not in wasm_dependencies
    and "python3-pip" not in wasm_dependencies,
    "WASM builder dependencies remain split, recommended, or unused",
)
batch_require(
    "python3 -m venv --system-site-packages /opt/orthanc-auth-service" in auth_service
    and "/opt/orthanc-auth-service/bin/pip install -r /requirements.txt"
    in auth_service
    and 'ENV PATH="/opt/orthanc-auth-service/bin:${PATH}"' in auth_service
    and "RUN pip install" not in auth_service,
    "Orthanc auth service installs packages into the root system interpreter",
)
batch_require(
    "srx-his-orthanc-auth-pip-v1" in auth_service
    and "target=/root/.cache/pip,sharing=locked" in auth_service
    and "--no-cache-dir" not in auth_service,
    "Orthanc auth-service discards its Python wheel/download cache",
)
for sensitive_log_pattern in (
    r"logging\.(?:debug|info|warning|error)\([^\n]*\.json\(\)",
    r"logging\.(?:debug|info|warning|error)\([^\n]*token_value",
    r"logging\.(?:debug|info|warning|error)\([^\n]*\+ token\)",
    r"logging\.(?:debug|info|warning|error)\([^\n]*from token:",
):
    batch_require(
        re.search(sensitive_log_pattern, auth_service_sources) is None,
        "Orthanc auth-service logs token-bearing or resource-bearing payload data",
    )
for expected_state_warning in (
    'logging.warning("ENABLE_KEYCLOAK is set',
    'logging.warning("ENABLE_KEYCLOAK_API_KEYS is not set',
    'logging.warning("HTTP Basic auth is required',
    'logging.warning("EMAIL support is disabled',
    'logging.warning("PUBLIC_ORTHANC_ROOT is defined',
):
    batch_require(
        expected_state_warning not in auth_service_sources,
        "Orthanc auth-service reports normal configured startup state as a warning",
    )
batch_require(
    "apt-get" not in wasm_base
    and "RUN ls -al /" not in dockerfile
    and "RUN ls -al /scripts" not in dockerfile
    and "RUN ls -al /target" not in dockerfile,
    "Stone WASM stage retains a redundant apt repair or diagnostic-only layers",
)
batch_require(
    "libboost-program-options1.83.0" in runner_base,
    "runtime base is missing Boost.Program_options required by the WSI tools",
)
batch_require(
    "function AddToken(url)" in stl_three_viewer
    and "loader.setRequestHeader" not in stl_three_viewer
    and "AddToken('../../instances/' + instanceId + '/stl')" in stl_three_viewer
    and "function AddToken(url)" in stl_o3dv_viewer
    and "'Authorization'" not in stl_o3dv_viewer
    and "fetch(AddToken('../../instances/' + instanceId + '/stl'))" in stl_o3dv_viewer,
    "STL native viewers do not use the authorization plugin's resource-token GET argument",
)
batch_require(
    "function AddToken(url)" in wsi_viewer
    and "GetAuthorizationHeaders" not in wsi_viewer
    and "fetch(" not in wsi_viewer
    and "axios.defaults.params = Object.assign({}, axios.defaults.params, { token: sekmetToken });"
    in wsi_viewer
    and "return AddToken(tilesBaseUrl" in wsi_viewer,
    "WSI native viewer does not use the authorization plugin's resource-token GET argument for pyramid and tile requests",
)
batch_require(
    "request->headersKeys" not in oe2_plugin
    and "request->headersValues" not in oe2_plugin,
    "Orthanc Explorer 2 still logs inbound request headers and credentials",
)
batch_require(
    "const study = await this.getResourceStudy(resourceId, level);"
    in oe2_orthanc_api
    and '"OrthancId": study["ID"]' in oe2_orthanc_api
    and '"DicomUid": study["MainDicomTags"]["StudyInstanceUID"]'
    in oe2_orthanc_api
    and '"Level": \'study\'' in oe2_orthanc_api,
    "OE2 lower-level viewer links do not issue resource tokens at the configured study authorization level",
)
batch_require(
    ':resources="[resources]"' not in oe2_resource_button_group,
    "OE2 download links pass a nested resource array that prevents instant-token creation",
)
batch_require(
    "jquery" not in wsi_viewer.lower()
    and "jquery" not in wsi_viewer_html.lower()
    and '"/app/libs/jquery.min.js"' not in orthanc_config,
    "WSI native viewer retains its unavailable Legacy Explorer jQuery dependency or exemption",
)
batch_require(
    "constant(orthancConfig.authHeader())" not in orthanc_eip_sources
    and "constant(openmrsConfig.authHeader())" not in orthanc_eip_sources
    and orthanc_eip_sources.count('.method(orthancConfig, "authHeader")') == 2
    and orthanc_eip_sources.count('.method(openmrsConfig, "authHeader")') == 1,
    "Orthanc EIP freezes OAuth authorization at route construction instead of evaluating the token cache per exchange",
)
batch_require(
    "com.mysql.jdbc.Driver" not in orthanc_eip_sources
    and "spring.jpa.database-platform=org.hibernate.dialect.MariaDBDialect"
    in orthanc_eip_sources
    and "spring.jpa.properties.jakarta.persistence.database-product-name=MariaDB"
    in orthanc_eip_sources
    and "spring.jpa.properties.jakarta.persistence.database-major-version=10"
    in orthanc_eip_sources
    and "spring.jpa.properties.jakarta.persistence.database-minor-version=11"
    in orthanc_eip_sources
    and "spring.openmrs-datasource.dialect=" not in orthanc_eip_sources
    and "spring.mngt-datasource.dialect=" not in orthanc_eip_sources
    and "com.mysql.cj.jdbc.Driver" in orthanc_eip_sources
    and "<exclude>logback.xml</exclude>" in orthanc_eip_pom,
    "Orthanc EIP retains the legacy JDBC driver, an unconsumed or wrong MariaDB dialect/version property, or duplicate logging resource",
)
batch_require(
    "eip.app.scan.packages=org.openmrs.eip.*" in orthanc_eip_sources
    and "camel.springboot.routes-include-pattern=classpath:camel/*.xml,classpath:routes/*.xml,file:routes/*.xml"
    in orthanc_eip_sources
    and "camel.springboot.java-routes-exclude-pattern=" not in orthanc_eip_sources
    and "\ndb-event.destinations=" not in orthanc_eip_sources
    and "\neip.watchedTables=" not in orthanc_eip_sources
    and "db-event.retry.interval=${DB_EVENT_RETRY_INTERVAL:1800000}"
    in orthanc_eip_sources
    and "db-event.retry.initial.delay=${DB_EVENT_RETRY_INITIAL_DELAY:120000}"
    in orthanc_eip_sources
    and "eip.imaging.modality=${EIP_IMAGING_MODALITY:}" in orthanc_eip_sources
    and "eip.imaging.stationAet=${EIP_IMAGING_STATION_AET:}" in orthanc_eip_sources
    and "eip.imaging.poll.initialDelayMillis=${EIP_IMAGING_POLL_INITIAL_DELAY_MILLIS:10000}"
    in orthanc_eip_sources
    and "eip.imaging.poll.intervalMillis=${EIP_IMAGING_POLL_INTERVAL_MILLIS:10000}"
    in orthanc_eip_sources,
    "Orthanc EIP does not activate the shared ServiceRequest watcher with its native retry closure or retain the four approved imaging inputs",
)
batch_require(
    "EIP_FHIR_RESOURCES=ServiceRequest" in orthanc_eip_compose
    and "EIP_IMAGING_MODALITY=${EIP_IMAGING_MODALITY:-}" in orthanc_eip_compose
    and "EIP_IMAGING_STATION_AET=${EIP_IMAGING_STATION_AET:-}" in orthanc_eip_compose
    and "EIP_IMAGING_POLL_INITIAL_DELAY_MILLIS=${EIP_IMAGING_POLL_INITIAL_DELAY_MILLIS:-10000}"
    in orthanc_eip_compose
    and "EIP_IMAGING_POLL_INTERVAL_MILLIS=${EIP_IMAGING_POLL_INTERVAL_MILLIS:-10000}"
    in orthanc_eip_compose,
    "Orthanc EIP Compose does not select ServiceRequest or carry the four approved imaging inputs",
)
orthanc_eip_refresh = "orthanc-eip-identity-refresh"
identity_step = srx_compose.index("run_deploy_release_step identity-reconciliation")
orthanc_preflight_step = srx_compose.index(
    "run_deploy_release_step orthanc-eip-authorization-preflight",
    identity_step,
)
orthanc_refresh_step = srx_compose.index(
    "run_deploy_release_step orthanc-eip-identity-refresh",
    orthanc_preflight_step,
)
batch_require(
    "orthanc-eip-hold" in srx_compose
    and "--scale eip-openmrs-orthanc=0" in srx_compose
    and "orthanc-eip-authorization-preflight" in srx_compose
    and "ORTHANC_EIP_PREFLIGHT=PASS token=issued auth_service=accepted studies_http=200 worklists_http=200"
    in srx_compose
    and orthanc_eip_refresh in srx_compose
    and identity_step < orthanc_preflight_step < orthanc_refresh_step
    and "--force-recreate --wait --wait-timeout 180 eip-openmrs-orthanc" in srx_compose
    and "ORTHANC_EIP_FIRST_START=PASS authorization_rejections=0 watcher=active reconciliation=complete cursor=present"
    in srx_compose
    and "D20_ORTHANC_EIP=PASS poll=completed reconciliation=complete cursor=present authorization_rejections=0 watcher=active dialect_warnings=0"
    in d20_runtime_verifier
    and "statusCode: (401|403)" in d20_runtime_verifier
    and "shared-watcher-not-active" in d20_runtime_verifier
    and "debezium-mysqlconnector" in d20_runtime_verifier
    and "HHH000511" in d20_runtime_verifier,
    "release convergence does not refresh and functionally read back the Orthanc EIP after identity reconciliation",
)
batch_require(
    builder_base.count("\nRUN ") == 1
    and "RUN mkdir /orthanc_auth_service" not in auth_service
    and "RUN mkdir -p /downloads/wasm-binaries/StoneWebViewer" not in dockerfile,
    "builder or Stone/auth assembly retains redundant metadata-only layers",
)
batch_require(
    runner_base.count("\nRUN ") == 1 and "--no-install-recommends" in runner_base,
    "runner base still installs recommended-package noise or extra metadata layers",
)
for explicit_wasm_dependency in ("bzip2", "ca-certificates", "patch", "python3", "xz-utils"):
    batch_require(
        explicit_wasm_dependency in wasm_dependencies,
        f"WASM bootstrap relies on implicit package {explicit_wasm_dependency}",
    )
for unused_lsb_input in (
    "alien",
    "g++-4.8",
    "lsb-core",
    "wget",
    "download-lsb.sh",
    "LSB_SDK_SHA256",
    "srx-his-orthanc-lsb-sdk-downloads-v1",
):
    batch_require(
        unused_lsb_input not in wasm_builder,
        f"dedicated Stone WASM builder retains unused LSB input {unused_lsb_input}",
    )
batch_require(
    not WASM_LSB_DOWNLOAD.exists(),
    "unused LSB bootstrap script remains in the dedicated Stone WASM context",
)

batch_require(
    "Orthanc::PixelFormat format = Orthanc::PixelFormat_Grayscale8;"
    in neuro_frame_decoder
    and "Orthanc::PixelFormat format;" not in neuro_frame_decoder,
    "Neuro frame consistency check retains an uninitialized pixel format",
)
batch_require(
    'printf("[%s] (%lu) = ", it->c_str(),'
    in neuro_unit_test_main
    and "static_cast<unsigned long>(tag.GetSize())" in neuro_unit_test_main
    and 'printf("[%s] (%d) = ", it->c_str(), tag.GetSize())'
    not in neuro_unit_test_main,
    "Neuro diagnostic test prints size_t through an incompatible format",
)
batch_require(
    "find_package(Doxygen QUIET)" in orthanc_server_cmake,
    "optional Orthanc server documentation discovery emits a missing-Doxygen warning",
)
batch_require(
    "core-js" not in volview_package["dependencies"]
    and volview_lock["packages"]["node_modules/core-js"]["version"] == "3.47.0",
    "VolView retains the deprecated core-js 3.22 runtime",
)
batch_require(
    "babel-eslint" not in volview_package["devDependencies"]
    and "node_modules/babel-eslint" not in volview_lock["packages"],
    "VolView installs its unused retired babel-eslint parser",
)
for chunk_boundary in ("return 'vtk.js';", "itk-wasm", "aws-sdk"):
    batch_require(
        chunk_boundary in volview_vite,
        f"VolView does not isolate its {chunk_boundary} production bundle boundary",
    )
batch_require(
    "vtk-${vtkModule" not in volview_vite,
    "VolView fragments the upstream single vtk.js runtime boundary",
)
batch_require(
    volview_package["dependencies"].get("@mdi/font") == "7.4.47"
    and volview_lock["packages"]["node_modules/@mdi/font"]["version"] == "7.4.47"
    and "@mdi/font/css/materialdesignicons.css" in volview_vuetify
    and "fonts.googleapis.com" not in volview_index
    and "cdn.jsdelivr.net" not in volview_index,
    "VolView depends on mutable external runtime font or icon assets",
)
batch_require(
    "fonts.googleapis.com" not in ohif_index
    and "fonts.gstatic.com" not in ohif_index
    and "fonts.googleapis.com" not in ohif_tailwind,
    "OHIF depends on an external runtime font",
)
batch_require(
    "workerSrc = 'js/pdf.worker.js'" in stone_pdf_viewer
    and "cdn.jsdelivr.net" not in stone_pdf_viewer,
    "Stone loads its PDF worker from an external runtime CDN",
)
batch_require(
    "gzip on;" in orthanc_proxy
    and "application/javascript" in orthanc_proxy
    and "gzip_vary on;" in orthanc_proxy
    and 'Cache-Control "no-transform"' not in orthanc_proxy,
    "the PACS proxy does not compress immutable viewer bundles",
)
for endpoint in (
    "WebServiceUserProfileUrl",
    "WebServiceTokenValidationUrl",
    "WebServiceTokenCreationBaseUrl",
    "WebServiceTokenDecoderUrl",
):
    batch_require(
        endpoint in orthanc_config,
        f"Orthanc authorization omits the exact upstream {endpoint} route",
    )
batch_require(
    "WebServiceRootUrl" not in orthanc_config and '"/system"' in orthanc_config,
    "Orthanc authorization synthesizes unsupported settings traffic or checks its health probe",
)
batch_require(
    "chunkSizeWarningLimit" not in volview_vite,
    "VolView hides oversized production bundles by raising the warning limit",
)
batch_require(
    "populateAuthorizationToken();" in volview_app
    and "stripTokenFromUrl();" in volview_app
    and "setGlobalHeader('Authorization', `Bearer ${urlParams.token}`)"
    in volview_token
    and "params.delete('token');" in volview_token
    and "const response = await $fetch(url);" in volview_fetch
    and "export const globalHeaders = new Headers();" in volview_fetch
    and "fetchFn: typeof fetch = $fetch" in volview_request_pool
    and "const headers = Object.fromEntries(globalHeaders.entries());"
    in volview_dicom_web_api
    and "headers," in volview_dicom_web_api,
    "VolView does not propagate the Orthanc publication token through every remote fetch path before removing it from the URL",
)
batch_require(
    "-ffile-prefix-map=${orthanc_source_root}/=" in orthanc_compiler_cmake
    and "-ffile-prefix-map=${CMAKE_BINARY_DIR}/=" in orthanc_compiler_cmake,
    "Orthanc targets do not sanitize compiler source/build paths reproducibly",
)
for source_name, source in (
    ("DicomTls.cpp", orthanc_dicom_tls),
    ("OrthancInitialization.cpp", orthanc_initialization),
):
    batch_require(
        "undef __FILE__" not in source and "define __FILE__ __ORTHANC_FILE__" not in source,
        f"{source_name} redefines the compiler builtin __FILE__ macro",
    )
batch_require(
    "PreventProtobufDirectoryLeaks.py" not in orthanc_server_cmake
    and not ORTHANC_PROTOBUF_PATH_REWRITER.exists(),
    "generated Orthanc Protobuf sources still rewrite the compiler builtin __FILE__ macro",
)
batch_require(
    "find_package(Boost COMPONENTS regex system thread)" in authorization_cmake,
    "Authorization omits its direct Boost.Thread link dependency",
)
batch_require(
    "DefineSourceBasenameForTarget(UnitTests)" in authorization_cmake,
    "Authorization UnitTests leak full source paths through __ORTHANC_FILE__",
)
for configured_message in (
    "url defined for Token Validation",
    "url defined for User Profile",
    "base url defined for Token Creation",
    "settings-roles url defined",
    "Registering Incoming HTTP Request Filter",
):
    batch_require(
        f'LOG(INFO) << "Authorization plugin: {configured_message}'
        in authorization_plugin,
        "Orthanc Authorization reports normal configured startup state as a warning",
    )
batch_require(
    'LOG(INFO) << "Authorization plugin: adding a new permission pattern:'
    in authorization_permission_parser,
    "Orthanc Authorization reports normal permission registration as a warning",
)

wsi_build = builder.split('elif [[ $target == "orthanc-wsi" ]]', 1)[1].split(
    'elif [[ $target == "orthanc-stone-so" ]]', 1
)[0]
batch_require(
    "-DUSE_SYSTEM_GOOGLE_TEST=ON" not in wsi_build,
    "WSI receives a GoogleTest option that neither active CMake project owns",
)

batch_require(
    "+++ pixman-0.46.4/pixman/pixman-glyph.c" in stone_pixman_patch
    and stone_pixman_patch.count("#if defined(__GNUC__) && defined(__i386__)") == 1,
    "Stone Pixman still applies the x86 stack-realignment attribute to WebAssembly glyph compositing",
)
stl_system_framework = stl_cmake.split(
    'if (ORTHANC_FRAMEWORK_SOURCE STREQUAL "system")', 1
)[1].split("else()", 1)[0]
batch_require(
    "include(FindDCMTK)" in stl_system_framework
    and "find_package(ZLIB REQUIRED)" in stl_system_framework
    and "${DCMTK_LIBRARIES}" in stl_cmake.split("target_link_libraries(", 1)[1]
    and "${ZLIB_LIBRARIES}" in stl_cmake.split("target_link_libraries(", 1)[1],
    "STL does not directly link the DCMTK and zlib libraries it consumes",
)
batch_require(
    'set(HAVE_OPENSSL_PROTOTYPE_SSL_CTX_SET0_TMP_DH_PKEY 1)'
    in dcmtk_configuration,
    "bundled DCMTK selects deprecated OpenSSL 3 DH APIs despite EVP support",
)
batch_require(
    'if (FirstRun)' in vtk_configuration
    and 'COMMAND git apply' in vtk_configuration
    and '${CMAKE_CURRENT_LIST_DIR}/vtk-7.1.1-upstream-warnings.patch'
    in vtk_configuration,
    "STL does not apply the pinned VTK 7.1.1 correction through its source owner",
)
malformed_patch_hunks = []
for patch_name, patch_text in (
    ("e2fsprogs", e2fsprogs_patch),
    ("Stone Pixman", stone_pixman_patch),
    ("STL VTK", vtk_patch),
):
    malformed_patch_hunks.extend(
        f"{patch_name}: {failure}"
        for failure in malformed_unified_diff_hunks(patch_text)
    )
batch_require(
    not malformed_patch_hunks,
    "Orthanc pinned source corrections contain malformed unified-diff hunks: "
    + "; ".join(malformed_patch_hunks),
)
for marker, message in (
    (
        "void (*DeleteFunction)(void*);",
        "VTK buffers do not retain their actual deallocator",
    ),
    (
        "new unsigned char [numValues]",
        "VTK bit unpacking allocates fewer output bytes than requested",
    ),
    (
        "numTuples == 0 || numComp <= 0",
        "VTK range calculation admits a negative allocation component count",
    ),
    (
        "int someVal = 0;",
        "VTK integer-vector key passes uninitialized storage",
    ),
    (
        "delete [] variableName;",
        "VTK variable lookup correction is missing",
    ),
    (
        "std::bind(std::divides<T>(), std::placeholders::_1, denum)",
        "VTK retains the deprecated bind2nd implementation",
    ),
    (
        "buffer[KWSYSPE_PIPE_BUFFER_SIZE - 1] = '\\0';",
        "VTK KWSys does not terminate a bounded process error string",
    ),
    (
        "+struct hash_select1st\n {",
        "VTK hash_map retains deprecated unary_function inheritance",
    ),
    (
        "+struct _Identity\n {",
        "VTK hash_set retains deprecated unary_function inheritance",
    ),
):
    batch_require(marker in vtk_patch, message)
batch_require(
    vtk_patch.count("typedef std::bidirectional_iterator_tag iterator_category;") >= 2,
    "VTK utf8 iterators retain deprecated std::iterator inheritance",
)

native_build_commands = [
    line.strip()
    for line in builder.splitlines()
    if line.strip().startswith(("make", "cmake --build"))
]
batch_require(
    all(not command.startswith("make") for command in native_build_commands)
    and all("--parallel 6" in command for command in native_build_commands),
    "native Orthanc targets do not share the Director-approved six-job build bound",
)
batch_require(
    "SRX_SOURCE_REVISION" not in auth_service,
    "auth-service revision metadata invalidates its dependency-install layer",
)
batch_require(
    'SRX_SOURCE_REVISION = "${SRX_SOURCE_REVISION}"'
    not in orthanc_auth_target
    and '"org.opencontainers.image.revision" = "${SRX_SOURCE_REVISION}"'
    in orthanc_auth_target,
    "auth-service must receive final-image provenance without a volatile Docker build argument",
)
for target_name, target_body in (
    ("runner", orthanc_runner_base_target),
    ("native builder", orthanc_builder_base_target),
    ("WASM builder", orthanc_wasm_builder_target),
):
    batch_require(
        '"org.opencontainers.image.revision"' not in target_body,
        f"Orthanc {target_name} base carries volatile release provenance into dependent cache keys",
    )
batch_require(
    '"org.opencontainers.image.revision" = "${SRX_SOURCE_REVISION}"'
    in orthanc_target,
    "the final Orthanc release image lost its source-revision provenance",
)
batch_require(
    "restic-compose-backup.quiesce-order: 20" in orthanc_compose
    and "restic-compose-backup.volumes: true" in orthanc_compose
    and "restic-compose-backup.volumes.include: \"orthanc-db\""
    in orthanc_compose,
    "Orthanc SQLite/index and DICOM objects are not one quiesced backup volume",
)
batch_require(
    "restic-compose-backup.quiesce-order: 10" in orthanc_eip_compose
    and "restic-compose-backup.volumes: true" in orthanc_eip_compose
    and "restic-compose-backup.volumes.include: \"eip-home-orthanc\""
    in orthanc_eip_compose,
    "the Orthanc EIP home is not quiesced and backed up with MariaDB",
)
batch_require(
    "def quiesce_order(self)" in backup_containers
    and "def containers_for_quiesce(self)" in backup_containers
    and "with containers.quiesced():" in backup_cli
    and "finally:" in backup_containers
    and "reversed(stopped)" in backup_containers,
    "Restic does not restore initially-running services after a quiesced backup attempt",
)
batch_require(
    "/opt/srx-his-secrets-state/lifecycle.lock:/run/srx-his-locks/lifecycle.lock:ro"
    in d20_compose
    and "SRX_LIFECYCLE_LOCK_PATH: /run/srx-his-locks/lifecycle.lock"
    in backup_compose
    and "fcntl.LOCK_EX | fcntl.LOCK_NB" in backup_cli
    and "Backup deferred: release lifecycle owns" in backup_cli,
    "scheduled Restic backup can overlap a release lifecycle",
)
batch_require(
    "pause_backup_scheduler_for_release()" in srx_compose
    and "resume_backup_scheduler_after_release_failure()" in srx_compose
    and 'docker stop --time 30 "$backup_scheduler_id"' in srx_compose
    and "restic-compose-backup.process-${COMPOSE_PROJECT_NAME}=True"
    in srx_compose
    and 'docker start "$backup_scheduler_id"' in srx_compose
    and "trap resume_backup_scheduler_after_release_failure EXIT" in srx_compose,
    "release convergence cannot safely bootstrap from a backup scheduler without lifecycle locking",
)

if batch_failures:
    for failure in batch_failures:
        print(f"ORTHANC_BUILD_SCOPE_CONTRACT=FAIL {failure}")
    raise SystemExit(1)

print("ORTHANC_BUILD_SCOPE_CONTRACT=PASS")
