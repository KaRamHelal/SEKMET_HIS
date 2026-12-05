#!/usr/bin/env sh
# Runs inside a pinned upstream JRE container (see docs/operations/fhir-validator.md).
# Never prints a secret. Fails closed on any pin/checksum mismatch before any
# network call to Keycloak or the FHIR endpoint. Writes full run output under
# the bind-mounted /runs directory and prunes it to a bounded retention
# window. This is a diagnostic aid, not an authority — see the Boundaries
# section of the doc above before treating a result as a defect record.
set -u

pin_file="$(dirname "$0")/validator-pin.csv"
surface_filter="$(dirname "$0")/capability-surface.jq"
contract_file="${SRX_FHIR_CAPABILITY_CONTRACT:-/contract/fhir-clinical-exchange-capability.json}"
sample_size="${SRX_FHIR_VALIDATOR_SAMPLE:-5}"
cache_dir="${SRX_FHIR_VALIDATOR_CACHE_DIR:-/cache}"
runs_dir="${SRX_FHIR_VALIDATOR_RUNS_DIR:-/runs}"
retain_days="${SRX_FHIR_VALIDATOR_RETAIN_DAYS:-90}"
retain_min_runs="${SRX_FHIR_VALIDATOR_RETAIN_MIN_RUNS:-20}"

fail() {
    echo "FHIR_VALIDATOR_RUNTIME=FAIL reason=$1" >&2
    exit 1
}

for tool in curl jq; do
    command -v "$tool" >/dev/null 2>&1 || {
        apt-get update -qq && apt-get install -y -qq curl jq >/dev/null 2>&1
    } || fail "${tool}-unavailable"
    command -v "$tool" >/dev/null 2>&1 || fail "${tool}-unavailable"
done
command -v java >/dev/null 2>&1 || fail "java-unavailable"
command -v sha256sum >/dev/null 2>&1 || fail "sha256sum-unavailable"

[ -f "$pin_file" ] || fail "pin-file-missing"

pin_row=$(awk -F, '$1 == "tools/fhir-validator" && $6 == "validator_cli.jar" {print; exit}' "$pin_file")
[ -n "$pin_row" ] || fail "pin-row-missing"

download_url=$(printf '%s\n' "$pin_row" | awk -F, '{print $4}')
release_tag=$(printf '%s\n' "$pin_row" | awk -F, '{print $5}')
pinned_sha256=$(printf '%s\n' "$pin_row" | awk -F, '{print $7}')
[ -n "$download_url" ] && [ -n "$release_tag" ] && [ -n "$pinned_sha256" ] || fail "pin-row-incomplete"

mkdir -p "$cache_dir" "$runs_dir" || fail "cache-or-runs-dir-unwritable"
jar_path="${cache_dir}/validator_cli-${release_tag}.jar"

if [ ! -f "$jar_path" ]; then
    curl -fsSL -o "$jar_path" "$download_url" || {
        rm -f "$jar_path"
        fail "jar-download-failed"
    }
fi

# Always re-verify, even on a cache hit: a cache is not a trust boundary.
actual_sha256=$(sha256sum "$jar_path" | awk '{print $1}')
if [ "$actual_sha256" != "$pinned_sha256" ]; then
    rm -f "$jar_path"
    fail "jar-checksum-mismatch expected=${pinned_sha256} actual=${actual_sha256}"
fi

# --- checksum gate passed; only now may this script reach the network for
#     anything other than fetching the pinned jar itself. ---

# Authenticate the way an external machine client does: OAuth client
# credentials through the facade's service-account path, never a human login.
client_id="${OAUTH_CLIENT_ID:-eip}"
client_secret="${OAUTH_CLIENT_SECRET:-}"
fhir_base="${SEKMET_FHIR_BASE_URL:-https://sekmet-clinical.example.org/openmrs/ws/fhir2/R4}"
auth_base="${SEKMET_AUTH_BASE_URL:-https://sekmet-auth.example.org}"
[ -f "$contract_file" ] || fail "capability-contract-missing (mount contracts/fhir-clinical-exchange-capability.json at /contract)"

