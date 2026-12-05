import React from 'react';
import { screen } from '@testing-library/react';
import { getLocale } from '@openmrs/esm-framework';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { renderWithSwr } from 'tools';
import { useOrderPrice } from '../hooks/useOrderPrice';
import OrderPriceDetailsComponent from './order-price-details.component';

vi.mock('../hooks/useOrderPrice', () => ({ useOrderPrice: vi.fn() }));

const mockGetLocale = vi.mocked(getLocale);
const mockUseOrderPrice = vi.mocked(useOrderPrice);
const props = {
  orderItemUuid: '34c43cd4-6c28-460c-9e01-5a2776c5483c',
  patientUuid: 'ef11f797-075d-4afc-a31b-9c04ad83c163',
  orderLocationUuid: '7f65d926-57d6-4402-ae10-a5b3bcbf7986',
};

describe('OrderPriceDetailsComponent', () => {
  beforeEach(() => {
    vi.resetAllMocks();
    mockGetLocale.mockReturnValue('en-US');
  });

  it('renders loading without exposing an old value', () => {
    mockUseOrderPrice.mockReturnValue({ data: null, status: 'loading', isLoading: true });

    renderWithSwr(<OrderPriceDetailsComponent {...props} />);

    expect(screen.getByRole('paragraph')).toBeInTheDocument();
  });

  it('renders an explicit unavailable state without a fabricated amount', () => {
    mockUseOrderPrice.mockReturnValue({ data: null, status: 'unavailable', isLoading: false });

    renderWithSwr(<OrderPriceDetailsComponent {...props} />);

    expect(screen.getByText('Price unavailable')).toBeInTheDocument();
    expect(screen.getByText('Price unavailable')).toHaveAttribute('data-order-hint-status', 'unavailable');
  });

  it('displays an authoritative zero with currency, unit, location context and freshness', () => {
    mockUseOrderPrice.mockReturnValue({
      status: 'ready',
      isLoading: false,
      data: {
        amount: 0,
        currency: 'EGP',
        productUom: 'Unit',
        computedAt: '2026-09-02T10:30:45Z',
        locationUuid: props.orderLocationUuid,
      },
    });

    renderWithSwr(<OrderPriceDetailsComponent {...props} />);

    expect(screen.getByText('Unit price:')).toBeInTheDocument();
    expect(screen.getByText('EGP 0.00')).toBeInTheDocument();
    expect(screen.getByText('/ Unit')).toBeInTheDocument();
    expect(screen.getByText(/Selected order location/)).toBeInTheDocument();
    expect(screen.getByText(/as of/)).toBeInTheDocument();
  });

  it('states that final patient responsibility remains in SEKMET ERP finance', () => {
    mockUseOrderPrice.mockReturnValue({
      status: 'ready',
      isLoading: false,
      data: {
        amount: 99.99,
        currency: 'USD',
        productUom: 'Tablet',
        computedAt: '2026-09-02T10:30:45Z',
        locationUuid: props.orderLocationUuid,
      },
    });

    renderWithSwr(<OrderPriceDetailsComponent {...props} />);

    expect(
      screen.getByLabelText(/Final patient responsibility is determined by the SEKMET ERP finance workflow/),
    ).toBeInTheDocument();
  });
});
