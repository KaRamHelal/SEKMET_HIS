CREATE TABLE `fhir_diagnostic_report_performers` (
  `diagnostic_report_id` int,
  `provider_id` int,
  PRIMARY KEY (`diagnostic_report_id`, `provider_id`) NOT ENFORCED
)
