import React, { type ComponentProps, useCallback, useEffect, useMemo, useState } from 'react';
import classNames from 'classnames';
import { useTranslation } from 'react-i18next';
import { Button, Tile } from '@carbon/react';
import { AddIcon, ChevronDownIcon, ChevronUpIcon, useLayoutType, useConfig, MaybeIcon } from '@openmrs/esm-framework';
import {
  type TestOrderBasketItem,
  useOrderBasket,
  useOrderType,
  type OrderBasketExtensionProps,
} from '@openmrs/esm-patient-common-lib';
import type { ConfigObject } from '../../config-schema';
import { LabOrderBasketItemTile } from './lab-order-basket-item-tile.component';
import { prepTestOrderPostData } from '../api';
import LabIcon from './lab-icon.component';
import styles from './lab-order-basket-panel.scss';

interface OrderHintBasketExtensionProps extends OrderBasketExtensionProps {
  patientUuid: string;
  orderLocationUuid: string;
}

/**
 * The extension is slotted into order-basket-slot in the main Order Basket workspace by default.
 * It renders the "Add +" button for lab orders, and lists pending lab orders in the order basket.
 *
 * Designs: https://app.zeplin.io/project/60d59321e8100b0324762e05/screen/648c44d9d4052c613e7f23da
 */
export function LabOrderBasketPanelExtension({
  patient,
  patientUuid,
  orderLocationUuid,
  launchLabOrderForm,
}: OrderHintBasketExtensionProps) {
  const { orders, additionalTestOrderTypes, orderTypeUuid } = useConfig<ConfigObject>();
  const { t } = useTranslation();
  const allOrderTypes: ConfigObject['additionalTestOrderTypes'] = [
    {
      label: t('labOrders', 'Lab orders'),
      orderTypeUuid: orders.labOrderTypeUuid,
      orderableConceptSets: orders.labOrderableConcepts,
      icon: 'omrs-icon-lab-order',
    },
    ...additionalTestOrderTypes,
  ];

  useEffect(() => {
    if (orderTypeUuid !== orders.labOrderTypeUuid) {
      console.warn(
        'orderTypeUuid does not match orders.labOrderTypeUuid — order basket filtering may not work as expected',
      );
    }
  }, [orderTypeUuid, orders.labOrderTypeUuid]);

  return (
    <>
      {allOrderTypes.map((orderTypeConfig) => (
        <LabOrderBasketPanel
          key={orderTypeConfig.orderTypeUuid}
          patient={patient}
          patientUuid={patientUuid}
          orderLocationUuid={orderLocationUuid}
          {...orderTypeConfig}
          launchLabOrderForm={launchLabOrderForm}
        />
      ))}
    </>
  );
}

type OrderTypeConfig = ConfigObject['additionalTestOrderTypes'][0];

interface LabOrderBasketPanelProps extends OrderTypeConfig {
  patient: fhir.Patient;
  patientUuid: string;
  orderLocationUuid: string;
  launchLabOrderForm(orderTypeUuid: string, order?: TestOrderBasketItem): void;
}

