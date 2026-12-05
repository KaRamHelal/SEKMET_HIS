#!/usr/bin/env sh
# Run inside eip-odoo-openmrs. This optional live verifier never prints secrets
# and records every boundary result before returning non-zero.
set -u

invoice_id=${SRX_C6_INVOICE_ID:-}
invoice_number=${SRX_C6_INVOICE_NUMBER:-}
patient_uuid=${SRX_C6_PATIENT_UUID:-}

results=""
record() {
    gate=$1
    status=$2
    detail=$3
    results="${results}${gate}|${status}|${detail}\n"
}

token_body=$(wget -qO- \
    --header='Content-Type: application/x-www-form-urlencoded' \
    --post-data="grant_type=client_credentials&client_id=${OAUTH_CLIENT_ID}&client_secret=${OAUTH_CLIENT_SECRET}&scope=${OAUTH_CLIENT_SCOPE}" \
    "${OAUTH_ACCESS_TOKEN_URL}" 2>/tmp/c6-token.err) || token_rc=$?
token_rc=${token_rc:-0}
token=$(printf '%s' "$token_body" | sed -n 's/.*"access_token":"\([^"]*\)".*/\1/p')

if [ -z "$invoice_id" ] || [ -z "$invoice_number" ] || [ -z "$patient_uuid" ]; then
    record B10 FAIL "native-proof-metadata-unavailable"
    record B12_READ FAIL "native-proof-metadata-unavailable"
    record B12_SEARCH FAIL "native-proof-metadata-unavailable"
elif [ "$token_rc" -ne 0 ] || [ -z "$token" ]; then
    record B10 FAIL "oauth-token-unavailable rc=${token_rc}"
    record B12_READ FAIL "oauth-token-unavailable rc=${token_rc}"
    record B12_SEARCH FAIL "oauth-token-unavailable rc=${token_rc}"
else
    read_err=/tmp/c6-invoice-read.err
    read_body=/tmp/c6-invoice-read.json
    : >"$read_err"
    : >"$read_body"
    wget -q -S -O "$read_body" \
        --header="Authorization: Bearer ${token}" \
        --header='Accept: application/fhir+json' \
        --header='Content-Type: application/x-www-form-urlencoded' \
        --post-data="_id=${invoice_id}" \
        'http://openmrs:8080/openmrs/ws/fhir2/R4/Invoice/_search' 2>"$read_err" || read_rc=$?
    read_rc=${read_rc:-0}
    read_http=$(awk '/^  HTTP\// {code=$2} END {print code}' "$read_err")
    read_total=$(sed -n 's/.*"total"[[:space:]]*:[[:space:]]*\([0-9][0-9]*\).*/\1/p' "$read_body" | head -1)
    if [ "$read_rc" -eq 0 ] && [ "$read_http" = 200 ] && grep -q '"resourceType"[[:space:]]*:[[:space:]]*"Bundle"' "$read_body" && [ "${read_total:-0}" -eq 1 ]; then
        record B12_READ PASS "http=${read_http} id=${invoice_id} total=${read_total}"
    else
        read_code=$(sed -n 's/.*"code"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$read_body" | head -1)
        record B12_READ FAIL "rc=${read_rc} http=${read_http:-none} total=${read_total:-none} code=${read_code:-none}"
    fi

    search_err=/tmp/c6-invoice-search.err
    search_body=/tmp/c6-invoice-search.json
    : >"$search_err"
    : >"$search_body"
    encoded_number=$(printf '%s' "$invoice_number" | sed 's|/|%2F|g; s| |%20|g')
    wget -q -S -O "$search_body" \
        --header="Authorization: Bearer ${token}" \
        --header='Accept: application/fhir+json' \
        --header='Content-Type: application/x-www-form-urlencoded' \
        --post-data="identifier=https%3A%2F%2Fsekmet-his.org%2Ffhir%2Fidentifier%2Fodoo-account-move-name%7C${encoded_number}&_count=5" \
        'http://openmrs:8080/openmrs/ws/fhir2/R4/Invoice/_search' 2>"$search_err" || search_rc=$?
    search_rc=${search_rc:-0}
    search_http=$(awk '/^  HTTP\// {code=$2} END {print code}' "$search_err")
    search_total=$(sed -n 's/.*"total"[[:space:]]*:[[:space:]]*\([0-9][0-9]*\).*/\1/p' "$search_body" | head -1)
    if [ "$search_rc" -eq 0 ] && [ "$search_http" = 200 ] && grep -q '"resourceType"[[:space:]]*:[[:space:]]*"Bundle"' "$search_body" && [ "${search_total:-0}" -ge 1 ]; then
        record B12_SEARCH PASS "http=${search_http} invoice=${invoice_number} total=${search_total}"
    else
        search_code=$(sed -n 's/.*"code"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$search_body" | head -1)
        record B12_SEARCH FAIL "rc=${search_rc} http=${search_http:-none} total=${search_total:-none} code=${search_code:-none}"
    fi

    finance_err=/tmp/c6-finance.err
    finance_body=/tmp/c6-finance.json
    : >"$finance_err"
    : >"$finance_body"
    wget -q -S -O "$finance_body" \
        --header="Authorization: Bearer ${token}" \
        --header='Accept: application/json' \
        "http://openmrs:8080/openmrs/ws/rest/v1/erp/patients/${patient_uuid}/financial-summary" 2>"$finance_err" || finance_rc=$?
    finance_rc=${finance_rc:-0}
    finance_http=$(awk '/^  HTTP\// {code=$2} END {print code}' "$finance_err")
    if [ "$finance_rc" -eq 0 ] && [ "$finance_http" = 200 ] && grep -q "$patient_uuid" "$finance_body"; then
        record B10 PASS "http=${finance_http} canonical-patient=true bytes=$(wc -c < "$finance_body")"
    else
        record B10 FAIL "rc=${finance_rc} http=${finance_http:-none} canonical-patient=false bytes=$(wc -c < "$finance_body")"
    fi
fi

printf 'C6_EXTERNAL_SUMMARY\n%b' "$results"
rm -f /tmp/c6-token.err /tmp/c6-invoice-read.err /tmp/c6-invoice-read.json \
    /tmp/c6-invoice-search.err /tmp/c6-invoice-search.json \
    /tmp/c6-finance.err /tmp/c6-finance.json
failures=$(printf '%b' "$results" | awk -F'|' '$2 == "FAIL" {n++} END {print n+0}')
if [ "$failures" -eq 0 ]; then
    echo "ODOO_AUTHORITY_BOUNDARIES=PASS checks=3"
    exit 0
fi
echo "ODOO_AUTHORITY_BOUNDARIES=FAIL failures=${failures}" >&2
exit 1
