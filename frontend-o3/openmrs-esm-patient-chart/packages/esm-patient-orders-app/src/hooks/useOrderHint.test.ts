import { act, renderHook } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import {
  getOrderHintRequestKey,
  isOrderHintCacheFresh,
  subscribeToOrderHint,
  type OrderHintRequest,
  type OrderHintSearchResult,
} from './order-hint.resource';
import { useOrderHint } from './useOrderHint';

vi.mock('./order-hint.resource', () => ({
  getOrderHintRequestKey: vi.fn((request: OrderHintRequest) => JSON.stringify(request)),
  invalidateOrderHintCache: vi.fn(),
  isOrderHintCacheFresh: vi.fn(() => true),
  isOrderHintRequestPending: vi.fn(() => false),
  subscribeToOrderHint: vi.fn(),
}));

const mockSubscribe = vi.mocked(subscribeToOrderHint);
const mockCacheFresh = vi.mocked(isOrderHintCacheFresh);
const mockGetKey = vi.mocked(getOrderHintRequestKey);
const firstRequest: OrderHintRequest = {
  kind: 'price',
  orderableUuid: '34c43cd4-6c28-460c-9e01-5a2776c5483c',
  patientUuid: 'ef11f797-075d-4afc-a31b-9c04ad83c163',
  locationUuid: '7f65d926-57d6-4402-ae10-a5b3bcbf7986',
};
const secondRequest: OrderHintRequest = {
  ...firstRequest,
  locationUuid: '19dbe2c0-289d-11ed-bdcb-507b9dea1806',
};

describe('useOrderHint', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockCacheFresh.mockReturnValue(true);
    mockGetKey.mockImplementation((request) => JSON.stringify(request));
  });

  it('clears old context immediately and ignores a late old-generation response', () => {
    const listeners: Array<(result: OrderHintSearchResult) => void> = [];
    const unsubscribe = vi.fn();
    mockSubscribe.mockImplementation((_request, listener) => {
      listeners.push(listener);
      return unsubscribe;
    });

    const { result, rerender } = renderHook(({ request }) => useOrderHint(request), {
      initialProps: { request: firstRequest },
    });
    expect(result.current.status).toBe('loading');

    rerender({ request: secondRequest });
    expect(result.current.status).toBe('loading');
    expect(unsubscribe).toHaveBeenCalledTimes(1);

    act(() => {
      listeners[0]({ status: 'unavailable' });
    });
    expect(result.current.status).toBe('loading');

    act(() => {
      listeners[1]({ status: 'unavailable' });
    });
    expect(result.current.status).toBe('unavailable');
  });

  it('does not subscribe without a complete request', () => {
    const { result } = renderHook(() => useOrderHint(null));

    expect(result.current.status).toBe('idle');
    expect(mockSubscribe).not.toHaveBeenCalled();
  });
});
