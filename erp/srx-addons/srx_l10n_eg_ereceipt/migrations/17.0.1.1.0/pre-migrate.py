def migrate(cr, installed_version):
    """Make retained eReceipts and delivery events internal-only."""
    if not installed_version:
        return

    cr.execute(
        """
        UPDATE srx_eta_receipt
           SET state = 'prepared',
               next_attempt_at = NULL
         WHERE state IN ('pending', 'retry')
        """
    )
    cr.execute(
        """
        UPDATE srx_integration_outbox
           SET state = 'disabled',
               last_error = 'ETA network transport is outside the golden configuration'
         WHERE event_type = 'eta.ereceipt.submit'
           AND state IN ('pending', 'processing', 'retry')
        """
    )
    cr.execute(
        """
        UPDATE ir_cron
           SET active = FALSE
         WHERE id = (
             SELECT res_id
               FROM ir_model_data
              WHERE module = 'srx_l10n_eg_ereceipt'
                AND name = 'ir_cron_srx_eta_receipt_submit'
                AND model = 'ir.cron'
         )
        """
    )
