import React from 'react';
import { render } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import AddGeneralOrderWorkspace from './add-general-order.workspace';
import ExportedAddGeneralOrderWorkspace from './exported-add-general-order.workspace';

const mockAddGeneralOrder = vi.hoisted(() => vi.fn((_props: Record<string, unknown>) => null));

vi.mock('./add-general-order.component', () => ({
  default: mockAddGeneralOrder,
}));

const patient = { id: 'patient-uuid', resourceType: 'Patient' } as fhir.Patient;
const visitContext = { uuid: 'visit-uuid' } as any;
const order = { action: 'REVISE', previousOrder: 'order-uuid' } as any;
const closeWorkspace = vi.fn();

describe('general-order workspace contract', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('forwards the existing orderer through the patient-chart workspace', () => {
    render(
      <AddGeneralOrderWorkspace
        {...({
          workspaceProps: { order, orderTypeUuid: 'order-type-uuid', orderToEditOrdererUuid: 'orderer-uuid' },
          groupProps: { patient, visitContext },
          closeWorkspace,
        } as any)}
      />,
    );

    expect(mockAddGeneralOrder.mock.calls.at(-1)?.[0]).toEqual(
      expect.objectContaining({ orderToEditOrdererUuid: 'orderer-uuid' }),
    );
  });

  it('forwards the existing orderer through the exported workspace', () => {
    render(
      <ExportedAddGeneralOrderWorkspace
        {...({
          workspaceProps: { order, orderTypeUuid: 'order-type-uuid', orderToEditOrdererUuid: 'orderer-uuid' },
          windowProps: { patient, visitContext },
          closeWorkspace,
        } as any)}
      />,
    );

    expect(mockAddGeneralOrder.mock.calls.at(-1)?.[0]).toEqual(
      expect.objectContaining({ orderToEditOrdererUuid: 'orderer-uuid' }),
    );
  });
});
