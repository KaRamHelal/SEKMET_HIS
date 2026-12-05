import { useEffect, useMemo, useRef, useState } from 'react';
import {
  getOrderHintRequestKey,
  invalidateOrderHintCache,
  isOrderHintCacheFresh,
  isOrderHintRequestPending,
  type OrderHintRequest,
  type OrderHintSearchResult,
  subscribeToOrderHint,
} from './order-hint.resource';

interface ManagedHintState {
  key: string | null;
  result: OrderHintSearchResult | null;
}

export type ManagedOrderHintResult = OrderHintSearchResult | { status: 'idle' } | { status: 'loading' };

export function useOrderHint(request: OrderHintRequest | null): ManagedOrderHintResult {
  const requestKey = request ? getOrderHintRequestKey(request) : null;
  const [state, setState] = useState<ManagedHintState>({ key: null, result: null });
  const [revalidation, setRevalidation] = useState(0);
  const generation = useRef(0);

  useEffect(() => {
    const activeGeneration = ++generation.current;
    if (!request || !requestKey) {
      setState({ key: null, result: null });
      return;
    }

    setState({ key: requestKey, result: null });
    return subscribeToOrderHint(request, (result) => {
      if (generation.current === activeGeneration) {
        setState({ key: requestKey, result });
      }
    });
  }, [request, requestKey, revalidation]);

  useEffect(() => {
    if (!request || typeof window === 'undefined') {
      return;
    }
    const revalidateIfStale = () => {
      if (!isOrderHintCacheFresh(request) && !isOrderHintRequestPending(request)) {
        setRevalidation((value) => value + 1);
      }
    };
    window.addEventListener('focus', revalidateIfStale);
    window.addEventListener('online', revalidateIfStale);
    return () => {
      window.removeEventListener('focus', revalidateIfStale);
      window.removeEventListener('online', revalidateIfStale);
    };
  }, [request]);

  const visibleResult = state.key === requestKey ? state.result : null;

  useEffect(() => {
    if (!request || !visibleResult || visibleResult.status === 'unavailable') {
      return;
    }
    const delay = Math.max(0, visibleResult.expiresAt - Date.now());
    const timer = setTimeout(() => {
      invalidateOrderHintCache(request);
      if (visibleResult.status === 'ready') {
        setState((current) =>
          current.key === requestKey ? { key: requestKey, result: { status: 'unavailable' } } : current,
        );
      }
    }, delay);
    return () => clearTimeout(timer);
  }, [request, requestKey, visibleResult]);

  return useMemo<ManagedOrderHintResult>(() => {
    if (!requestKey) {
      return { status: 'idle' };
    }
    return visibleResult ?? { status: 'loading' };
  }, [requestKey, visibleResult]);
}
