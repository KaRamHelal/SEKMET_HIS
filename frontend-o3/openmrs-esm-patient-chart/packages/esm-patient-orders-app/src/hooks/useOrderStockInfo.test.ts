import { renderHook } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useAreBackendModuleInstalled } from './useAreBackendModuleInstalled';
import { useOrderHint } from './useOrderHint';
import { useOrderStockInfo } from './useOrderStockInfo';

vi.mock('./useAreBackendModuleInstalled', () => ({ useAreBackendModuleInstalled: vi.fn() }));
vi.mock('./useOrderHint', () => ({ useOrderHint: vi.fn() }));

const mockModuleCheck = vi.mocked(useAreBackendModuleInstalled);
const mockUseOrderHint = vi.mocked(useOrderHint);
const orderableUuid = '34c43cd4-6c28-460c-9e01-5a2776c5483c';
const patientUuid = 'ef11f797-075d-4afc-a31b-9c04ad83c163';
const locationUuid = '7f65d926-57d6-4402-ae10-a5b3bcbf7986';

describe('useOrderStockInfo', () => {
  beforeEach(() => {
    mockModuleCheck.mockReturnValue({
      areModulesInstalled: true,
      isCheckingModules: false,
      moduleCheckError: undefined,
    });
    mockUseOrderHint.mockReturnValue({ status: 'loading' });
  });

  it('depends only on FHIR Proxy and keeps patient in the local request identity', () => {
    renderHook(() => useOrderStockInfo(orderableUuid, patientUuid, locationUuid));

    expect(mockModuleCheck).toHaveBeenCalledWith('fhirproxy');
    expect(mockUseOrderHint).toHaveBeenCalledWith({
      kind: 'availability',
      orderableUuid,
      patientUuid,
      locationUuid,
    });
  });

  it('preserves authoritative zero availability', () => {
    mockUseOrderHint.mockReturnValue({
      status: 'ready',
      expiresAt: Date.now() + 1000,
      hint: {
        quantity: 0,
        productUom: 'Unit',
        computedAt: new Date().toISOString(),
        locationUuid,
      },
    });

    const { result } = renderHook(() => useOrderStockInfo(orderableUuid, patientUuid, locationUuid));

    expect(result.current.status).toBe('ready');
    expect(result.current.data?.quantity).toBe(0);
  });

  it('keeps non-stockable distinct from unavailable and zero', () => {
    mockUseOrderHint.mockReturnValue({ status: 'not-applicable', expiresAt: Date.now() + 1000 });

    const { result } = renderHook(() => useOrderStockInfo(orderableUuid, patientUuid, locationUuid));

    expect(result.current).toEqual({ data: null, status: 'not-applicable', isLoading: false });
  });

  it('clears the request when the patient context is absent', () => {
    const { result } = renderHook(() => useOrderStockInfo(orderableUuid, '', locationUuid));

    expect(mockUseOrderHint).toHaveBeenCalledWith(null);
    expect(result.current).toEqual({ data: null, status: 'idle', isLoading: false });
  });
});
