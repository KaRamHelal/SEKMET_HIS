import { renderHook } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useAreBackendModuleInstalled } from './useAreBackendModuleInstalled';
import { useOrderHint } from './useOrderHint';
import { useOrderPrice } from './useOrderPrice';

vi.mock('./useAreBackendModuleInstalled', () => ({ useAreBackendModuleInstalled: vi.fn() }));
vi.mock('./useOrderHint', () => ({ useOrderHint: vi.fn() }));

const mockModuleCheck = vi.mocked(useAreBackendModuleInstalled);
const mockUseOrderHint = vi.mocked(useOrderHint);
const orderableUuid = '34c43cd4-6c28-460c-9e01-5a2776c5483c';
const patientUuid = 'ef11f797-075d-4afc-a31b-9c04ad83c163';
const locationUuid = '7f65d926-57d6-4402-ae10-a5b3bcbf7986';

describe('useOrderPrice', () => {
  beforeEach(() => {
    mockModuleCheck.mockReturnValue({
      areModulesInstalled: true,
      isCheckingModules: false,
      moduleCheckError: undefined,
    });
    mockUseOrderHint.mockReturnValue({ status: 'loading' });
  });

  it('depends only on FHIR Proxy and supplies the complete price context', () => {
    renderHook(() => useOrderPrice(orderableUuid, patientUuid, locationUuid));

    expect(mockModuleCheck).toHaveBeenCalledWith('fhirproxy');
    expect(mockUseOrderHint).toHaveBeenCalledWith({
      kind: 'price',
      orderableUuid,
      patientUuid,
      locationUuid,
    });
  });

  it('supplies a CIEL laboratory orderable exactly', () => {
    const cielOrderable = '785AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA';
    renderHook(() => useOrderPrice(cielOrderable, patientUuid, locationUuid));

    expect(mockUseOrderHint).toHaveBeenCalledWith({
      kind: 'price',
      orderableUuid: cielOrderable,
      patientUuid,
      locationUuid,
    });
  });

  it('does not issue a search without complete canonical context', () => {
    const { result } = renderHook(() => useOrderPrice(orderableUuid, '', locationUuid));

    expect(mockUseOrderHint).toHaveBeenCalledWith(null);
    expect(result.current).toEqual({ data: null, status: 'idle', isLoading: false });
  });

  it('preserves an authoritative zero price', () => {
    mockUseOrderHint.mockReturnValue({
      status: 'ready',
      expiresAt: Date.now() + 1000,
      hint: {
        amount: 0,
        currency: 'EGP',
        productUom: 'Unit',
        computedAt: new Date().toISOString(),
        locationUuid,
      },
    });

    const { result } = renderHook(() => useOrderPrice(orderableUuid, patientUuid, locationUuid));

    expect(result.current.status).toBe('ready');
    expect(result.current.data?.amount).toBe(0);
  });

  it('returns a sanitized unavailable state when FHIR Proxy is absent', () => {
    mockModuleCheck.mockReturnValue({
      areModulesInstalled: false,
      isCheckingModules: false,
      moduleCheckError: undefined,
    });

    const { result } = renderHook(() => useOrderPrice(orderableUuid, patientUuid, locationUuid));

    expect(result.current).toEqual({ data: null, status: 'unavailable', isLoading: false });
  });
});
