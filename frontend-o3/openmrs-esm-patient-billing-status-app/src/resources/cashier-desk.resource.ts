import useSWR from 'swr';
import { openmrsFetch, restBaseUrl } from '@openmrs/esm-framework';
import {
  type CashierReceipt,
  type CashierSession,
  type CashierSessionStatus,
  type FinancialDecision,
  type FinancialRequest,
  type PatientDeposit,
} from '../types';

// HIS-0020 D218: every call goes to the OpenMRS ERP facade, which runs the native Odoo action as the
// signed-in person. The browser never calls Odoo and never supplies a price.
const cashierUrl = `${restBaseUrl}/erp/cashier`;

const post = <T>(path: string, body: object) =>
  openmrsFetch<T>(`${cashierUrl}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body,
  });

const query = (params: Record<string, string | undefined>) => {
  const search = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => value && search.set(key, value));
  const text = search.toString();
  return text ? `?${text}` : '';
};

export const useCashierSession = () => {
  const { data, error, isLoading, mutate } = useSWR<{ data: CashierSessionStatus }>(`${cashierUrl}/session`, openmrsFetch);
  return { status: data?.data, error, isLoading, mutate };
};

export const openCashierSession = (deskId: number, openingCash: number, note?: string) =>
  post<CashierSession>('/session/open', { deskId, openingCash, note });

export const closeCashierSession = (countedCash: number, note?: string) =>
  post<CashierSession>('/session/close', { countedCash, note });

export const fetchReceipt = (serviceRequestUuid: string) =>
  openmrsFetch<CashierReceipt>(`${cashierUrl}/receipt${query({ serviceRequestUuid })}`);

export const requestDiscount = (serviceRequestUuid: string, percent: number, reason: string) =>
  post<FinancialRequest>('/discount-requests', { serviceRequestUuid, percent, reason });

export const useDiscountRequests = (patientUuid?: string, state?: string) => {
  const url = `${cashierUrl}/discount-requests${query({ patientUuid, state })}`;
  const { data, error, isLoading, mutate } = useSWR<{ data: { results: Array<FinancialRequest> } }>(url, openmrsFetch);
  return { requests: data?.data?.results ?? [], error, isLoading, mutate };
};

export const decideDiscount = (id: number, decision: FinancialDecision) =>
  post<FinancialRequest>(`/discount-requests/${id}/decision`, { decision });

export const requestRefund = (invoiceId: number, reason: string) =>
  post<FinancialRequest>('/refund-requests', { invoiceId, reason });

export const useRefundRequests = (patientUuid?: string, state?: string) => {
  const url = `${cashierUrl}/refund-requests${query({ patientUuid, state })}`;
  const { data, error, isLoading, mutate } = useSWR<{ data: { results: Array<FinancialRequest> } }>(url, openmrsFetch);
  return { requests: data?.data?.results ?? [], error, isLoading, mutate };
};

export const decideRefund = (id: number, decision: FinancialDecision) =>
  post<FinancialRequest>(`/refund-requests/${id}/decision`, { decision });

export const recordDeposit = (patientUuid: string, amount: number, visitUuid?: string) =>
  post<PatientDeposit>('/deposits', { patientUuid, amount, visitUuid });

export const useDeposits = (patientUuid: string) => {
  const url = patientUuid ? `${cashierUrl}/deposits${query({ patientUuid })}` : null;
  const { data, error, isLoading, mutate } = useSWR<{ data: { results: Array<PatientDeposit> } }>(url, openmrsFetch);
  return { deposits: data?.data?.results ?? [], error, isLoading, mutate };
};

/** Change due for a cash tender. Odoo posts its own price; this only helps the cashier count. */
export const changeDue = (price: number, tendered: number) =>
  Number.isFinite(tendered) && tendered >= price ? Math.round((tendered - price) * 100) / 100 : null;
