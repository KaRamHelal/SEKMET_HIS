import React from 'react';
import { screen } from '@testing-library/react';
import { useBillingStatus } from '../resources/billing-status.resource';
import PatientBillingStatusSummary from './billing-status-summary.component';
import { getDefaultsFromConfigSchema, openmrsFetch, restBaseUrl, showModal, useConfig, userHasAccess } from '@openmrs/esm-framework';
import { Config, configSchema } from '../config-schema';
import { renderWithSwr } from '../tools/test-utils';
import { mockGroupedLines } from '../../__mocks__';
import userEvent from '@testing-library/user-event';

const mockedUseConfig = jest.mocked(useConfig<Config>);
const mockedUseBillingStatus = jest.mocked(useBillingStatus);
const mockedUseActiveConsultations = jest.mocked(require('../resources/billing-status.resource').useActiveConsultations);
const mockedUsePaymentStatuses = jest.mocked(require('../resources/billing-status.resource').usePaymentStatuses);
const mockedShowModal = jest.mocked(showModal);
const mockedUserHasAccess = jest.mocked(userHasAccess);

jest.mock('../resources/billing-status.resource', () => ({
  useBillingStatus: jest.fn(),
  useActiveConsultations: jest.fn(),
  usePaymentStatuses: jest.fn(),
  useInvoices: jest.fn(() => ({ invoices: [], isLoading: false, error: null, mutate: jest.fn() })),
  collectOutpatientCash: jest.fn(),
}));

jest.mock('../resources/cashier-desk.resource', () => ({
  useDeposits: jest.fn(() => ({ deposits: [], isLoading: false, error: null, mutate: jest.fn() })),
  useDiscountRequests: jest.fn(() => ({ requests: [], isLoading: false, error: null, mutate: jest.fn() })),
  useRefundRequests: jest.fn(() => ({ requests: [], isLoading: false, error: null, mutate: jest.fn() })),
}));

