CREATE TABLE diagnostic_report_results (
    diagnostic_report_id BIGINT NOT NULL,
    result_obs_id BIGINT NOT NULL,
    report_uuid STRING,
    order_uuid STRING,
    patient_uuid STRING,
    encounter_uuid STRING,
    code_uuid STRING,
    status STRING,
    issued TIMESTAMP(6),
    date_changed TIMESTAMP(6),
    performer_uuid STRING,
    result_obs_uuid STRING,
    question_uuid STRING,
    report_voided BOOLEAN,
    result_voided BOOLEAN
)
