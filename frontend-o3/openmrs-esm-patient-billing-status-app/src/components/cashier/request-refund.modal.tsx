import React, { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Button, InlineLoading, ModalBody, ModalFooter, ModalHeader, Select, SelectItem, Stack, TextArea } from '@carbon/react';
import { showSnackbar } from '@openmrs/esm-framework';
import { requestRefund } from '../../resources/cashier-desk.resource';
import { type ErpInvoice } from '../../types';

interface RequestRefundModalProps {
  closeModal: () => void;
  invoices: Array<ErpInvoice & { id?: number }>;
  onRequested?: () => void;
}

/** Submits a full refund request for one posted invoice; Odoo's approvers decide it (HIS-0020 D218). */
const RequestRefundModal: React.FC<RequestRefundModalProps> = ({ closeModal, invoices, onRequested }) => {
  const { t } = useTranslation();
  const refundable = invoices.filter((invoice) => typeof invoice.id === 'number');
  const [invoiceId, setInvoiceId] = useState<number | undefined>(refundable[0]?.id);
  const [reason, setReason] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  const submit = async () => {
    setIsSubmitting(true);
    try {
      const response = await requestRefund(invoiceId, reason);
      showSnackbar({ kind: 'success', title: t('refundRequested', 'Refund requested'), subtitle: response.data.name });
      onRequested?.();
      closeModal();
    } catch (error) {
      showSnackbar({
        kind: 'error',
        title: t('refundRequestFailed', 'Refund request failed'),
        subtitle: error?.responseBody?.error?.message || error?.message,
      });
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <>
      <ModalHeader closeModal={closeModal} title={t('requestRefund', 'Request refund')} />
      <ModalBody>
        <Stack gap={5}>
          <Select id="refund-invoice" labelText={t('invoice', 'Invoice')} value={invoiceId} onChange={(event) => setInvoiceId(Number(event.target.value))}>
            {refundable.map((invoice) => (
              <SelectItem key={invoice.id} value={invoice.id} text={`${invoice.name ?? invoice.number} (${invoice.date})`} />
            ))}
          </Select>
          <TextArea id="refund-reason" labelText={t('reason', 'Reason')} value={reason} onChange={(event) => setReason(event.target.value)} />
        </Stack>
      </ModalBody>
      <ModalFooter>
        <Button kind="secondary" onClick={closeModal}>
          {t('cancel', 'Cancel')}
        </Button>
        <Button kind="primary" disabled={isSubmitting || !invoiceId || !reason.trim()} onClick={submit}>
          {isSubmitting ? <InlineLoading description={t('submitting', 'Submitting')} /> : t('submitRequest', 'Submit request')}
        </Button>
      </ModalFooter>
    </>
  );
};

export default RequestRefundModal;
