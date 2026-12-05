import React, { type ComponentProps } from 'react';
import { Layer, OverflowMenu, OverflowMenuItem } from '@carbon/react';
import {
  invalidateVisitByUuid,
  useLaunchWorkspaceRequiringVisit,
  useOrderBasket,
  type Order,
  type OrderBasketWindowProps,
  type PatientWorkspaceGroupProps,
} from '@openmrs/esm-patient-common-lib';
import { launchWorkspace2, UserHasAccess } from '@openmrs/esm-framework';
import { useSWRConfig } from 'swr';
import { type MedicalSupplyOrderBasketItem, type MedicalSupplyDispenseWorkspaceProps } from '../types';
import { buildMedicalSupplyOrderItem, prepOrderPostData } from '../resources';
import { useTranslation } from 'react-i18next';

interface ModifyMedicalSupplyOrderMenuItemProps {
  orderItem: Order;
  patient: fhir.Patient;
  className: string;
  responsiveSize: ComponentProps<typeof OverflowMenu>['size'];
}

export default function ModifyMedicalSupplyOrderMenuItem({
  className,
  orderItem,
  patient,
  responsiveSize,
}: ModifyMedicalSupplyOrderMenuItemProps) {
  const { t } = useTranslation();
  const openMedicalSupplyOrderFormWorkspace = useLaunchWorkspaceRequiringVisit(
    patient.id,
    'medical-supply-orderable-concept-workspace',
  );
  const launchOrderBasket = useLaunchWorkspaceRequiringVisit(patient.id, 'order-basket');
  const { mutate } = useSWRConfig();

  const { orders, setOrders } = useOrderBasket<MedicalSupplyOrderBasketItem>(
    patient,
    orderItem.orderType.uuid,
    prepOrderPostData,
  );
  const alreadyInBasket = orders.some((x) => x.uuid === orderItem.uuid);

  const handleModifyOrder = () => {
    const order = buildMedicalSupplyOrderItem(orderItem, 'REVISE');
    setOrders([...orders, order]);
    openMedicalSupplyOrderFormWorkspace({
      orderTypeUuid: orderItem.orderType.uuid,
      order,
    });
  };

  const handleCancelOrder = () => {
    const order = buildMedicalSupplyOrderItem(orderItem, 'DISCONTINUE');
    setOrders([...orders, order]);
    launchOrderBasket();
  };

  const handleRecordFulfillment = () => {
    launchWorkspace2<MedicalSupplyDispenseWorkspaceProps, OrderBasketWindowProps, PatientWorkspaceGroupProps>(
      'medical-supply-dispense-workspace',
      { orderItem },
      { encounterUuid: orderItem.encounter.uuid },
      {
        patient,
        patientUuid: patient.id,
        visitContext: orderItem.encounter.visit,
        mutateVisitContext: () => invalidateVisitByUuid(mutate, orderItem.encounter.visit.uuid),
      },
    );
  };

  return (
    <Layer>
      <OverflowMenu
        align="left"
        flipped
        aria-label={t('actionsMenu', 'Actions menu')}
        selectorPrimaryFocus={'#modify'}
        size={responsiveSize}
      >
        <UserHasAccess privilege="Edit Medication Dispense">
          <OverflowMenuItem
            className={className}
            id="record-fulfillment"
            itemText={t('recordMedicalSupplyFulfillment', 'Record medical supply fulfillment')}
            onClick={handleRecordFulfillment}
          />
        </UserHasAccess>
        <OverflowMenuItem
          className={className}
          disabled={alreadyInBasket}
          id="modify"
          itemText={t('modifyOrder', 'Modify order')}
          onClick={handleModifyOrder}
        />
        <OverflowMenuItem
          className={className}
          disabled={alreadyInBasket || orderItem?.action === 'DISCONTINUE'}
          hasDivider
          id="discontinue"
          isDelete
          itemText={t('cancelOrder', 'Cancel order')}
          onClick={handleCancelOrder}
        />
      </OverflowMenu>
    </Layer>
  );
}