function LabOrderBasketPanel({
  orderTypeUuid,
  label,
  icon,
  patient,
  patientUuid,
  orderLocationUuid,
  launchLabOrderForm,
}: LabOrderBasketPanelProps) {
  const { t } = useTranslation();
  const isTablet = useLayoutType() === 'tablet';
  const responsiveSize = isTablet ? 'md' : 'sm';
  const isDefaultLabOrder = icon === 'omrs-icon-lab-order';
  const { orderType, isLoadingOrderType } = useOrderType(orderTypeUuid);
  const { orders, setOrders } = useOrderBasket<TestOrderBasketItem>(patient, orderTypeUuid, prepTestOrderPostData);
  const [isExpanded, setIsExpanded] = useState(orders.length > 0);
  const {
    incompleteOrderBasketItems,
    newOrderBasketItems,
    renewedOrderBasketItems,
    revisedOrderBasketItems,
    discontinuedOrderBasketItems,
  } = useMemo(() => {
    const incompleteOrderBasketItems: Array<TestOrderBasketItem> = [];
    const newOrderBasketItems: Array<TestOrderBasketItem> = [];
    const renewedOrderBasketItems: Array<TestOrderBasketItem> = [];
    const revisedOrderBasketItems: Array<TestOrderBasketItem> = [];
    const discontinuedOrderBasketItems: Array<TestOrderBasketItem> = [];

    orders.forEach((order) => {
      if (order?.isOrderIncomplete) {
        incompleteOrderBasketItems.push(order);
      } else if (order.action === 'NEW') {
        newOrderBasketItems.push(order);
      } else if (order.action === 'RENEW') {
        renewedOrderBasketItems.push(order);
      } else if (order.action === 'REVISE') {
        revisedOrderBasketItems.push(order);
      } else if (order.action === 'DISCONTINUE') {
        discontinuedOrderBasketItems.push(order);
      }
    });

    return {
      incompleteOrderBasketItems,
      newOrderBasketItems,
      renewedOrderBasketItems,
      revisedOrderBasketItems,
      discontinuedOrderBasketItems,
    };
  }, [orders]);

  const removeLabOrder = useCallback(
    (order: TestOrderBasketItem) => {
      const newOrders = [...orders];
      newOrders.splice(orders.indexOf(order), 1);
      setOrders(newOrders);
    },
    [orders, setOrders],
  );

  useEffect(() => {
    setIsExpanded(orders.length > 0);
  }, [orders]);

  if (isLoadingOrderType || orderType?.javaClassName !== 'org.openmrs.TestOrder') {
    return null;
  }

  return (
    <Tile
      className={classNames(styles.tile, isTablet ? styles.tabletTile : styles.desktopTile, {
        [styles.collapsedTile]: !isExpanded,
      })}
    >
      <div className={classNames(isTablet ? styles.tabletContainer : styles.desktopContainer)}>
        <div className={styles.iconAndLabel}>
          {isDefaultLabOrder ? (
            <LabIcon isTablet={isTablet} />
          ) : (
            <MaybeIcon icon={icon ? icon : 'omrs-icon-generic-order-type'} size={isTablet ? 40 : 24} />
          )}
          <h4 className={styles.heading}>{`${label ? t(label) : orderType?.display} (${orders.length})`}</h4>
        </div>
        <div className={styles.buttonContainer}>
          <Button
            className={styles.addButton}
            iconDescription="Add lab order"
            kind="ghost"
            onClick={() => launchLabOrderForm(orderTypeUuid)}
            renderIcon={(props: ComponentProps<typeof AddIcon>) => <AddIcon size={16} {...props} />}
            size={responsiveSize}
          >
            {t('add', 'Add')}
          </Button>
          <Button
            className={styles.chevron}
            disabled={orders.length === 0}
            hasIconOnly
            iconDescription="View"
            kind="ghost"
            onClick={() => setIsExpanded(!isExpanded)}
            renderIcon={(props: ComponentProps<typeof ChevronUpIcon>) =>
              isExpanded ? <ChevronUpIcon size={16} {...props} /> : <ChevronDownIcon size={16} {...props} />
            }
            size={responsiveSize}
          >
            {t('add', 'Add')}
          </Button>
        </div>
      </div>
      {isExpanded && (
        <>
          {orders.length > 0 && (
            <>
              {incompleteOrderBasketItems.length > 0 && (
                <>
                  {incompleteOrderBasketItems.map((order) => (
                    <LabOrderBasketItemTile
                      key={order.uuid}
                      onItemClick={() => launchLabOrderForm(orderTypeUuid, order)}
                      onRemoveClick={() => removeLabOrder(order)}
                      orderBasketItem={order}
                      patientUuid={patientUuid}
                      orderLocationUuid={orderLocationUuid}
                    />
                  ))}
                </>
              )}
              {newOrderBasketItems.length > 0 && (
                <>
                  {newOrderBasketItems.map((order) => (
                    <LabOrderBasketItemTile
                      key={order.uuid}
                      onItemClick={() => launchLabOrderForm(orderTypeUuid, order)}
                      onRemoveClick={() => removeLabOrder(order)}
                      orderBasketItem={order}
                      patientUuid={patientUuid}
                      orderLocationUuid={orderLocationUuid}
                    />
                  ))}
                </>
              )}

              {renewedOrderBasketItems.length > 0 && (
                <>
                  {renewedOrderBasketItems.map((order) => (
                    <LabOrderBasketItemTile
                      key={order.uuid}
                      onItemClick={() => launchLabOrderForm(orderTypeUuid, order)}
                      onRemoveClick={() => removeLabOrder(order)}
                      orderBasketItem={order}
                      patientUuid={patientUuid}
                      orderLocationUuid={orderLocationUuid}
                    />
                  ))}
                </>
              )}

              {revisedOrderBasketItems.length > 0 && (
                <>
                  {revisedOrderBasketItems.map((order) => (
                    <LabOrderBasketItemTile
                      key={order.uuid}
                      onItemClick={() => launchLabOrderForm(orderTypeUuid, order)}
                      onRemoveClick={() => removeLabOrder(order)}
                      orderBasketItem={order}
                      patientUuid={patientUuid}
                      orderLocationUuid={orderLocationUuid}
                    />
                  ))}
                </>
              )}

              {discontinuedOrderBasketItems.length > 0 && (
                <>
                  {discontinuedOrderBasketItems.map((order) => (
                    <LabOrderBasketItemTile
                      key={order.uuid}
                      onItemClick={() => launchLabOrderForm(orderTypeUuid, order)}
                      onRemoveClick={() => removeLabOrder(order)}
                      orderBasketItem={order}
                      patientUuid={patientUuid}
                      orderLocationUuid={orderLocationUuid}
                    />
                  ))}
                </>
              )}
            </>
          )}
        </>
      )}
    </Tile>
  );
}

export default LabOrderBasketPanelExtension;
