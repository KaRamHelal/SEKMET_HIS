import React from 'react';
import {
  type OrderBasketItem,
  type OrderBasketWindowProps,
  type PatientWorkspace2DefinitionProps,
} from '@openmrs/esm-patient-common-lib';
import AddGeneralOrder from './add-general-order.component';

export interface AddGeneralOrderWorkspaceProps {
  order?: OrderBasketItem;
  orderTypeUuid: string;

  /**
   * This field should only be supplied for an existing order saved to the backend.
   */
  orderToEditOrdererUuid?: string;
}

/**
 * This workspace displays the order form for adding or editing a general order.
 *
 * This workspace must only be used within the patient chart.
 * @see exported-add-general-order.workspace.tsx
 */
const AddGeneralOrderWorkspace: React.FC<
  PatientWorkspace2DefinitionProps<AddGeneralOrderWorkspaceProps, OrderBasketWindowProps>
> = ({
  workspaceProps: { order: initialOrder, orderTypeUuid, orderToEditOrdererUuid },
  groupProps: { patient, visitContext, mutateVisitContext },
  closeWorkspace,
}) => {
  return (
    <AddGeneralOrder
      initialOrder={initialOrder}
      orderTypeUuid={orderTypeUuid}
      orderToEditOrdererUuid={orderToEditOrdererUuid}
      patient={patient}
      visitContext={visitContext}
      closeWorkspace={closeWorkspace}
    />
  );
};

export default AddGeneralOrderWorkspace;
