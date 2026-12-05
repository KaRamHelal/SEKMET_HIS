import React, { useMemo } from 'react';
import { SkeletonText } from '@carbon/react';
import { useTranslation } from 'react-i18next';
import { getLocale } from '@openmrs/esm-framework';
import { useOrderStockInfo } from '../hooks/useOrderStockInfo';
import styles from './order-stock-details.scss';

interface OrderStockDetailsComponentProps {
  orderItemUuid: string;
  patientUuid: string;
  orderLocationUuid: string;
}

const OrderStockDetailsComponent: React.FC<OrderStockDetailsComponentProps> = ({
  orderItemUuid,
  patientUuid,
  orderLocationUuid,
}) => {
  const { t } = useTranslation();
  const locale = getLocale();
  const { data, status, isLoading } = useOrderStockInfo(orderItemUuid, patientUuid, orderLocationUuid);
  const computedAt = useMemo(
    () =>
      data
        ? new Intl.DateTimeFormat(locale, { hour: '2-digit', minute: '2-digit', second: '2-digit' }).format(
            new Date(data.computedAt),
          )
        : '',
    [data, locale],
  );

  if (isLoading) {
    return <SkeletonText width="100px" />;
  }

  if (status === 'idle' || status === 'not-applicable') {
    return null;
  }

  if (status === 'unavailable' || !data) {
    return (
      <div className={styles.unavailable} data-order-hint-status="unavailable" role="status">
        {t('availabilityUnavailable', 'Availability unavailable')}
      </div>
    );
  }

  return (
    <div className={styles.stockDetailsContainer} data-order-hint-status="ready" role="status">
      <span className={styles.stockLabel}>{t('availableToDispense', 'Available to dispense')}:</span>
      <span>
        {new Intl.NumberFormat(locale).format(data.quantity)} {data.productUom}
      </span>
      <div className={styles.context}>
        {t('selectedOrderLocation', 'Selected order location')} ·{' '}
        {t('asOfTime', 'as of {{time}}', { time: computedAt })}
      </div>
    </div>
  );
};

export default OrderStockDetailsComponent;
