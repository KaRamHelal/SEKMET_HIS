import React, { useRef } from 'react';
import useSWR from 'swr';
import { useTranslation } from 'react-i18next';
import { Button, InlineLoading, InlineNotification, ModalBody, ModalFooter, ModalHeader } from '@carbon/react';
import { formatDatetime, parseDate } from '@openmrs/esm-framework';
import { fetchReceipt } from '../../resources/cashier-desk.resource';
import styles from './cashier.scss';

interface ReceiptModalProps {
  closeModal: () => void;
  serviceRequestUuid: string;
}

/** The printable receipt of a collected consultation, read from its Odoo POS order (HIS-0020 D218). */
const ReceiptModal: React.FC<ReceiptModalProps> = ({ closeModal, serviceRequestUuid }) => {
  const { t } = useTranslation();
  const printable = useRef<HTMLDivElement>(null);
  const { data, error, isLoading } = useSWR(['cashier-receipt', serviceRequestUuid], () => fetchReceipt(serviceRequestUuid));
  const receipt = data?.data;

  const print = () => {
    const content = printable.current?.innerHTML;
    const frame = window.open('', '_blank', 'width=420,height=640');
    if (!content || !frame) {
      return;
    }
    frame.document.write(`<html><head><title>${receipt?.receipt ?? ''}</title></head><body>${content}</body></html>`);
    frame.document.close();
    frame.focus();
    frame.print();
    frame.close();
  };

  return (
    <>
      <ModalHeader closeModal={closeModal} title={t('receipt', 'Receipt')} />
      <ModalBody>
        {isLoading ? <InlineLoading description={t('loadingReceipt', 'Loading receipt')} /> : null}
        {error ? (
          <InlineNotification kind="error" lowContrast hideCloseButton title={t('receiptUnavailable', 'Receipt unavailable')} subtitle={error?.message} />
        ) : null}
        {receipt ? (
          <div ref={printable} className={styles.receipt}>
            <h4>{receipt.company}</h4>
            <p>{receipt.company_address}</p>
            {receipt.company_vat ? <p>{t('taxId', 'Tax ID')}: {receipt.company_vat}</p> : null}
            <p>
              {t('receiptNumber', 'Receipt')}: {receipt.receipt}
              <br />
              {receipt.date ? formatDatetime(parseDate(`${receipt.date.replace(' ', 'T')}Z`)) : null}
              <br />
              {t('patient', 'Patient')}: {receipt.patient}
              <br />
              {t('cashier', 'Cashier')}: {receipt.cashier}
            </p>
            <table>
              <tbody>
                {receipt.lines.map((line, index) => (
                  <tr key={index}>
                    <td>
                      {line.product} × {line.quantity}
                      {line.discount ? ` (-${line.discount}%)` : ''}
                    </td>
                    <td>{line.total.toFixed(2)}</td>
                  </tr>
                ))}
                <tr>
                  <td>
                    <strong>{t('total', 'Total')}</strong>
                  </td>
                  <td>
                    <strong>
                      {receipt.amount_total.toFixed(2)} {receipt.currency}
                    </strong>
                  </td>
                </tr>
                {receipt.payments.map((payment, index) => (
                  <tr key={`payment-${index}`}>
                    <td>{payment.method}</td>
                    <td>{payment.amount.toFixed(2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </ModalBody>
      <ModalFooter>
        <Button kind="secondary" onClick={closeModal}>
          {t('close', 'Close')}
        </Button>
        <Button kind="primary" disabled={!receipt} onClick={print}>
          {t('print', 'Print')}
        </Button>
      </ModalFooter>
    </>
  );
};

export default ReceiptModal;
