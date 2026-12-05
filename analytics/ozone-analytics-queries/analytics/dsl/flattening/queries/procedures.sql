SELECT
    p.procedure_id AS procedure_id,
    p.uuid AS procedure_uuid,
    requested_order.uuid AS requested_order_uuid,
    patient.uuid AS patient_uuid,
    encounter.uuid AS encounter_uuid,
    procedure_type.uuid AS procedure_type_uuid,
    procedure_concept.uuid AS procedure_concept_uuid,
    body_site.uuid AS body_site_uuid,
    performer.uuid AS performer_uuid,
    procedure_status.uuid AS status_uuid,
    p.start_date_time AS actual_start,
    p.end_date_time AS actual_end,
    p.voided AS voided,
    p.date_created AS date_created,
    p.date_changed AS date_changed,
    p.date_voided AS date_voided
FROM emrapi_procedure p
JOIN person patient ON patient.person_id = p.patient_id
JOIN emrapi_procedure_type procedure_type
  ON procedure_type.procedure_type_id = p.procedure_type_id
LEFT JOIN orders requested_order ON requested_order.order_id = p.requested_order_id
LEFT JOIN encounter ON encounter.encounter_id = p.encounter_id
LEFT JOIN concept procedure_concept ON procedure_concept.concept_id = p.procedure_coded
JOIN concept body_site ON body_site.concept_id = p.body_site_coded
LEFT JOIN provider performer ON performer.provider_id = p.performer_provider_id
JOIN concept procedure_status ON procedure_status.concept_id = p.status_coded
