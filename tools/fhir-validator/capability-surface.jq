# Normalized published surface of a FHIR R4 CapabilityStatement: what a client
# can reach, independent of volatile fields (dates, software, host). Used both
# to generate contracts/fhir-clinical-exchange-capability.json and, by
# fhir-validate.sh, to detect drift between that publication and the server.
{
  fhirVersion,
  formats: ((.format // []) | sort),
  securityAdvertised: ((.rest[0].security // null) != null),
  resources: [
    .rest[0].resource[] | {
      type,
      interactions: ([.interaction[]?.code] | sort),
      searchParams: ([.searchParam[]? | {name, type}] | sort_by(.name)),
      searchIncludes: ((.searchInclude // []) | sort),
      searchRevIncludes: ((.searchRevInclude // []) | sort),
      operations: ([.operation[]?.name] | sort)
    }
  ] | sort_by(.type)
}
