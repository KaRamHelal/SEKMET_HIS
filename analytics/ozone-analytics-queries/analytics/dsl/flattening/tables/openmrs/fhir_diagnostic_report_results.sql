CREATE TABLE `fhir_diagnostic_report_results` (
  `diagnostic_report_id` int,
  `obs_id` int,
  PRIMARY KEY (`diagnostic_report_id`, `obs_id`) NOT ENFORCED
)
