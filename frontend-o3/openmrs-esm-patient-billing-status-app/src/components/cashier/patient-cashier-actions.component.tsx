import React from 'react';
import { useTranslation } from 'react-i18next';
import { Button, InlineLoading, Stack, Tag } from '@carbon/react';
import { showModal, useSession, userHasAccess } from '@openmrs/esm-framework';
import { useInvoices } from '../../resources/billing-status.resource';
import { useDeposits, useDiscountRequests, useRefundRequests } from '../../resources/cashier-desk.resource';
import { COLLECT_OUTPATIENT_CASH } from './privileges';
import styles from './cashier.scss';

/** A patient's deposits and open finance requests, with the cashier's patient-level actions (HIS-0020 D218). */
const PatientCashierActions: React.FC<{ patientUuid: string }> = ({ patientUuid }) => {
  const { t } = useTranslation();
  const session = useSession();
  const canCollect = userHasAccess(COLLECT_OUTPATIENT_CASH, session?.user);
  const { deposits, isLoading, mutate: mutateDeposits } = useDeposits(patientUuid);
  const { requests: discounts } = useDiscountRequests(patientUuid);
  const { requests: refunds, mutate: mutateRefunds } = useRefundRequests(patientUuid);
  const { invoices } = useInvoices(patientUuid, undefined);

  const openModal = (name: string, props: object) => {
    const dispose = showModal(name, { closeModal: () => dispose(), ...props });
  };

  return (
    <Stack gap={3} className={styles.section}>
      {isLoading ? <InlineLoading /> : null}
      {deposits.map((deposit) => (
        <span key={deposit.id}>
          {t('depositLine', 'Deposit {{name}}: {{available}} of {{amount}} {{currency}} available', {
            name: deposit.name,
            available: deposit.available_amount.toFixed(2),
            amount: deposit.amount.toFixed(2),
            currency: deposit.currency,
          })}
        </span>
      ))}
      {[...discounts, ...refunds].map((request) => (
        <span key={`${request.name}-${request.id}`}>
          {request.name} <Tag type={request.state === 'approved' ? 'green' : 'gray'}>{request.state}</Tag> {request.reason}
        </span>
      ))}
      {canCollect ? (
        <div className={styles.actions}>
          <Button size="sm" kind="tertiary" onClick={() => openModal('cashier-deposit-modal', { patientUuid, onRecorded: mutateDeposits })}>
            {t('recordDeposit', 'Record deposit')}
          </Button>
          {invoices.length ? (
            <Button size="sm" kind="tertiary" onClick={() => openModal('cashier-refund-modal', { invoices, onRequested: mutateRefunds })}>
              {t('requestRefund', 'Request refund')}
            </Button>
          ) : null}
        </div>
      ) : null}
    </Stack>
  );
};

export default PatientCashierActions;
