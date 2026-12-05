import React from 'react';
import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { ServiceFulfillmentSummary } from './service-fulfillment-summary.component';

vi.mock('./fulfillment', async (importOriginal) => ({
  ...(await importOriginal<typeof import('./fulfillment')>()),
  useServiceLocations: vi.fn().mockReturnValue({
    locations: [
      { uuid: 'main-pharmacy-uuid', display: 'Main Pharmacy', name: 'Main Pharmacy' },
      { uuid: 'outpatient-clinic-uuid', display: 'Outpatient Clinic', name: 'Outpatient Clinic' },
    ],
    error: undefined,
    isLoading: false,
  }),
}));

describe('ServiceFulfillmentSummary', () => {
  it('names the on-site service location and specimen collection location instead of showing their UUIDs', () => {
    render(
      <ServiceFulfillmentSummary
        selection={{
          fulfillmentDestination: 'internal',
          billingResponsibility: 'hospital',
          serviceLocation: 'on-site:main-pharmacy-uuid',
          specimenCollectionLocation: 'outpatient-clinic-uuid',
        }}
      />,
    );

    expect(screen.getByText('On site (Main Pharmacy)')).toBeInTheDocument();
    expect(screen.getByText('Outpatient Clinic')).toBeInTheDocument();
    expect(screen.queryByText(/main-pharmacy-uuid|outpatient-clinic-uuid/)).not.toBeInTheDocument();
  });
});
