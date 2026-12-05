CREATE TABLE procedures (
    procedure_id BIGINT NOT NULL,
    procedure_uuid STRING,
    requested_order_uuid STRING,
    patient_uuid STRING,
    encounter_uuid STRING,
    procedure_type_uuid STRING,
    procedure_concept_uuid STRING,
    body_site_uuid STRING,
    performer_uuid STRING,
    status_uuid STRING,
    actual_start TIMESTAMP(6),
    actual_end TIMESTAMP(6),
    voided BOOLEAN,
    date_created TIMESTAMP(6),
    date_changed TIMESTAMP(6),
    date_voided TIMESTAMP(6)
)
