#!/bin/sh
set -e

# if we are using the $IMPORTMAP_URL environment variable, we have to make this useful,
# so we change "importmap.json" into "$IMPORTMAP_URL" allowing it to be changed by envsubst
if [ -n "${IMPORTMAP_URL}" ]; then
  if [ -n "$SPA_PATH" ]; then
    [ -f "/usr/share/nginx/html/index.html"  ] && \
      sed -i -e 's/\("|''\)$SPA_PATH\/importmap.json\("|''\)/\1$IMPORTMAP_URL\1/g' "/usr/share/nginx/html/index.html"

    [ -f "/usr/share/nginx/html/service-worker.js" ] && \
      sed -i -e 's/\("|''\)$SPA_PATH\/importmap.json\("|''\)/\1$IMPORTMAP_URL\1/g' "/usr/share/nginx/html/service-worker.js"
  else
    [ -f "/usr/share/nginx/html/index.html"  ] && \
      sed -i -e 's/\("|''\)importmap.json\("|''\)/\1$IMPORTMAP_URL\1/g' "/usr/share/nginx/html/index.html"

    [ -f "/usr/share/nginx/html/service-worker.js" ] && \
      sed -i -e 's/\("|''\)importmap.json\("|''\)/\1$IMPORTMAP_URL\1/g' "/usr/share/nginx/html/service-worker.js"
  fi
fi

# setting the config urls to "" causes an error reported in the console, so if we aren't using
# the SPA_CONFIG_URLS, we remove it from the source, leaving config urls as []
if [ -z "$SPA_CONFIG_URLS" ]; then
  sed -i -e 's/"$SPA_CONFIG_URLS"//' "/usr/share/nginx/html/index.html"
# otherwise convert the URLs into a Javascript list
# we support two formats, a comma-separated list or a space separated list
else
  old_IFS="$IFS"
  if echo "$SPA_CONFIG_URLS" | grep , >/dev/null; then
    IFS=","
  fi

  CONFIG_URLS=
  for url in $SPA_CONFIG_URLS;
  do
    if [ -z "$CONFIG_URLS" ]; then
      CONFIG_URLS="\"${url}\""
    else
      CONFIG_URLS="$CONFIG_URLS,\"${url}\""
    fi
  done

  IFS="$old_IFS"
  export SPA_CONFIG_URLS=$CONFIG_URLS
  sed -i -e 's/"$SPA_CONFIG_URLS"/$SPA_CONFIG_URLS/' "/usr/share/nginx/html/index.html"
fi

SPA_DEFAULT_LOCALE=${SPA_DEFAULT_LOCALE:-en_GB}

# The assembled SPA keeps $SPA_PATH as a runtime placeholder. A root-mounted
# SPA needs SPA_PATH=/ for O3 routing, but using that value as an asset prefix
# turns "$SPA_PATH/openmrs.<hash>.js" into "//openmrs.<hash>.js", which browsers
# interpret as a protocol-relative external hostname. Keep the canonical router
# value and derive only the URL prefix used before a slash.
SPA_PATH_PREFIX=${SPA_PATH%/}
export SPA_PATH_PREFIX

# O3's dynamic loader prefixes relative import-map entries with spaBase. At the
# root mount, spaBase is "/", so "./module.js" would become the
# protocol-relative "//module.js". Make root-mounted modules canonical
# same-origin absolute paths while leaving non-root distributions unchanged.
if [ -z "$SPA_PATH_PREFIX" ] && [ -f "/usr/share/nginx/html/importmap.json" ]; then
  sed -i 's#":"\./#":"/#g' "/usr/share/nginx/html/importmap.json"
fi

for runtime_asset in \
  /usr/share/nginx/html/index.html \
  /usr/share/nginx/html/service-worker.js \
  /usr/share/nginx/html/manifest.*.json; do
  [ -f "$runtime_asset" ] || continue
  sed -i 's#\$SPA_PATH/#$SPA_PATH_PREFIX/#g' "$runtime_asset"
done

# Substitute environment variables in the html file
# This allows us to override parts of the compiled file at runtime
if [ -f "/usr/share/nginx/html/index.html" ]; then
  envsubst '${IMPORTMAP_URL} ${SPA_PATH} ${SPA_PATH_PREFIX} ${API_URL} ${SPA_CONFIG_URLS} ${SPA_DEFAULT_LOCALE}' < "/usr/share/nginx/html/index.html" | sponge "/usr/share/nginx/html/index.html"
fi

if [ -f "/usr/share/nginx/html/service-worker.js" ]; then
  envsubst '${IMPORTMAP_URL} ${SPA_PATH} ${SPA_PATH_PREFIX} ${API_URL}' < "/usr/share/nginx/html/service-worker.js" | sponge "/usr/share/nginx/html/service-worker.js"
fi

for manifest in /usr/share/nginx/html/manifest.*.json; do
  break;
done

if [ -f "$manifest" ]; then
  envsubst '${IMPORTMAP_URL} ${SPA_PATH} ${SPA_PATH_PREFIX} ${API_URL}' < "$manifest" | sponge "$manifest"
fi

for runtime_config in /usr/share/nginx/html/configs/*.json; do
  [ -f "$runtime_config" ] || continue
  # Substitute deployment-owned public URLs only. Lowercase O3 placeholders
  # such as ${openmrsSpaBase} remain available to the O3 runtime.
  envsubst '${SEKMET_PORTAL_URL} ${ODOO_PUBLIC_URL} ${SENAITE_PUBLIC_URL} ${ORTHANC_PUBLIC_URL} ${SUPERSET_PUBLIC_URL} ${KEYCLOAK_URL}' < "$runtime_config" | sponge "$runtime_config"
done

if grep -R -n -E '\$\{(SEKMET_PORTAL_URL|ODOO_PUBLIC_URL|SENAITE_PUBLIC_URL|ORTHANC_PUBLIC_URL|SUPERSET_PUBLIC_URL|KEYCLOAK_URL)\}' \
    /usr/share/nginx/html/configs; then
  echo "ERROR: unresolved deployment URL in O3 runtime configuration" >&2
  exit 1
fi

exec nginx -g "daemon off;"