run_id=$(date -u +%Y%m%dT%H%M%SZ)
run_dir="${runs_dir}/${run_id}"
mkdir -p "$run_dir" || fail "run-dir-unwritable"

token=""
if [ -n "$client_secret" ]; then
    token_body=$(curl -fsS \
        --data-urlencode "grant_type=client_credentials" \
        --data-urlencode "client_id=${client_id}" \
        --data-urlencode "client_secret=${client_secret}" \
        "${auth_base}/realms/sekmet/protocol/openid-connect/token") || fail "oauth-token-request-failed"
    token=$(printf '%s' "$token_body" | sed -n 's/.*"access_token":"\([^"]*\)".*/\1/p')
    [ -n "$token" ] || fail "oauth-token-missing-in-response"
fi

# Capability discovery is decided public (the facade whitelist); an external
# client reads it before holding a token. Record what an anonymous caller gets.
metadata_http=$(curl -sS -o "${run_dir}/metadata.json" -w '%{http_code}' "${fhir_base}/metadata" 2>"${run_dir}/metadata.err")
discovery="authenticated"
if [ "$metadata_http" = "200" ]; then
    discovery="public"
else
    [ -n "$token" ] || fail "OAUTH_CLIENT_SECRET-required (metadata is not public, http=${metadata_http})"
    metadata_http=$(curl -sS -H "Authorization: Bearer ${token}" -o "${run_dir}/metadata.json" -w '%{http_code}' "${fhir_base}/metadata" 2>"${run_dir}/metadata.err")
fi
[ "$metadata_http" = "200" ] || fail "metadata-fetch-failed http=${metadata_http}"

# Canonical URLs in the statement must be resolvable by an external caller.
internal_refs=$(grep -o 'http://openmrs:8080' "${run_dir}/metadata.json" | wc -l | tr -d ' ')

# The validator loads only packages and never dereferences an advertised
# OperationDefinition, so resolve each one exactly as an external client would.
unresolved_definitions=0
grep -o '"definition"[[:space:]]*:[[:space:]]*"[^"]*"' "${run_dir}/metadata.json" \
    | sed 's/.*"\([^"]*\)"$/\1/' | sort -u >"${run_dir}/operation-definitions.txt"
while IFS= read -r definition_url; do
    [ -n "$definition_url" ] || continue
    if [ -n "$token" ]; then
        definition_http=$(curl -sS -o /dev/null -w '%{http_code}' -H "Authorization: Bearer ${token}" "$definition_url")
    else
        definition_http=$(curl -sS -o /dev/null -w '%{http_code}' "$definition_url")
    fi
    printf '%s %s\n' "$definition_http" "$definition_url" >>"${run_dir}/operation-definitions-resolved.txt"
    [ "$definition_http" = "200" ] || unresolved_definitions=$((unresolved_definitions + 1))
done <"${run_dir}/operation-definitions.txt"

# FHIR-P02: the live surface must equal the published contract exactly.
jq -S -f "$surface_filter" "${run_dir}/metadata.json" >"${run_dir}/live-surface.json" || fail "surface-normalize-failed"
jq -S '.surface' "$contract_file" >"${run_dir}/published-surface.json" || fail "contract-unreadable"
surface="match"
if ! diff -u "${run_dir}/published-surface.json" "${run_dir}/live-surface.json" >"${run_dir}/surface-drift.diff"; then
    surface="drift"
fi

