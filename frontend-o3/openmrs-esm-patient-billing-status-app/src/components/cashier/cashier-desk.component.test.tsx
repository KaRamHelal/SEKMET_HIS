import React from 'react';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useConfig } from '@openmrs/esm-framework';
import CashierDesk from './cashier-desk.component';

const resource = jest.requireMock('../../resources/cashier-desk.resource');

jest.mock('../../resources/cashier-desk.resource', () => ({
  useCashierSession: jest.fn(),
  useDiscountRequests: jest.fn(() => ({ requests: [], isLoading: false, mutate: jest.fn() })),
  useRefundRequests: jest.fn(() => ({ requests: [], isLoading: false, mutate: jest.fn() })),
  openCashierSession: jest.fn(),
  closeCashierSession: jest.fn(),
  decideDiscount: jest.fn(),
  decideRefund: jest.fn(),
}));

const openingSession = {
  id: 1,
  name: 'POS/00001',
  desk_id: 7,
  desk: 'Outpatient Cash Desk',
  state: 'opening_control',
  user: 'Cashier',
  mine: true,
  opened_at: false,
  opening_cash: 0,
  expected_cash: 0,
  currency: 'EGP',
};

describe('CashierDesk (HIS-0020 D222)', () => {
  beforeEach(() => {
    jest.mocked(useConfig).mockReturnValue({ erpActivationUrl: 'https://erp.example/srx/cashier-desk' } as any);
  });

  it('labels an opening session and starts it with the counted opening cash', async () => {
    const user = userEvent.setup();
    resource.useCashierSession.mockReturnValue({
      status: { session: openingSession, desks: [] },
      isLoading: false,
      mutate: jest.fn(),
    });
    resource.openCashierSession.mockResolvedValue({});
    render(<CashierDesk />);
    expect(screen.getByText('Opening')).toBeInTheDocument();
    expect(screen.queryByText('opening_control')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Close session' })).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Start session' }));
    expect(resource.openCashierSession).toHaveBeenCalledWith(7, 0);
  });

  it('offers counting and closing only once the session is open', () => {
    resource.useCashierSession.mockReturnValue({
      status: { session: { ...openingSession, state: 'opened' }, desks: [] },
      isLoading: false,
      mutate: jest.fn(),
    });
    render(<CashierDesk />);
    expect(screen.getByText('Open')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Close session' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Start session' })).not.toBeInTheDocument();
  });

  it('sends a person without an ERP account through ERP sign-in once', () => {
    const assign = jest.fn();
    Object.defineProperty(window, 'location', { value: { ...window.location, assign }, writable: true });
    resource.useCashierSession.mockReturnValue({ status: { erpAccount: 'missing' }, isLoading: false, mutate: jest.fn() });
    render(<CashierDesk />);
    expect(assign).toHaveBeenCalledWith('https://erp.example/srx/cashier-desk');
    expect(screen.getByText('Activating your ERP account')).toBeInTheDocument();
  });
});
