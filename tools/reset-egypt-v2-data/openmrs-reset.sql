-- Manual patient-domain reset for the Egyptian V2 data lifecycle.
-- This deletes patient-owned OpenMRS rows only. It does not seed, migrate the
-- schema, change server configuration, or manipulate EIP queues.

DROP TEMPORARY TABLE IF EXISTS srx_reset_people;
CREATE TEMPORARY TABLE srx_reset_people (person_id INT PRIMARY KEY);
INSERT INTO srx_reset_people SELECT patient_id FROM patient;

SET @protected_people = (
  SELECT COUNT(*)
  FROM srx_reset_people p
  WHERE EXISTS (SELECT 1 FROM users u WHERE u.person_id = p.person_id)
     OR EXISTS (SELECT 1 FROM provider pr WHERE pr.person_id = p.person_id)
);

DROP TEMPORARY TABLE IF EXISTS srx_reset_tables;
CREATE TEMPORARY TABLE srx_reset_tables (table_name VARCHAR(64) PRIMARY KEY);
INSERT INTO srx_reset_tables
WITH RECURSIVE patient_owned(table_name) AS (
  -- MariaDB infers recursive-column width from the anchor. The explicit cast
  -- owns ERROR 1406 inside this reset mechanism without changing OpenMRS.
  SELECT CAST('patient' AS CHAR(64))
  UNION
  SELECT CAST(fk.TABLE_NAME AS CHAR(64))
  FROM information_schema.KEY_COLUMN_USAGE fk
  JOIN patient_owned parent ON parent.table_name = fk.REFERENCED_TABLE_NAME
  WHERE fk.CONSTRAINT_SCHEMA = DATABASE()
    AND fk.REFERENCED_TABLE_SCHEMA = DATABASE()
)
SELECT table_name FROM patient_owned;

DELIMITER //
DROP PROCEDURE IF EXISTS srx_reset_patients//
CREATE PROCEDURE srx_reset_patients()
BEGIN
  DECLARE finished INTEGER DEFAULT 0;
  DECLARE owned_table VARCHAR(64);
  DECLARE tables_cursor CURSOR FOR
    SELECT table_name FROM srx_reset_tables WHERE table_name <> 'patient';
  DECLARE CONTINUE HANDLER FOR NOT FOUND SET finished = 1;

  IF @protected_people <> 0 THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'patient person is also owned by users/providers; reset refused';
  END IF;

  OPEN tables_cursor;
  delete_loop: LOOP
    FETCH tables_cursor INTO owned_table;
    IF finished = 1 THEN
      LEAVE delete_loop;
    END IF;
    SET @delete_sql = CONCAT('DELETE FROM `', REPLACE(owned_table, '`', '``'), '`');
    PREPARE delete_statement FROM @delete_sql;
    EXECUTE delete_statement;
    DEALLOCATE PREPARE delete_statement;
  END LOOP;
  CLOSE tables_cursor;
END//
DELIMITER ;

SET FOREIGN_KEY_CHECKS = 0;
CALL srx_reset_patients();
DELETE FROM patient;
DELETE r FROM relationship r
  JOIN srx_reset_people p ON p.person_id IN (r.person_a, r.person_b);
DELETE pml FROM person_merge_log pml
  JOIN srx_reset_people p
    ON p.person_id IN (pml.winner_person_id, pml.loser_person_id);
DELETE pa FROM person_attribute pa JOIN srx_reset_people p USING (person_id);
DELETE pn FROM person_name pn JOIN srx_reset_people p USING (person_id);
DELETE a FROM person_address a JOIN srx_reset_people p USING (person_id);
DELETE pe FROM person pe JOIN srx_reset_people p USING (person_id);
UPDATE bed SET status = 'AVAILABLE';
SET FOREIGN_KEY_CHECKS = 1;

DROP PROCEDURE srx_reset_patients;

SELECT IF((SELECT COUNT(*) FROM patient) = 0
          AND (SELECT COUNT(*) FROM person pe JOIN srx_reset_people p USING (person_id)) = 0,
          'OPENMRS_RESET=PASS',
          'OPENMRS_RESET=FAIL') AS reset_result;
