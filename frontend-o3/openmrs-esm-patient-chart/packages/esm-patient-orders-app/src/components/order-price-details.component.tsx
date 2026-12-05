import React, { useMemo } from 'react';
import { SkeletonText, Tooltip } from '@carbon/react';
import { useTranslation } from 'react-i18next';
import { getLocale, InformationIcon } from '@openmrs/esm-framework';
import { useOrderPrice } from '../hooks/useOrderPrice';
import styles from './order-price-details.scss';

interface OrderPriceDetailsComponentProps {
  orderItemUuid: string;
  patientUuid: string;
  orderLocationUuid: string;
}

const OrderPriceDetailsComponent: React.FC<OrderPriceDetailsComponentProps> = ({
  orderItemUuid,
  patientUuid,
  orderLocationUuid,
}) => {
  const { t } = useTranslation();
  const locale = getLocale();
  const { data, status, isLoading } = useOrderPrice(orderItemUuid, patientUuid, orderLocationUuid);

  const formattedPrice = useMemo(() => {
    if (!data) {
      return '';
    }
    try {
      return new Intl.NumberFormat(locale, {
        style: 'currency',
        currency: data.currency,
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      }).format(data.amount);
    } catch (_error) {
      return `${new Intl.NumberFormat(locale, {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      }).format(data.amount)} ${data.currency}`;
    }
  }, [data, locale]);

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
        {t('priceUnavailable', 'Price unavailable')}
      </div>
    );
  }

  return (
    <div className={styles.priceDetailsContainer} data-order-hint-status="ready" role="status">
      <div>
        <span className={styles.priceLabel}>{t('unitPrice', 'Unit price')}:</span>
        <span>{formattedPrice}</span>
        <span className={styles.unit}> / {data.productUom}</span>
        <div className={styles.context}>
          {t('selectedOrderLocation', 'Selected order location')} ·{' '}
          {t('asOfTime', 'as of {{time}}', { time: computedAt })}
        </div>
      </div>
      <Tooltip
        align="bottom-start"
        className={styles.priceToolTip}
        label={t(
          'priceDisclaimer',
          'Indicative SEKMET ERP price for one unit. Final patient responsibility is determined by the SEKMET ERP finance workflow.',
        )}
      >
        <button className={styles.priceToolTipTrigger} type="button">
          <InformationIcon size={16} />
        </button>
      </Tooltip>
    </div>
  );
};

export default OrderPriceDetailsComponent;
