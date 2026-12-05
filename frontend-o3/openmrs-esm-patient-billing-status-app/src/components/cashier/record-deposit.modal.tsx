import React, { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Button, InlineLoading, ModalBody, ModalFooter, ModalHeader, NumberInput } from '@carbon/react';
import { showSnackbar } from '@openmrs/esm-framework';
import { recordDeposit } from '../../resources/cashier-desk.resource';

interface RecordDepositModalProps {
  closeModal: () => void;
  patientUuid: string;
  visitUuid?: string;
  onRecorded?: () => void;
}

/** Receives a patient deposit in cash through a native Odoo customer payment (HIS-0020 D218). */
const RecordDepositModal: React.FC<RecordDepositModalProps> = ({ closeModal, patientUuid, visitUuid, onRecorded }) => {
  const { t } = useTranslation();
  const [amount, setAmount] = useState<number>(0);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const submit = async () => {
    setIsSubmitting(true);
    try {
      const response = await recordDeposit(patientUuid, amount, visitUuid);
      showSnackbar({
        kind: 'success',
        title: t('depositRecorded', 'Deposit recorded'),
        subtitle: `${response.data.name} ${response.data.amount} ${response.data.currency}`,
      });
      onRecorded?.();
      closeModal();
    } catch (error) {
      showSnackbar({
        kind: 'error',
        title: t('depositFailed', 'Deposit failed'),
        subtitle: error?.responseBody?.error?.message || error?.message,
      });
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <>
      <ModalHeader closeModal={closeModal} title={t('recordDeposit', 'Record deposit')} />
      <ModalBody>
        <NumberInput id="deposit-amount" label={t('amount', 'Amount')} min={0} step={0.01} value={amount} onChange={(_event, { value }) => setAmount(Number(value))} />
      </ModalBody>
      <ModalFooter>
        <Button kind="secondary" onClick={closeModal}>
          {t('cancel', 'Cancel')}
        </Button>
        <Button kind="primary" disabled={isSubmitting || !(amount > 0)} onClick={submit}>
          {isSubmitting ? <InlineLoading description={t('submitting', 'Submitting')} /> : t('record', 'Record')}
        </Button>
      </ModalFooter>
    </>
  );
};

export default RecordDepositModal;