describe('PatientBillingStatusSummary', () => {
  beforeEach(() => {
    mockedUseConfig.mockReturnValue({
      ...getDefaultsFromConfigSchema(configSchema),
    });
    mockedUserHasAccess.mockReturnValue(true);
    mockedShowModal.mockReset();
    mockedUsePaymentStatuses.mockReturnValue({ statuses: {}, error: null, isLoading: false, mutate: jest.fn() });
    mockedUseActiveConsultations.mockReturnValue({
      consultations: [],
      error: null,
      isLoading: false,
      mutate: jest.fn(),
    });
  });

  it('should display loading state when isLoading is true', () => {
    mockedUseBillingStatus.mockImplementation(() => ({
      groupedLines: {},
      isLoading: true,
      isValidating: false,
      error: null,
      mutate: jest.fn(),
    }));

    renderWithSwr(<PatientBillingStatusSummary patient={{ id: 'test-patient-uuid' }} />);

    expect(screen.getByRole('progressbar')).toBeInTheDocument();
  });

  it('should display error state when error is present', () => {
    mockedUseBillingStatus.mockImplementation(() => ({
      groupedLines: {},
      isLoading: false,
      isValidating: false,
      error: new Error('Error fetching data'),
      mutate: jest.fn(),
    }));

    renderWithSwr(<PatientBillingStatusSummary patient={{ id: 'test-patient-uuid' }} />);

    expect(screen.getByText(/Error State/i)).toBeInTheDocument();
    expect(screen.queryByRole('table')).not.toBeInTheDocument();
  });

  it('should display empty state when there are no billing lines', () => {
    mockedUseBillingStatus.mockImplementation(() => ({
      groupedLines: {},
      isLoading: false,
      isValidating: false,
      error: null,
      mutate: jest.fn(),
    }));

    renderWithSwr(<PatientBillingStatusSummary patient={{ id: 'test-patient-uuid' }} />);

    expect(screen.getByText(/There are no {{displayText}} to display for this patient/i)).toBeInTheDocument();
  });

  it('should display billing status summary correctly', async () => {
    mockedUseBillingStatus.mockImplementation(() => ({
      groupedLines: mockGroupedLines,
      isLoading: false,
      isValidating: false,
      error: null,
      mutate: jest.fn(),
    }));

    renderWithSwr(<PatientBillingStatusSummary patient={{ id: 'test-patient-uuid' }} />);

    expect(screen.getByText('Date')).toBeInTheDocument();
    expect(screen.getByText('Status')).toBeInTheDocument();
    expect(screen.getByText('2023-05-01')).toBeInTheDocument();
    expect(screen.getByRole('img', { name: 'Approved' })).toBeInTheDocument();
  });

  // HIS-0020 D218: each consultation opens its own cash tender; the command itself is covered by the
  // tender modal's tests.
  const consultation = (serviceRequestUuid: string, display: string) => ({
    serviceRequestUuid,
    queueEntryUuid: '22222222-2222-4222-8222-222222222222',
    patientUuid: 'test-patient-uuid',
    visitUuid: '33333333-3333-4333-8333-333333333333',
    orderableUuid: '44444444-4444-4444-8444-444444444444',
    display,
  });
  const unpaid = (resource_uuid: string) => ({
    resource_uuid,
    status: 'unpaid' as const,
    amount: 100,
    currency: 'EGP',
    charge_state: false as const,
    detail: false as const,
  });
  const withTwoUnpaidConsultations = () => {
    mockedUseBillingStatus.mockReturnValue({
      groupedLines: {},
      isLoading: false,
      isValidating: false,
      error: null,
      mutate: jest.fn().mockResolvedValue(undefined),
    });
    mockedUseActiveConsultations.mockReturnValue({
      consultations: [
        consultation('11111111-1111-4111-8111-111111111111', 'Eye Consultation'),
        consultation('88888888-8888-4888-8888-888888888888', 'Orthopedic Consultation'),
      ],
      error: null,
      isLoading: false,
      mutate: jest.fn(),
    });
    mockedUsePaymentStatuses.mockReturnValue({
      statuses: {
        '11111111-1111-4111-8111-111111111111': unpaid('11111111-1111-4111-8111-111111111111'),
        '88888888-8888-4888-8888-888888888888': unpaid('88888888-8888-4888-8888-888888888888'),
      },
      error: null,
      isLoading: false,
      mutate: jest.fn(),
    });
  };

  it('opens the cash tender for the consultation whose Collect cash was pressed', async () => {
    const user = userEvent.setup();
    withTwoUnpaidConsultations();

    renderWithSwr(<PatientBillingStatusSummary patient={{ id: 'test-patient-uuid' }} />);

    expect(screen.getByText('Eye Consultation')).toBeInTheDocument();
    expect(screen.getAllByRole('button', { name: 'Request discount' })).toHaveLength(2);
    const buttons = screen.getAllByRole('button', { name: 'Collect cash' });
    expect(buttons).toHaveLength(2);
    await user.click(buttons[1]);

    expect(mockedShowModal).toHaveBeenCalledTimes(1);
    expect(mockedShowModal.mock.calls[0][0]).toBe('cashier-tender-modal');
    expect(mockedShowModal.mock.calls[0][1]).toEqual(
      expect.objectContaining({
        consultation: expect.objectContaining({ serviceRequestUuid: '88888888-8888-4888-8888-888888888888' }),
      }),
    );
  });

  it('offers no cash actions to a user without Collect Outpatient Cash', () => {
    mockedUserHasAccess.mockReturnValue(false);
    withTwoUnpaidConsultations();

    renderWithSwr(<PatientBillingStatusSummary patient={{ id: 'test-patient-uuid' }} />);

    expect(screen.queryByRole('button', { name: 'Collect cash' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Record deposit' })).not.toBeInTheDocument();
  });
});
