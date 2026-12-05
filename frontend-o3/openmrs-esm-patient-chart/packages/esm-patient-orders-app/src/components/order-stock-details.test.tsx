import React from 'react';
import { screen } from '@testing-library/react';
import { getLocale } from '@openmrs/esm-framework';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { renderWithSwr } from 'tools';
import { useOrderStockInfo } from '../hooks/useOrderStockInfo';
import OrderStockDetailsComponent from './order-stock-details.component';

vi.mock('../hooks/useOrderStockInfo', () => ({ useOrderStockInfo: vi.fn() }));

const mockGetLocale = vi.mocked(getLocale);
const mockUseOrderStockInfo = vi.mocked(useOrderStockInfo);
const props = {
  orderItemUuid: '34c43cd4-6c28-460c-9e01-5a2776c5483c',
  patientUuid: 'ef11f797-075d-4afc-a31b-9c04ad83c163',
  orderLocationUuid: '7f65d926-57d6-4402-ae10-a5b3bcbf7986',
};

describe('OrderStockDetailsComponent', () => {
  beforeEach(() => {
    vi.resetAllMocks();
    mockGetLocale.mockReturnValue('en-US');
  });

  it('renders loading without exposing an old value', () => {
    mockUseOrderStockInfo.mockReturnValue({ data: null, status: 'loading', isLoading: true });

    renderWithSwr(<OrderStockDetailsComponent {...props} />);

    expect(screen.getByRole('paragraph')).toBeInTheDocument();
  });

  it('omits the availability hint for a non-stockable item', () => {
    mockUseOrderStockInfo.mockReturnValue({ data: null, status: 'not-applicable', isLoading: false });

    const { container } = renderWithSwr(<OrderStockDetailsComponent {...props} />);

    expect(container).toBeEmptyDOMElement();
  });

  it('renders unavailable separately from zero', () => {
    mockUseOrderStockInfo.mockReturnValue({ data: null, status: 'unavailable', isLoading: false });

    renderWithSwr(<OrderStockDetailsComponent {...props} />);

    expect(screen.getByText('Availability unavailable')).toHaveAttribute('data-order-hint-status', 'unavailable');
  });

  it('displays exact zero availability, unit, selected location context and freshness', () => {
    mockUseOrderStockInfo.mockReturnValue({
      status: 'ready',
      isLoading: false,
      data: {
        quantity: 0,
        productUom: 'Unit',
        computedAt: '2026-09-02T10:30:45Z',
        locationUuid: props.orderLocationUuid,
      },
    });

    renderWithSwr(<OrderStockDetailsComponent {...props} />);

    expect(screen.getByText('Available to dispense:')).toBeInTheDocument();
    expect(screen.getByText('0 Unit')).toBeInTheDocument();
    expect(screen.getByText(/Selected order location/)).toBeInTheDocument();
    expect(screen.getByText(/as of/)).toBeInTheDocument();
    expect(screen.queryByText(/Out of stock/i)).not.toBeInTheDocument();
  });
});
