import { describe, expect, it } from 'vitest';
import routes from './routes.json';

describe('ward workspace routes', () => {
  it('routes general orders to the exported typed-order workspace', () => {
    const workspace = routes.workspaces2.find(
      ({ name }) => name === 'ward-patient-order-basket-add-general-order-workspace',
    );

    expect(workspace).toEqual(
      expect.objectContaining({
        component: '@openmrs/esm-patient-orders-app#exportedAddGeneralOrderWorkspace',
        window: 'ward-patient-order-basket',
      }),
    );
  });
});
