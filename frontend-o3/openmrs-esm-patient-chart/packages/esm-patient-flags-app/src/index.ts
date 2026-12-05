import {
  defineConfigSchema,
  defineExtensionConfigSchema,
  getAsyncLifecycle,
  registerBreadcrumbs,
} from '@openmrs/esm-framework';
import { configSchema } from './config-schema';
import { riskCountExtensionConfigSchema } from './flags/flags-risk-count-extension/extension-config-schema';
import { flagsListExtensionConfigSchema } from './flags/flags-list-extension/extension-config-schema';

const moduleName = '@openmrs/esm-patient-flags-app';

export const importTranslation = require.context('../translations', false, /.json$/, 'lazy');

export function startupApp() {
  defineConfigSchema(moduleName, configSchema);
  defineExtensionConfigSchema('patient-flags-risk-count', riskCountExtensionConfigSchema);
  defineExtensionConfigSchema('patient-flags-list', flagsListExtensionConfigSchema);

  registerBreadcrumbs([
    {
      path: `${window.spaBase}/patient-flags-admin`,
      title: () => Promise.resolve(window.i18next.t('patientFlags', 'Patient flags')),
      parent: `${window.spaBase}/system-administration`,
    },
  ]);
}

export const flagsRiskCountExtension = getAsyncLifecycle(
  () => import('./flags/flags-risk-count-extension/flags-risk-count.extension'),
  {
    featureName: 'patient-flags-risk-count',
    moduleName,
  },
);

export const flagsListExtension = getAsyncLifecycle(() => import('./flags/flags-list-extension/flags-list.extension'), {
  featureName: 'patient-flags-overview',
  moduleName,
});

export const patientFlagsWorkspace = getAsyncLifecycle(() => import('./flags/flags-workspace/flags.workspace'), {
  featureName: 'patient-flags-workspace',
  moduleName,
});

const adminOptions = { featureName: 'patient-flags-admin', moduleName };

export const flagsAdmin = getAsyncLifecycle(() => import('./admin/flags-admin.component'), adminOptions);

export const flagsAdminCardLink = getAsyncLifecycle(
  () => import('./admin/flags-admin-card-link.component'),
  adminOptions,
);

export const flagFormModal = getAsyncLifecycle(() => import('./admin/flag-form.modal'), adminOptions);

export const flagPriorityFormModal = getAsyncLifecycle(() => import('./admin/priority-form.modal'), adminOptions);

export const flagTagFormModal = getAsyncLifecycle(() => import('./admin/tag-form.modal'), adminOptions);

export const deleteFlagItemModal = getAsyncLifecycle(() => import('./admin/delete-flag-item.modal'), adminOptions);

export const flaggedPatientsModal = getAsyncLifecycle(() => import('./admin/flagged-patients.modal'), adminOptions);

/**
 * DO NOT REMOVE THE FOLLOWING TRANSLATIONS
 * t('editPatientFlags','Edit patient flags')
 */
