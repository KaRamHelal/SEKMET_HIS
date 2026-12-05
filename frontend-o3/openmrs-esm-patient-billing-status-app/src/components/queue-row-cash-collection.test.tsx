import React from 'react';
import { render, screen } from '@testing-library/react';
import { userHasAccess } from '@openmrs/esm-framework';
import QueueRowCashCollection from './queue-row-cash-collection.component';

const mockedUseActiveConsultations = jest.mocked(require('../resources/billing-status.resource').useActiveConsultations);
const mockedUsePaymentStatuses = jest.mocked(require('../resources/billing-status.resource').usePaymentStatuses);

jest.mock('../resources/billing-status.resource', () => ({
  useActiveConsultations: jest.fn(),
  usePaymentStatuses: jest.fn(),
  collectOutpatientCash: jest.fn(),
}));

const consultation = (queueEntryUuid: string, serviceRequestUuid: string, display: string) => ({
  serviceRequestUuid,
  queueEntryUuid,
  patientUuid: 'patient-uuid',
  visitUuid: 'visit-uuid',
  orderableUuid: 'orderable-uuid',
  display,
});

describe('QueueRowCashCollection', () => {
  beforeEach(() => {
    jest.mocked(userHasAccess).mockReturnValue(true);
    // HIS-0020 D218: Collect cash is offered only for a charge Odoo reports as unpaid.
    const unpaid = { status: 'unpaid', amount: 100, currency: 'EGP', charge_state: false, detail: false };
    mockedUsePaymentStatuses.mockReturnValue({
      statuses: { 'sr-eye': { resource_uuid: 'sr-eye', ...unpaid }, 'sr-ortho': { resource_uuid: 'sr-ortho', ...unpaid } },
      error: null,
      isLoading: false,
      mutate: jest.fn(),
    });
  });

  it('offers Collect cash only for the consultation of its own queue entry', () => {
    mockedUseActiveConsultations.mockReturnValue({
      consultations: [
        consultation('entry-eye', 'sr-eye', 'Eye Consultation'),
        consultation('entry-ortho', 'sr-ortho', 'Orthopedic Consultation'),
      ],
      error: null,
      isLoading: false,
      mutate: jest.fn(),
    });

    render(<QueueRowCashCollection queueEntry={{ uuid: 'entry-ortho', patient: { uuid: 'patient-uuid' } }} />);

    expect(screen.getAllByRole('button', { name: 'Collect cash' })).toHaveLength(1);
  });

  it('renders nothing for a queue entry without a billable consultation', () => {
    mockedUseActiveConsultations.mockReturnValue({
      consultations: [consultation('entry-eye', 'sr-eye', 'Eye Consultation')],
      error: null,
      isLoading: false,
      mutate: jest.fn(),
    });

    render(<QueueRowCashCollection queueEntry={{ uuid: 'entry-triage', patient: { uuid: 'patient-uuid' } }} />);

    expect(screen.queryByRole('button', { name: 'Collect cash' })).not.toBeInTheDocument();
  });

  it('shows the price and Unpaid with the button, and only the Paid tag once paid', () => {
    mockedUseActiveConsultations.mockReturnValue({
      consultations: [consultation('entry-eye', 'sr-eye', 'Eye Consultation')],
      error: null,
      isLoading: false,
      mutate: jest.fn(),
    });
    const status = (state: string) => ({
      resource_uuid: 'sr-eye',
      status: state,
      amount: 228,
      currency: 'EGP',
      charge_state: 'unprepared',
      detail: false,
    });
    mockedUsePaymentStatuses.mockReturnValue({ statuses: { 'sr-eye': status('unpaid') }, error: null, isLoading: false, mutate: jest.fn() });
    const { unmount } = render(<QueueRowCashCollection queueEntry={{ uuid: 'entry-eye', patient: { uuid: 'patient-uuid' } }} />);

    expect(screen.getByText(/Unpaid · 228 EGP/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Collect cash' })).toBeInTheDocument();
    unmount();

    mockedUsePaymentStatuses.mockReturnValue({ statuses: { 'sr-eye': status('paid') }, error: null, isLoading: false, mutate: jest.fn() });
    render(<QueueRowCashCollection queueEntry={{ uuid: 'entry-eye', patient: { uuid: 'patient-uuid' } }} />);

    expect(screen.getByText(/Paid · 228 EGP/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Collect cash' })).not.toBeInTheDocument();
  });

  it('offers no Collect cash to a user without Collect Outpatient Cash', () => {
    jest.mocked(userHasAccess).mockReturnValue(false);
    mockedUseActiveConsultations.mockReturnValue({
      consultations: [consultation('entry-eye', 'sr-eye', 'Eye Consultation')],
      error: null,
      isLoading: false,
      mutate: jest.fn(),
    });

    render(<QueueRowCashCollection queueEntry={{ uuid: 'entry-eye', patient: { uuid: 'patient-uuid' } }} />);

    expect(screen.queryByRole('button', { name: 'Collect cash' })).not.toBeInTheDocument();
  });
});
