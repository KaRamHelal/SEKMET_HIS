/* eslint-disable -- Test file uses React Testing Library patterns that conflict
   with current ESLint rules. TODO: Investigate updating test patterns or ESLint config */
import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, render, screen } from '@testing-library/react';
import {
  configExtensionStore,
  configInternalStore,
  defineConfigSchema,
  provide,
  temporaryConfigStore,
  type ConfigExtensionStore,
  type ConfigInternalStore,
  type TemporaryConfigStore,
} from '@openmrs/esm-config';
import { type MockedStore } from '@openmrs/esm-state/mock';
import { useConfig } from './useConfig';
import { ComponentContext } from './ComponentContext';

vi.mock('@openmrs/esm-state', () => import('@openmrs/esm-state/mock'));

const mockConfigInternalStore = configInternalStore as MockedStore<ConfigInternalStore>;
const mockConfigExtensionStore = configExtensionStore as MockedStore<ConfigExtensionStore>;
const mockTemporaryConfigStore = temporaryConfigStore as MockedStore<TemporaryConfigStore>;

function RenderConfig(props) {
  const config = useConfig();

  return <button>{config[props.configKey]}</button>;
}

function RenderExternalConfig(props) {
  const config = useConfig({ externalModuleName: props.externalModuleName });

  return <button>{config[props.configKey]}</button>;
}

function clearConfig() {
  mockConfigExtensionStore.resetMock();
  mockTemporaryConfigStore.resetMock();
  mockConfigInternalStore.resetMock();
}

function mountExtensions(
  extensions: Array<{
    moduleName: string;
    extensionSlotModuleName: string;
    extensionSlotName: string;
    extensionId: string;
  }>,
) {
  configExtensionStore.setState({
    mountedExtensions: extensions.map(
      ({ moduleName, extensionSlotModuleName, extensionSlotName, extensionId }) => ({
        slotModuleName: extensionSlotModuleName,
        extensionModuleName: moduleName,
        slotName: extensionSlotName,
        extensionId,
      }),
    ),
  });
}

describe(`useConfig in root context`, () => {
  afterEach(clearConfig);

  it('can return config as a react hook', async () => {
    defineConfigSchema('foo-module', {
      thing: {
        _default: 'The first thing',
      },
    });

    render(
      <React.Suspense fallback={<div>Suspense!</div>}>
        <ComponentContext.Provider value={{ moduleName: 'foo-module', featureName: 'foo-feature' }}>
          <RenderConfig configKey="thing" />
        </ComponentContext.Provider>
      </React.Suspense>,
    );

    expect(await screen.findByText('The first thing')).toBeInTheDocument();
  });

  it('can handle multiple calls to useConfig from different modules', async () => {
    defineConfigSchema('foo-module', {
      thing: {
        _default: 'foo thing',
      },
    });

    defineConfigSchema('bar-module', {
      thing: {
        _default: 'bar thing',
      },
    });

    render(
      <React.Suspense fallback={<div>Suspense!</div>}>
        <ComponentContext.Provider value={{ moduleName: 'foo-module', featureName: 'foo-feature' }}>
          <RenderConfig configKey="thing" />
        </ComponentContext.Provider>
      </React.Suspense>,
    );

    expect(await screen.findByText('foo thing')).toBeInTheDocument();

    render(
      <React.Suspense fallback={<div>Suspense!</div>}>
        <ComponentContext.Provider value={{ moduleName: 'bar-module', featureName: 'bar-feature' }}>
          <RenderConfig configKey="thing" />
        </ComponentContext.Provider>
      </React.Suspense>,
    );

    expect(await screen.findByText('bar thing')).toBeInTheDocument();
  });

  it('updates with a new value when the temporary config is updated', async () => {
    defineConfigSchema('foo-module', {
      thing: {
        _default: 'The first thing',
      },
    });

    render(
      <React.Suspense fallback={<div>Suspense!</div>}>
        <ComponentContext.Provider value={{ moduleName: 'foo-module', featureName: 'foo-feature' }}>
          <RenderConfig configKey="thing" />
        </ComponentContext.Provider>
      </React.Suspense>,
    );

    expect(await screen.findByText('The first thing')).toBeInTheDocument();

    act(() =>
      temporaryConfigStore.setState({
        config: { 'foo-module': { thing: 'A new thing' } },
      }),
    );

    expect(await screen.findByText('A new thing')).toBeInTheDocument();
  });
});

