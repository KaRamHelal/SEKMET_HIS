import { useMemo } from 'react';
import { type OrderAvailabilityHint, type OrderHintStatus } from '../types/order';
import { useAreBackendModuleInstalled } from './useAreBackendModuleInstalled';
import { isCanonicalOrderHintUuid, isOrderableUuid, type AvailabilityHintRequest } from './order-hint.resource';
import { useOrderHint } from './useOrderHint';

interface UseOrderStockInfoResult {
  data: OrderAvailabilityHint | null;
  status: OrderHintStatus;
  isLoading: boolean;
}

export const useOrderStockInfo = (
  orderItemUuid: string,
  patientUuid: string,
  orderLocationUuid: string,
): UseOrderStockInfoResult => {
  const { areModulesInstalled, isCheckingModules, moduleCheckError } = useAreBackendModuleInstalled('fhirproxy');
  const hasCompleteContext = Boolean(orderItemUuid && patientUuid && orderLocationUuid);
  const hasCanonicalContext =
    hasCompleteContext &&
    isOrderableUuid(orderItemUuid) &&
    isCanonicalOrderHintUuid(patientUuid) &&
    isCanonicalOrderHintUuid(orderLocationUuid);
  const request = useMemo<AvailabilityHintRequest | null>(
    () =>
      hasCanonicalContext && areModulesInstalled && !isCheckingModules
        ? {
            kind: 'availability',
            orderableUuid: orderItemUuid,
            patientUuid,
            locationUuid: orderLocationUuid,
          }
        : null,
    [areModulesInstalled, hasCanonicalContext, isCheckingModules, orderItemUuid, orderLocationUuid, patientUuid],
  );
  const result = useOrderHint(request);

  return useMemo<UseOrderStockInfoResult>(() => {
    if (!hasCompleteContext) {
      return { data: null, status: 'idle', isLoading: false };
    }
    if (!hasCanonicalContext || moduleCheckError || (!isCheckingModules && !areModulesInstalled)) {
      return { data: null, status: 'unavailable', isLoading: false };
    }
    if (isCheckingModules || result.status === 'loading' || result.status === 'idle') {
      return { data: null, status: 'loading', isLoading: true };
    }
    if (result.status === 'not-applicable') {
      return { data: null, status: 'not-applicable', isLoading: false };
    }
    if (result.status !== 'ready' || !('quantity' in result.hint)) {
      return { data: null, status: 'unavailable', isLoading: false };
    }
    return { data: result.hint, status: 'ready', isLoading: false };
  }, [areModulesInstalled, hasCanonicalContext, hasCompleteContext, isCheckingModules, moduleCheckError, result]);
};
