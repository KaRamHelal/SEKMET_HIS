import React, { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Button, InlineLoading, ModalBody, ModalFooter, ModalHeader, NumberInput, Stack, TextArea } from '@carbon/react';
import { showSnackbar } from '@openmrs/esm-framework';
import { requestDiscount } from '../../resources/cashier-desk.resource';
import { type ConsultationServiceRequest } from '../../types';

interface RequestDiscountModalProps {
  closeModal: () => void;
  consultation: ConsultationServiceRequest;
  onRequested?: () => void;
}

/** Submits a discount request on a consultation's unpaid charge; Odoo's approvers decide it (HIS-0020 D218). */
const RequestDiscountModal: React.FC<RequestDiscountModalProps> = ({ closeModal, consultation, onRequested }) => {
  const { t } = useTranslation();
  const [percent, setPercent] = useState<number>(10);
  const [reason, setReason] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  const submit = async () => {
    setIsSubmitting(true);
    try {
      const response = await requestDiscount(consultation.serviceRequestUuid, percent, reason);
      showSnackbar({ kind: 'success', title: t('discountRequested', 'Discount requested'), subtitle: response.data.name });
      onRequested?.();
      closeModal();
    } catch (error) {
      showSnackbar({
        kind: 'error',
        title: t('discountRequestFailed', 'Discount request failed'),
        subtitle: error?.responseBody?.error?.message || error?.message,
      });
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <>
      <ModalHeader closeModal={closeModal} title={t('requestDiscountFor', 'Request discount: {{service}}', { service: consultation.display })} />
      <ModalBody>
        <Stack gap={5}>
          <NumberInput
            id="discount-percent"
            label={t('discountPercent', 'Discount (%)')}
            min={0}
            max={100}
            value={percent}
            onChange={(_event, { value }) => setPercent(Number(value))}
          />
          <TextArea id="discount-reason" labelText={t('reason', 'Reason')} value={reason} onChange={(event) => setReason(event.target.value)} />
        </Stack>
      </ModalBody>
      <ModalFooter>
        <Button kind="secondary" onClick={closeModal}>
          {t('cancel', 'Cancel')}
        </Button>
        <Button kind="primary" disabled={isSubmitting || !reason.trim() || !(percent > 0 && percent <= 100)} onClick={submit}>
          {isSubmitting ? <InlineLoading description={t('submitting', 'Submitting')} /> : t('submitRequest', 'Submit request')}
        </Button>
      </ModalFooter>
    </>
  );
};

export default RequestDiscountModal;
