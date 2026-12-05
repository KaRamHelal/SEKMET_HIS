# Changelog

## 2.3.0.0.3 - SEKMET whitelist added to module entries

- Add the runtime-properties file's `authentication.whiteList` to the
  configured whitelist instead of reading it only when that is empty. The
  oauth2login activator sets `/oauth2login,/oauth2logout` at startup, so the
  configured whitelist was never empty in a running deployment, and `2.3.0.0.2`
  never read the file. Anonymous FHIR `/metadata` therefore stayed 401.

## 2.3.0.0.2 - SEKMET whitelist from the runtime-properties file

- Read `authentication.whiteList` from the runtime-properties file (the
  source `reloadConfigFromRuntimeProperties` uses) and cache it once read.
  `2.3.0.0.1` read Context runtime properties, which on this deployment
  carry no `authentication.*` keys, so it had no effect when deployed.

## 2.3.0.0.1 - SEKMET late whitelist read

- Read `authentication.whiteList` from live runtime properties when the
  cached configuration was captured without it, so configured public paths
  (FHIR capability discovery) take effect without changing the scheme.

## 2.3.0 - SEKMET RC3 assembly patch

- Authenticate before FHIR Proxy interception by declaring awareness of
  `org.openmrs.module.fhirproxy`; this preserves OAuth bearer authentication
  when OpenMRS prepends filters from later-loaded modules.
