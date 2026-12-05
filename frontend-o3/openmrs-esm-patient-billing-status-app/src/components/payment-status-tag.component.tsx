import React from 'react';
import { useTranslation } from 'react-i18next';
import { Tag } from '@carbon/react';
import { type OutpatientPaymentStatus } from '../types';

interface PaymentStatusTagProps {
  paymentStatus: OutpatientPaymentStatus;
}

/** Price and payment state of one consultation, exactly as Odoo reports it. */
const PaymentStatusTag: React.FC<PaymentStatusTagProps> = ({ paymentStatus }) => {
  const { t } = useTranslation();
  const amount = paymentStatus.amount
    ? t('cashCollectionAmount', '{{amount}} {{currency}}', {
        amount: paymentStatus.amount,
        currency: paymentStatus.currency || '',
      })
    : '';

  const labels: Record<OutpatientPaymentStatus['status'], { text: string; type: 'red' | 'green' | 'blue' | 'gray' | 'magenta' }> = {
    unpaid: { text: t('paymentUnpaid', 'Unpaid'), type: 'red' },
    paid: { text: t('paymentPaid', 'Paid'), type: 'green' },
    in_progress: { text: t('paymentInProgress', 'Payment in progress'), type: 'blue' },
    outcome_unknown: { text: t('paymentOutcomeUnknown', 'Payment result unknown'), type: 'magenta' },
    billed: { text: t('paymentBilled', 'Billed (not cash)'), type: 'gray' },
    not_ready: { text: t('paymentNotReady', 'Price not available'), type: 'gray' },
  };
  const label = labels[paymentStatus.status] ?? labels.not_ready;

  return (
    <Tag type={label.type} size="sm" title={paymentStatus.detail || undefined}>
      {amount ? `${label.text} · ${amount}` : label.text}
    </Tag>
  );
};

export default PaymentStatusTag;
