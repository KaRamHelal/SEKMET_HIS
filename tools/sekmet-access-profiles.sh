#!/usr/bin/env bash
# Canonical managed-account profile declarations. This file never mutates state.

sekmet_profile_username() {
  case "$1" in
    golden-test) printf '%s\n' sekmettest ;;
    hospital-admin) printf '%s\n' sekmet-50 ;;
    *) return 2 ;;
  esac
}

# The protected profile whose credentials the SEKMET sign-in page pre-fills.
# SEKMET IAM owns this choice; the release wrapper resolves the profile's
# username and OpenBao password, and the Keycloak login theme only renders
# them on the canonical auth host.
sekmet_signin_autofill_profile() {
  printf '%s\n' hospital-admin
}

sekmet_profile_password_variable() {
  case "$1" in
    golden-test) printf '%s\n' SEKMET_TEST_PASSWORD ;;
    hospital-admin) printf '%s\n' SEKMET_HOSPITAL_ADMIN_PASSWORD ;;
    *) return 2 ;;
  esac
}

sekmet_profile_first_name() {
  case "$1" in
    golden-test|hospital-admin) printf '%s\n' SEKMET ;;
    *) return 2 ;;
  esac
}

sekmet_profile_last_name() {
  case "$1" in
    golden-test) printf '%s\n' Test ;;
    hospital-admin) printf '%s\n' 'Hospital Administrator' ;;
    *) return 2 ;;
  esac
}

sekmet_profile_email() {
  case "$1" in
    golden-test) printf '%s\n' sekmettest@example.org ;;
    hospital-admin) printf '%s\n' sekmet-50@example.org ;;
    *) return 2 ;;
  esac
}

sekmet_profile_roles() {
  local profile="$1" orthanc_enabled="${2:-false}"
  case "$orthanc_enabled" in true|false) ;; *) return 2 ;; esac
  local root
  root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

  sekmet_hospital_role_union() {
    # One derivation, owned by the contract tool.
    python3 "$root/tools/sekmet-iam.py" projection --orthanc "$orthanc_enabled" | tr -d '\r'
  }

  case "$profile" in
    golden-test)
      {
        sekmet_hospital_role_union
        printf '%s\n' \
        'sekmet-clinical|System Developer' \
        'sekmet-erp|Administration / Settings' \
        'sekmet-erp|Sales / Administrator' \
        'sekmet-erp|Inventory / Administrator' \
        'sekmet-erp|Invoicing / Billing' \
        'sekmet-erp|Purchase / Administrator' \
        'sekmet-laboratory|Manager' \
        'sekmet-authority|Authority Administrator' \
        'sekmet-analytics|Admin'
        [ "$orthanc_enabled" != true ] || printf '%s\n' 'sekmet-pacs|Admin'
      } | tr -d '\r' | LC_ALL=C sort -u
      ;;
    hospital-admin)
      sekmet_hospital_role_union | tr -d '\r'
      ;;
    *) return 2 ;;
  esac
}
