import React from 'react';
import { type Workspace2DefinitionProps } from '@openmrs/esm-framework';
import { type ExportedOrderBasketWindowProps } from '@openmrs/esm-patient-common-lib';
import AddGeneralOrder from './add-general-order.component';
import { type AddGeneralOrderWorkspaceProps } from './add-general-order.workspace';

/**
 * This workspace displays the order form for adding or editing a general order.
 *
 * This workspace is meant for use outside the patient chart.
 * @see exported-add-general-order.workspace.tsx
 */
const ExportedAddGeneralOrderWorkspace: React.FC<
  Workspace2DefinitionProps<AddGeneralOrderWorkspaceProps, ExportedOrderBasketWindowProps, {}>
> = ({
  workspaceProps: { order: initialOrder, orderTypeUuid, orderToEditOrdererUuid },
  windowProps: { patient, visitContext },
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

export default ExportedAddGeneralOrderWorkspace;
