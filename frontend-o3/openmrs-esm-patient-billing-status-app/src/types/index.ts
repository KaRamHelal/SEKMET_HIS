import type { OpenmrsResource } from '@openmrs/esm-framework';

export interface PatientVisit {
  uuid: string;
  encounters?: Array<{
    orders?: Array<{
      uuid: string;
      display: string;
      drug: {
        display: string;
      };
    }>;
  }>;
  startDatetime: string;
  stopDatetime: string;
}

export interface BillingVisit {
  uuid: string;
  order: string;
  startDate: string;
  endDate: string;
}

export interface BillingLineGroup {
  id: string;
  visit: BillingLine['visit'];
  date?: string;
  status: boolean;
  lines: BillingLine[];
}

export type GroupedBillingLines = Record<string, BillingLineGroup>;

export interface BillingLine {
  id: string | number;
  date: string;
  visit?: BillingVisit;
  document: string;
  order: string;
  tags: string[];
  displayName: string;
  approved: boolean;
}

export interface ErpOrder extends OpenmrsResource {
  order_lines: Array<{
    id: string;
    qty_invoiced: number;
    qty_to_invoice: number;
    external_id: string;
    product_id: Array<number | string>;
    display_name: string;
    product_uom_qty: number;
    product_uom: Array<number | string>;
    invoice_lines: Array<number>;
    name: string;
  }>;
  date_order: string;
  name: string;
}

export interface ErpInvoice extends OpenmrsResource {
  invoice_lines: Array<{
    id: number;
    move_name: string;
    name: string;
    quantity: number;
    product_id: Array<number | string>;
    product_uom_id: Array<number | string>;
  }>;
  date: string;
  invoice_date_due: string;
  payment_state: string;
  invoice_origin: string;
  number: string;
}

export interface FinancialSummary {
  patientUuid: string;
  readOnly: true;
  orders: ErpOrder[];
  invoices: ErpInvoice[];
  claims: Array<{
    id: number;
    claim_identifier: string;
    openmrs_visit_uuid: string;
    state: string;
    claimed_amount: number;
    approved_amount: number;
    paid_amount: number;
    patient_responsibility: number;
  }>;
}

export interface ConsultationServiceRequest {
  serviceRequestUuid: string;
  queueEntryUuid: string;
  patientUuid: string;
  visitUuid: string;
  orderableUuid: string;
  display: string;
}

export interface OutpatientCashResult {
  command_id: string;
  resource_uuid: string;
  status: string;
  retry_forbidden: boolean;
  charge_state: string | false;
  sale_line_id: number | false;
  sale_order_id: number | false;
  pos_order_id: number | false;
  attempt_id: number | false;
  amount: number;
  remaining: number;
  currency: string | false;
  frozen_price_unit: number;
  claim_user: string | false;
  claim_until: string | false;
  actor_id: number;
  detail: string | false;
}

export interface OutpatientPaymentStatus {
  resource_uuid: string;
  status: 'unpaid' | 'paid' | 'in_progress' | 'outcome_unknown' | 'billed' | 'not_ready';
  amount: number;
  currency: string | false;
  charge_state: string | false;
  detail: string | false;
}

/** HIS-0020 D218: the O3 cashier desk over the Odoo finance owner. Odoo answers every field. */
export interface CashierDesk {
  id: number;
  name: string;
  session_state: string | false;
  session_user: string | false;
  mine: boolean;
}

export interface CashierSession {
  id: number;
  name: string;
  desk_id: number;
  desk: string;
  state: string;
  user: string;
  mine: boolean;
  opened_at: string | false;
  opening_cash: number;
  expected_cash: number;
  currency: string;
}

export interface CashierSessionStatus {
  session?: CashierSession | false;
  desks?: Array<CashierDesk>;
  /** Odoo has no account for the signed-in person yet (HIS-0020 D222). */
  erpAccount?: 'missing';
}

export interface CashierReceipt {
  resource_uuid: string;
  receipt: string;
  order: string;
  date: string | false;
  cashier: string;
  session: string;
  patient: string;
  company: string;
  company_address: string;
  company_vat: string;
  currency: string;
  lines: Array<{ product: string; quantity: number; unit_price: number; discount: number; total: number }>;
  payments: Array<{ method: string; amount: number }>;
  amount_total: number;
  amount_tax: number;
  amount_paid: number;
}

export interface FinancialRequest {
  id: number;
  name: string;
  state: string;
  reason: string;
  requester: string;
  requested_at: string | false;
  approver: string | false;
  decided_at: string | false;
  patient?: string;
  target?: string;
  document?: string;
  current_discount?: number;
  requested_discount?: number;
  invoice?: string;
  invoice_id?: number;
  amount?: number;
  currency?: string;
  credit_note?: string | false;
}

export interface PatientDeposit {
  id: number;
  name: string;
  date: string;
  state: string;
  amount: number;
  allocated_amount: number;
  available_amount: number;
  currency: string;
  payment: string;
}

export type FinancialDecision = 'approve' | 'reject' | 'cancel';