# FHIR-P06: validate a sample of every resource in the supported scope, read as
# an external client reads it. Instance bodies may carry clinical content, so
# they are validated and deleted; only the validator's outcomes are retained.
[ -n "$token" ] || fail "instance-validation-requires-auth (set OAUTH_CLIENT_SECRET)"
instance_dir="${run_dir}/instances"
mkdir -p "$instance_dir"
fetch_failures=0
for resource in $(jq -r '.supportedScope.resources[]' "$contract_file"); do
    query="_count=${sample_size}"
    if [ "$resource" = "Procedure" ]; then
        # Procedure supports only the patient search parameter (published profile).
        sample_patient=$(jq -r '.entry[0].resource.id // empty' "${instance_dir}/Patient.json" 2>/dev/null)
        query="patient=${sample_patient}&_count=${sample_size}"
    fi
    fetch_http=$(curl -sS -H "Authorization: Bearer ${token}" -H 'Accept: application/fhir+json' \
        -o "${instance_dir}/${resource}.json" -w '%{http_code}' "${fhir_base}/${resource}?${query}")
    printf '%s %s\n' "$fetch_http" "$resource" >>"${run_dir}/instance-fetch.txt"
    [ "$fetch_http" = "200" ] || fetch_failures=$((fetch_failures + 1))
done

java -jar "$jar_path" "${run_dir}/metadata.json" "$instance_dir"/*.json -version 4.0.1 \
    -output "${run_dir}/outcome.json" >"${run_dir}/validator-stdout.txt" 2>"${run_dir}/validator-stderr.txt"
validator_rc=$?
rm -rf "$instance_dir"
check_type="metadata+instances"

issue_count=0
error_count=0
if [ -f "${run_dir}/outcome.json" ]; then
    issue_count=$(grep -o '"severity"' "${run_dir}/outcome.json" | wc -l | tr -d ' ')
    error_count=$(grep -o '"severity"[[:space:]]*:[[:space:]]*"\(error\|fatal\)"' "${run_dir}/outcome.json" | wc -l | tr -d ' ')
fi

# Per input file: error/fatal counts, so a failure names the resource it came from.
jq -r '(if .resourceType == "Bundle" then [.entry[].resource] else [.] end)[]
        | ((.extension // [])[] | select(.url | endswith("operationoutcome-file")) | .valueString) as $file
        | "\($file | split("/")[-1]) \([.issue[]? | select(.severity == "error" or .severity == "fatal")] | length)"' \
    "${run_dir}/outcome.json" >"${run_dir}/errors-by-file.txt" 2>/dev/null || true

verdict="PASS"
[ "$validator_rc" -eq 0 ] && [ "$error_count" -eq 0 ] || verdict="FAIL"
[ "$discovery" = "public" ] || verdict="FAIL"
[ "$internal_refs" -eq 0 ] || verdict="FAIL"
[ "$unresolved_definitions" -eq 0 ] || verdict="FAIL"
[ "$surface" = "match" ] || verdict="FAIL"
[ "$fetch_failures" -eq 0 ] || verdict="FAIL"

printf '{"run_id":"%s","check_type":"%s","verdict":"%s","issue_count":%s,"error_count":%s,"discovery":"%s","internal_refs":%s,"unresolved_definitions":%s,"surface":"%s","instance_fetch_failures":%s}\n' \
    "$run_id" "$check_type" "$verdict" "$issue_count" "$error_count" "$discovery" "$internal_refs" "$unresolved_definitions" "$surface" "$fetch_failures" >>"${runs_dir}/index.ndjson"

# Retention: keep every run within retain_days, and always keep at least the
# most recent retain_min_runs regardless of age.
total_runs=$(find "$runs_dir" -mindepth 1 -maxdepth 1 -type d | wc -l | tr -d ' ')
if [ "$total_runs" -gt "$retain_min_runs" ]; then
    find "$runs_dir" -mindepth 1 -maxdepth 1 -type d -mtime "+${retain_days}" -print | sort | \
        head -n "$((total_runs - retain_min_runs))" | while IFS= read -r old_run; do
            rm -rf "$old_run"
        done
fi

echo "FHIR_VALIDATOR_RUNTIME=${verdict} check=${check_type} issues=${issue_count} errors=${error_count} discovery=${discovery} internal_refs=${internal_refs} unresolved_definitions=${unresolved_definitions} surface=${surface} instance_fetch_failures=${fetch_failures} run=${run_id}"
[ "$verdict" = "PASS" ]
