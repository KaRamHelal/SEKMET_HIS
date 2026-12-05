CREATE TABLE `fhir_diagnostic_report` (
  `diagnostic_report_id` int,
  `status` VARCHAR,
  `concept_id` int,
  `subject_id` int,
  `encounter_id` int,
  `date_changed` TIMESTAMP,
  `voided` BOOLEAN,
  `uuid` VARCHAR,
  `issued` TIMESTAMP,
  PRIMARY KEY (`diagnostic_report_id`) NOT ENFORCED
)
