import { defineConfigSchema, getAsyncLifecycle, getSyncLifecycle } from '@openmrs/esm-framework';
import { configSchema } from './config-schema';
import CashierDeskDashboardLink from './components/cashier/cashier-desk-dashboard-link.component';

const moduleName = '@mekomsolutions/esm-patient-billing-status-app';

const options = {
  featureName: 'root-world',
  moduleName,
};

export const importTranslation = require.context('../translations', false, /.json$/, 'lazy');

export function startupApp() {
  defineConfigSchema(moduleName, configSchema);
}

export const patientBillingStatusOverview = getAsyncLifecycle(
  () => import('../src/components/billing-status-summary.component'),
  options,
);

export const queueRowCashCollection = getAsyncLifecycle(
  () => import('../src/components/queue-row-cash-collection.component'),
  options,
);

// HIS-0020 D218: the cashier desk dashboard and its modals.
export const cashierDeskDashboardLink = getSyncLifecycle(CashierDeskDashboardLink, options);

export const cashierDesk = getAsyncLifecycle(() => import('./components/cashier/cashier-desk.component'), options);

export const cashTenderModal = getAsyncLifecycle(() => import('./components/cashier/cash-tender.modal'), options);

export const receiptModal = getAsyncLifecycle(() => import('./components/cashier/receipt.modal'), options);

export const requestDiscountModal = getAsyncLifecycle(() => import('./components/cashier/request-discount.modal'), options);

export const requestRefundModal = getAsyncLifecycle(() => import('./components/cashier/request-refund.modal'), options);

export const recordDepositModal = getAsyncLifecycle(() => import('./components/cashier/record-deposit.modal'), options);