describe(`useConfig in an extension`, () => {
  afterEach(clearConfig);

  it('can return extension config as a react hook', async () => {
    mountExtensions([
      {
        moduleName: 'ext-module',
        extensionSlotName: 'fooSlot',
        extensionSlotModuleName: 'slot-mod',
        extensionId: 'barExt#id1',
      },
    ]);
    defineConfigSchema('ext-module', {
      thing: {
        _default: 'The basics',
      },
    });

    render(
      <React.Suspense fallback={<div>Suspense!</div>}>
        <ComponentContext.Provider
          value={{
            moduleName: 'ext-module',
            featureName: 'ext-feature',
            extension: {
              extensionSlotName: 'fooSlot',
              extensionSlotModuleName: 'slot-mod',
              extensionId: 'barExt#id1',
            },
          }}
        >
          <RenderConfig configKey="thing" />
        </ComponentContext.Provider>
      </React.Suspense>,
    );

    expect(await screen.findByText('The basics')).toBeInTheDocument();
  });

  it('can handle multiple extensions', async () => {
    mountExtensions([
      {
        moduleName: 'first-module',
        extensionSlotName: 'fooSlot',
        extensionSlotModuleName: 'slot-mod',
        extensionId: 'fooExt#id1',
      },
      {
        moduleName: 'second-module',
        extensionSlotName: 'fooSlot',
        extensionSlotModuleName: 'slot-mod',
        extensionId: 'barExt',
      },
    ]);
    defineConfigSchema('first-module', {
      thing: {
        _default: 'first thing',
      },
    });

    defineConfigSchema('second-module', {
      thing: {
        _default: 'second thing',
      },
    });

    render(
      <React.Suspense fallback={<div>Suspense!</div>}>
        <ComponentContext.Provider
          value={{
            moduleName: 'first-module',
            featureName: 'first-feature',
            extension: {
              extensionSlotName: 'fooSlot',
              extensionSlotModuleName: 'slot-mod',
              extensionId: 'fooExt#id1',
            },
          }}
        >
          <RenderConfig configKey="thing" />
        </ComponentContext.Provider>
        <ComponentContext.Provider
          value={{
            moduleName: 'second-module',
            featureName: 'second-feature',
            extension: {
              extensionSlotName: 'fooSlot',
              extensionSlotModuleName: 'slot-mod',
              extensionId: 'barExt',
            },
          }}
        >
          <RenderConfig configKey="thing" />
        </ComponentContext.Provider>
      </React.Suspense>,
    );

    expect(await screen.findByText('first thing')).toBeInTheDocument();
    expect(await screen.findByText('second thing')).toBeInTheDocument();
  });

  it('can handle multiple extension slots', async () => {
    mountExtensions([
      {
        moduleName: 'extension-module',
        extensionSlotName: 'slot1',
        extensionSlotModuleName: 'slot-1-module',
        extensionId: 'fooExt',
      },
      {
        moduleName: 'extension-module',
        extensionSlotName: 'slot2',
        extensionSlotModuleName: 'slot-2-module',
        extensionId: 'fooExt',
      },
    ]);
    defineConfigSchema('extension-module', {
      thing: {
        _default: 'old extension thing',
      },
    });

    provide({
      'slot-2-module': {
        extensionSlots: {
          slot2: {
            configure: {
              fooExt: { thing: 'a different thing' },
            },
          },
        },
      },
    });

    render(
      <React.Suspense fallback={<div>Suspense!</div>}>
        <ComponentContext.Provider
          value={{
            moduleName: 'extension-module',
            featureName: 'extension-feature',
            extension: {
              extensionSlotName: 'slot1',
              extensionSlotModuleName: 'slot-1-module',
              extensionId: 'fooExt',
            },
          }}
        >
          <RenderConfig configKey="thing" />
        </ComponentContext.Provider>
        <ComponentContext.Provider
          value={{
            moduleName: 'extension-module',
            featureName: 'extension-feature',
            extension: {
              extensionSlotName: 'slot2',
              extensionSlotModuleName: 'slot-2-module',
              extensionId: 'fooExt',
            },
          }}
        >
          <RenderConfig configKey="thing" />
        </ComponentContext.Provider>
      </React.Suspense>,
    );

    expect(await screen.findByText('old extension thing')).toBeInTheDocument();
    expect(await screen.findByText('a different thing')).toBeInTheDocument();
  });

  it('updates with a new value when the temporary config is updated', async () => {
    mountExtensions([
      {
        moduleName: 'ext-module',
        extensionSlotName: 'fooSlot',
        extensionSlotModuleName: 'slot-module',
        extensionId: 'barExt#id1',
      },
    ]);
    defineConfigSchema('ext-module', {
      thing: {
        _default: 'The first thing',
      },
    });

    render(
      <React.Suspense fallback={<div>Suspense!</div>}>
        <ComponentContext.Provider
          value={{
            moduleName: 'ext-module',
            featureName: 'ext-feature',
            extension: {
              extensionSlotName: 'fooSlot',
              extensionSlotModuleName: 'slot-module',
              extensionId: 'barExt#id1',
            },
          }}
        >
          <RenderConfig configKey="thing" />
        </ComponentContext.Provider>
      </React.Suspense>,
    );

    expect(await screen.findByText('The first thing')).toBeInTheDocument();

    const newConfig = { 'ext-module': { thing: 'A new thing' } };
    act(() => temporaryConfigStore.setState({ config: newConfig }));

    expect(await screen.findByText('A new thing')).toBeInTheDocument();

    const newConfig2 = {
      'slot-module': {
        extensionSlots: {
          fooSlot: {
            configure: {
              'barExt#id1': {
                thing: 'Yet another thing',
              },
            },
          },
        },
      },
    };
    act(() => temporaryConfigStore.setState({ config: newConfig2 }));

    expect(await screen.findByText('Yet another thing')).toBeInTheDocument();
  });

  it("can optionally load an external module's configuration", async () => {
    mountExtensions([
      {
        moduleName: 'first-module',
        extensionSlotName: 'fooSlot',
        extensionSlotModuleName: 'slot-mod',
        extensionId: 'fooExt#id1',
      },
    ]);
    defineConfigSchema('first-module', {
      thing: {
        _default: 'first thing',
      },
    });

    defineConfigSchema('second-module', {
      thing: {
        _default: 'second thing',
      },
    });

    render(
      <React.Suspense fallback={<div>Suspense!</div>}>
        <ComponentContext.Provider
          value={{
            moduleName: 'first-module',
            featureName: 'first-feature',
            extension: {
              extensionSlotName: 'fooSlot',
              extensionSlotModuleName: 'slot-mod',
              extensionId: 'fooExt#id1',
            },
          }}
        >
          <RenderExternalConfig externalModuleName="second-module" configKey="thing" />
        </ComponentContext.Provider>
      </React.Suspense>,
    );

    expect(await screen.findByText('second thing')).toBeInTheDocument();
  });
});
