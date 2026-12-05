import { useMemo } from 'react';
import { type OrderPriceHint, type OrderHintStatus } from '../types/order';
import { useAreBackendModuleInstalled } from './useAreBackendModuleInstalled';
import { isCanonicalOrderHintUuid, isOrderableUuid, type PriceHintRequest } from './order-hint.resource';
import { useOrderHint } from './useOrderHint';

interface UseOrderPriceResult {
  data: OrderPriceHint | null;
  status: OrderHintStatus;
  isLoading: boolean;
}

export const useOrderPrice = (
  orderItemUuid: string,
  patientUuid: string,
  orderLocationUuid: string,
): UseOrderPriceResult => {
  const { areModulesInstalled, isCheckingModules, moduleCheckError } = useAreBackendModuleInstalled('fhirproxy');
  const hasCompleteContext = Boolean(orderItemUuid && patientUuid && orderLocationUuid);
  const hasCanonicalContext =
    hasCompleteContext &&
    isOrderableUuid(orderItemUuid) &&
    isCanonicalOrderHintUuid(patientUuid) &&
    isCanonicalOrderHintUuid(orderLocationUuid);
  const request = useMemo<PriceHintRequest | null>(
    () =>
      hasCanonicalContext && areModulesInstalled && !isCheckingModules
        ? {
            kind: 'price',
            orderableUuid: orderItemUuid,
            patientUuid,
            locationUuid: orderLocationUuid,
          }
        : null,
    [areModulesInstalled, hasCanonicalContext, isCheckingModules, orderItemUuid, orderLocationUuid, patientUuid],
  );
  const result = useOrderHint(request);

  return useMemo<UseOrderPriceResult>(() => {
    if (!hasCompleteContext) {
      return { data: null, status: 'idle', isLoading: false };
    }
    if (!hasCanonicalContext || moduleCheckError || (!isCheckingModules && !areModulesInstalled)) {
      return { data: null, status: 'unavailable', isLoading: false };
    }
    if (isCheckingModules || result.status === 'loading' || result.status === 'idle') {
      return { data: null, status: 'loading', isLoading: true };
    }
    if (result.status !== 'ready' || !('amount' in result.hint)) {
      return { data: null, status: 'unavailable', isLoading: false };
    }
    return { data: result.hint, status: 'ready', isLoading: false };
  }, [areModulesInstalled, hasCanonicalContext, hasCompleteContext, isCheckingModules, moduleCheckError, result]);
};
