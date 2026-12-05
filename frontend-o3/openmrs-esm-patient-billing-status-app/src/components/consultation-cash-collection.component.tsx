import React from 'react';
import { useTranslation } from 'react-i18next';
import { Button, Stack } from '@carbon/react';
import { showModal, useSession, userHasAccess } from '@openmrs/esm-framework';
import { type ConsultationServiceRequest, type OutpatientPaymentStatus } from '../types';
import PaymentStatusTag from './payment-status-tag.component';
import { COLLECT_OUTPATIENT_CASH } from './cashier/privileges';

interface ConsultationCashCollectionProps {
  consultation: ConsultationServiceRequest;
  showService?: boolean;
  /** Price and payment state from Odoo; when paid the Collect cash button is not offered. */
  paymentStatus?: OutpatientPaymentStatus;
  /** Small inline rendering for a queue table row. */
  compact?: boolean;
  onCollected?: () => Promise<void>;
}

// One collection per Consultation ServiceRequest. Collection, the receipt and a discount request each open
// their cashier-desk modal (HIS-0020 D218); without the cash privilege nothing but the status is shown.
const ConsultationCashCollection: React.FC<ConsultationCashCollectionProps> = ({
  consultation,
  showService = false,
  paymentStatus,
  compact = false,
  onCollected,
}) => {
  const { t } = useTranslation();
  const session = useSession();
  const canCollect = userHasAccess(COLLECT_OUTPATIENT_CASH, session?.user);
  const collected = paymentStatus?.status === 'paid';
  const collectable = paymentStatus?.status === 'unpaid';

  const openModal = (name: string, props: object) => {
    const dispose = showModal(name, { closeModal: () => dispose(), consultation, ...props });
  };

  const actions = canCollect ? (
    <>
      {collectable ? (
        <Button kind="primary" size="sm" onClick={() => openModal('cashier-tender-modal', { paymentStatus, onCollected })}>
          {t('collectCash', 'Collect cash')}
        </Button>
      ) : null}
      {collectable && !compact ? (
        <Button kind="ghost" size="sm" onClick={() => openModal('cashier-discount-modal', {})}>
          {t('requestDiscount', 'Request discount')}
        </Button>
      ) : null}
      {collected ? (
        <Button kind="ghost" size="sm" onClick={() => openModal('cashier-receipt-modal', { serviceRequestUuid: consultation.serviceRequestUuid })}>
          {t('printReceipt', 'Print receipt')}
        </Button>
      ) : null}
    </>
  ) : null;

  if (compact) {
    return (
      <span>
        {paymentStatus ? <PaymentStatusTag paymentStatus={paymentStatus} /> : null}
        {actions}
      </span>
    );
  }

  return (
    <Stack gap={3}>
      {showService ? <strong>{consultation.display}</strong> : null}
      {paymentStatus ? <PaymentStatusTag paymentStatus={paymentStatus} /> : null}
      <div>{actions}</div>
    </Stack>
  );
};

export default ConsultationCashCollection;
