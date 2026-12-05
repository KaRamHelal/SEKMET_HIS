SELECT
    report.diagnostic_report_id AS diagnostic_report_id,
    report_result.obs_id AS result_obs_id,
    report.uuid AS report_uuid,
    request.uuid AS order_uuid,
    patient.uuid AS patient_uuid,
    encounter.uuid AS encounter_uuid,
    report_concept.uuid AS code_uuid,
    report.status AS status,
    report.issued AS issued,
    report.date_changed AS date_changed,
    performer.uuid AS performer_uuid,
    `result`.uuid AS result_obs_uuid,
    question.uuid AS question_uuid,
    report.voided AS report_voided,
    `result`.voided AS result_voided
FROM fhir_diagnostic_report report
JOIN fhir_diagnostic_report_service_request service_request
  ON service_request.diagnostic_report_id = report.diagnostic_report_id
JOIN orders request ON request.order_id = service_request.order_id
JOIN order_type request_type ON request_type.order_type_id = request.order_type_id
  AND request_type.uuid = '80a9242f-bf45-4f7d-9654-8b7fd7412532'
JOIN person patient ON patient.person_id = report.subject_id
JOIN encounter ON encounter.encounter_id = report.encounter_id
JOIN concept report_concept ON report_concept.concept_id = report.concept_id
JOIN fhir_diagnostic_report_performers report_performer
  ON report_performer.diagnostic_report_id = report.diagnostic_report_id
JOIN provider performer ON performer.provider_id = report_performer.provider_id
JOIN fhir_diagnostic_report_results report_result
  ON report_result.diagnostic_report_id = report.diagnostic_report_id
JOIN obs `result` ON `result`.obs_id = report_result.obs_id
JOIN concept question ON question.concept_id = `result`.concept_id
