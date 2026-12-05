import React from 'react';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import CashTenderModal from './cash-tender.modal';

const mockedCollectOutpatientCash = jest.mocked(require('../../resources/billing-status.resource').collectOutpatientCash);

jest.mock('../../resources/billing-status.resource', () => ({
  collectOutpatientCash: jest.fn(),
}));

const consultation = {
  serviceRequestUuid: '11111111-1111-4111-8111-111111111111',
  queueEntryUuid: '22222222-2222-4222-8222-222222222222',
  patientUuid: 'test-patient-uuid',
  visitUuid: '33333333-3333-4333-8333-333333333333',
  orderableUuid: '44444444-4444-4444-8444-444444444444',
  display: 'Outpatient Consultation',
};
const paymentStatus = {
  resource_uuid: consultation.serviceRequestUuid,
  status: 'unpaid' as const,
  amount: 150,
  currency: 'EGP',
  charge_state: false as const,
  detail: false as const,
};
const result = (status: string, retry_forbidden: boolean) =>
  ({
    data: {
      command_id: '55555555-5555-4555-8555-555555555555',
      resource_uuid: consultation.serviceRequestUuid,
      status,
      retry_forbidden,
      amount: 150,
      currency: 'EGP',
      detail: status === 'succeeded' ? false : 'pos_session_required',
    },
  }) as any;

describe('CashTenderModal', () => {
  it('retries a safely failed collection with the same command and reports success', async () => {
    const user = userEvent.setup();
    jest.spyOn(global.crypto, 'randomUUID').mockReturnValue('55555555-5555-4555-8555-555555555555');
    const onCollected = jest.fn().mockResolvedValue(undefined);
    mockedCollectOutpatientCash
      .mockResolvedValueOnce(result('failed_safe_to_retry', false))
      .mockResolvedValueOnce(result('succeeded', true));

    render(<CashTenderModal closeModal={jest.fn()} consultation={consultation} paymentStatus={paymentStatus} onCollected={onCollected} />);
    await user.click(screen.getByRole('button', { name: 'Confirm collection' }));
    expect(await screen.findByText(/Cash collection: failed_safe_to_retry/i)).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Confirm collection' }));

    expect(mockedCollectOutpatientCash).toHaveBeenNthCalledWith(1, '55555555-5555-4555-8555-555555555555', consultation.serviceRequestUuid);
    expect(mockedCollectOutpatientCash).toHaveBeenNthCalledWith(2, '55555555-5555-4555-8555-555555555555', consultation.serviceRequestUuid);
    expect(await screen.findByText(/Cash collection: succeeded/i)).toBeInTheDocument();
    expect(onCollected).toHaveBeenCalled();
    expect(screen.getByRole('button', { name: 'Print receipt' })).toBeInTheDocument();
  });

  it('shows the change due and refuses a tender below the amount Odoo reports', async () => {
    const user = userEvent.setup();
    render(<CashTenderModal closeModal={jest.fn()} consultation={consultation} paymentStatus={paymentStatus} />);
    const tendered = screen.getByRole('spinbutton', { name: 'Amount tendered' });

    await user.clear(tendered);
    await user.type(tendered, '200');
    expect(screen.getByText('50.00 EGP')).toBeInTheDocument();

    await user.clear(tendered);
    await user.type(tendered, '100');
    expect(screen.getByText('Less than the amount due')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Confirm collection' })).toBeDisabled();
  });
});
