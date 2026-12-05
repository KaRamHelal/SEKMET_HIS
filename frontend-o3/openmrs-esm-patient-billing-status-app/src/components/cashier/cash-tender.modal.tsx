import React, { useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Button, InlineLoading, InlineNotification, ModalBody, ModalFooter, ModalHeader, NumberInput, Stack } from '@carbon/react';
import { showModal } from '@openmrs/esm-framework';
import { collectOutpatientCash } from '../../resources/billing-status.resource';
import { changeDue } from '../../resources/cashier-desk.resource';
import { type ConsultationServiceRequest, type OutpatientCashResult, type OutpatientPaymentStatus } from '../../types';

interface CashTenderModalProps {
  closeModal: () => void;
  consultation: ConsultationServiceRequest;
  paymentStatus?: OutpatientPaymentStatus;
  onCollected?: () => Promise<void>;
}

/**
 * Collects one consultation in cash (HIS-0020 D218). Odoo posts exactly its own price; the amount
 * tendered only computes the change to hand back and is never sent.
 */
const CashTenderModal: React.FC<CashTenderModalProps> = ({ closeModal, consultation, paymentStatus, onCollected }) => {
  const { t } = useTranslation();
  const commandId = useRef<string>(crypto.randomUUID());
  const price = paymentStatus?.amount ?? 0;
  const currency = paymentStatus?.currency || '';
  const [tendered, setTendered] = useState<number>(price);
  const [result, setResult] = useState<OutpatientCashResult>();
  const [error, setError] = useState<string>();
  const [isSubmitting, setIsSubmitting] = useState(false);
  const change = changeDue(price, tendered);
  const collected = result?.status === 'succeeded' || result?.status === 'reconciled_succeeded';

  const collect = async () => {
    setIsSubmitting(true);
    setError(undefined);
    try {
      const response = await collectOutpatientCash(commandId.current, consultation.serviceRequestUuid);
      setResult(response.data);
      if (response.data.status === 'succeeded' || response.data.status === 'reconciled_succeeded') {
        await onCollected?.();
      }
    } catch (cause) {
      setError(cause?.responseBody?.error?.message || cause?.message);
    } finally {
      setIsSubmitting(false);
    }
  };

  const printReceipt = () => {
    closeModal();
    const dispose = showModal('cashier-receipt-modal', {
      closeModal: () => dispose(),
      serviceRequestUuid: consultation.serviceRequestUuid,
    });
  };

  return (
    <>
      <ModalHeader closeModal={closeModal} title={t('collectCashFor', 'Collect cash: {{service}}', { service: consultation.display })} />
      <ModalBody>
        <Stack gap={5}>
          <p>
            {t('amountDue', 'Amount due')}: <strong>{price.toFixed(2)} {currency}</strong>
          </p>
          {collected ? null : (
            <NumberInput
              id="cash-tendered"
              label={t('amountTendered', 'Amount tendered')}
              min={0}
              step={0.01}
              value={tendered}
              onChange={(_event, { value }) => setTendered(Number(value))}
            />
          )}
          {collected ? null : (
            <p>
              {t('changeDue', 'Change due')}:{' '}
              <strong>
                {change === null ? t('insufficientTender', 'Less than the amount due') : `${change.toFixed(2)} ${currency}`}
              </strong>
            </p>
          )}
          {result ? (
            <InlineNotification
              kind={collected ? 'success' : 'warning'}
              lowContrast
              hideCloseButton
              title={t('cashCollectionStatus', 'Cash collection: {{status}}', { status: result.status })}
              subtitle={result.detail || `${result.amount} ${result.currency || ''}`}
            />
          ) : null}
          {error ? (
            <InlineNotification kind="error" lowContrast hideCloseButton title={t('cashCollectionFailed', 'Cash collection failed')} subtitle={error} />
          ) : null}
        </Stack>
      </ModalBody>
      <ModalFooter>
        <Button kind="secondary" onClick={closeModal}>
          {collected ? t('close', 'Close') : t('cancel', 'Cancel')}
        </Button>
        {collected ? (
          <Button kind="primary" onClick={printReceipt}>
            {t('printReceipt', 'Print receipt')}
          </Button>
        ) : (
          <Button kind="primary" disabled={isSubmitting || change === null || result?.retry_forbidden} onClick={collect}>
            {isSubmitting ? <InlineLoading description={t('collectingCash', 'Collecting cash…')} /> : t('confirmCollection', 'Confirm collection')}
          </Button>
        )}
      </ModalFooter>
    </>
  );
};

export default CashTenderModal;
