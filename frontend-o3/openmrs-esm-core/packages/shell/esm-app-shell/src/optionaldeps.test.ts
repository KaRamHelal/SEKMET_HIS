import { afterEach, describe, expect, it, vi } from 'vitest';

const { openmrsFetch, registerFeatureFlag, setFeatureFlag } = vi.hoisted(() => ({
  openmrsFetch: vi.fn(),
  registerFeatureFlag: vi.fn(),
  setFeatureFlag: vi.fn(),
}));

vi.mock('@openmrs/esm-framework/src/internal', async () => {
  const version = await vi.importActual<typeof import('../../../framework/esm-utils/src/version')>(
    '../../../framework/esm-utils/src/version',
  );
  return {
    openmrsFetch,
    registerFeatureFlag,
    setFeatureFlag,
    restBaseUrl: '/ws/rest/v1',
    isVersionSatisfied: version.isVersionSatisfied,
  };
});

import { setupOptionalDependencies } from './optionaldeps';

// The ward app's real optional dependency (esm-ward-app routes.json).
const feature = {
  flagName: 'bedmanagement-module',
  label: 'Ward App Patient Service',
  description: 'This module, if installed, provides services for managing patients admitted to the ward.',
};

function installWardApp() {
  (window as any).installedModules = [
    [
      '@openmrs/esm-ward-app',
      { optionalBackendDependencies: { bedmanagement: { version: '>=6.0.0 <8.0.0', feature } } },
    ],
  ];
}

describe('setupOptionalDependencies (HIS-0020)', () => {
  afterEach(() => vi.clearAllMocks());

  it('enables the feature for a four-part SRX backend module version', async () => {
    installWardApp();
    openmrsFetch.mockResolvedValue({ data: { results: [{ uuid: 'bedmanagement', version: '7.2.0.0.1' }] } });

    setupOptionalDependencies();

    await vi.waitFor(() => expect(setFeatureFlag).toHaveBeenCalledWith('bedmanagement-module', true));
    expect(registerFeatureFlag).toHaveBeenCalledWith('bedmanagement-module', feature.label, feature.description);
  });

  it('keeps the feature off when the backend module is outside the range', async () => {
    installWardApp();
    openmrsFetch.mockResolvedValue({ data: { results: [{ uuid: 'bedmanagement', version: '8.0.0.0.1' }] } });

    setupOptionalDependencies();

    await vi.waitFor(() => expect(openmrsFetch).toHaveBeenCalled());
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(setFeatureFlag).not.toHaveBeenCalled();
  });
});
