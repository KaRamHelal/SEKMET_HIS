def migrate(cr, installed_version):
    """Move retained claims to the canonical internal-only lifecycle."""
    if not installed_version:
        return

    cr.execute(
        """
        SELECT 1
          FROM information_schema.columns
         WHERE table_name = 'srx_hospital_claim'
           AND column_name = 'submission_date'
        """
    )
    if cr.fetchone():
        cr.execute(
            "ALTER TABLE srx_hospital_claim RENAME COLUMN submission_date TO finalized_at"
        )

    cr.execute(
        "UPDATE srx_hospital_claim SET state = 'ready' WHERE state = 'submitted'"
    )
    cr.execute(
        "UPDATE srx_claim_appeal SET state = 'ready' WHERE state = 'submitted'"
    )

    cr.execute(
        """
        UPDATE srx_integration_outbox
           SET state = 'disabled',
               last_error = 'External payer transport is outside the golden configuration'
         WHERE event_type IN ('claim.submit', 'claim.appeal')
           AND state IN ('pending', 'processing', 'retry')
        """
    )
