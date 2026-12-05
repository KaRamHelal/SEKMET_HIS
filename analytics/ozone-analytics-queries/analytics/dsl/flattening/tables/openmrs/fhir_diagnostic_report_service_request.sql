CREATE TABLE `fhir_diagnostic_report_service_request` (
  `diagnostic_report_id` int,
  `order_id` int,
  PRIMARY KEY (`diagnostic_report_id`, `order_id`) NOT ENFORCED
)
