/* eslint-disable testing-library/no-node-access */
import { vi, describe, it, expect, beforeEach } from 'vitest';
import React from 'react';
import userEvent from '@testing-library/user-event';
import { render, screen, waitFor } from '@testing-library/react';
import {
  type FetchResponse,
  getDefaultsFromConfigSchema,
  openmrsFetch,
  restBaseUrl,
  useConfig,
  useLayoutType,
  useSession,
  type Visit,
} from '@openmrs/esm-framework';
import { configSchema, type ConfigObject } from '../../config-schema';
import { mockSession, mockVisitAlice } from '__mocks__';
import QueueFields from './queue-fields.component';
import { outpatientConsultationQueueUuid } from './queue-fields.resource';

const mockUseConfig = vi.mocked(useConfig<ConfigObject>);
const mockUseLayoutType = vi.mocked(useLayoutType);
const mockUseSession = vi.mocked(useSession);
const mockOpenmrsFetch = vi.mocked(openmrsFetch);

vi.mock('../hooks/useQueueLocations', () => ({
  useQueueLocations: vi.fn(() => ({ queueLocations: [{ id: '1', name: 'Location 1' }] })),
}));

vi.mock('../../hooks/useQueues', async () => {
  const { outpatientConsultationQueueUuid } = await vi.importActual<typeof import('./queue-fields.resource')>(
    './queue-fields.resource',
  );
  return {
    useQueues: vi.fn().mockReturnValue({
      queues: [
        {
          uuid: outpatientConsultationQueueUuid,
          name: 'Service 1',
          allowedPriorities: [{ uuid: '197852c7-5fd4-4b33-89cc-7bae6848c65a', display: 'High' }],
          allowedStatuses: [{ uuid: '176052c7-5fd4-4b33-89cc-7bae6848c65a', display: 'In Progress' }],
        },
      ],
    }),
  };
});

describe('QueueFields', () => {
  beforeEach(() => {
    mockOpenmrsFetch.mockReset();
    mockOpenmrsFetch.mockResolvedValue({
      data: { uuid: 'new-queue-entry' },
    } as FetchResponse);
    mockUseLayoutType.mockReturnValue('small-desktop');
    mockUseSession.mockReturnValue(mockSession.data);
    mockUseConfig.mockReturnValue({ ...getDefaultsFromConfigSchema(configSchema) });
  });

  it('renders the form fields and returns the set values', async () => {
    const user = userEvent.setup();
    let onSubmit: (visit: Visit) => Promise<any> = null;
    let validateBeforeVisitSave: () => Promise<void> = null;
    const setOnSubmit = (callback, validate) => {
      onSubmit = callback;
      validateBeforeVisitSave = validate;
    };

    render(<QueueFields setOnSubmit={setOnSubmit} />);

    expect(screen.getByRole('group', { name: /queue location/i })).toBeInTheDocument();

    const locationSelect = screen.getByTitle(/select a queue location/i);
    await user.selectOptions(locationSelect, '1');

    expect(screen.getByRole('group', { name: /service/i })).toBeInTheDocument();

    const queueUuid = outpatientConsultationQueueUuid;
    const serviceSelect = screen.getByTitle(/select a queue service/i);
    await user.selectOptions(serviceSelect, queueUuid);

    expect(screen.getByText('Priority')).toBeInTheDocument();
    expect(screen.getByText('High')).toBeInTheDocument();

    await expect(validateBeforeVisitSave()).resolves.toBeUndefined();
    await onSubmit(mockVisitAlice);
    expect(mockOpenmrsFetch).toHaveBeenCalledWith(
      `${restBaseUrl}/visit-queue-entry`,
      expect.objectContaining({
        body: expect.objectContaining({
          visit: { uuid: mockVisitAlice.uuid },
          queueEntry: expect.objectContaining({
            patient: { uuid: mockVisitAlice.patient.uuid },
            queue: { uuid: queueUuid },
          }),
        }),
        method: 'POST',
      }),
    );
    expect(mockOpenmrsFetch).toHaveBeenCalledWith(
      `${restBaseUrl}/orderexpansion/consultations/ensure`,
      expect.objectContaining({
        body: { queueEntryUuid: 'new-queue-entry' },
        method: 'POST',
      }),
    );
  });

  it('rejects pre-save validation without posting a queue entry when required queue fields are missing', async () => {
    let validateBeforeVisitSave: () => Promise<void> = null;

    render(
      <QueueFields
        setOnSubmit={(_onSubmit, validate) => {
          validateBeforeVisitSave = validate;
        }}
      />,
    );

    await expect(validateBeforeVisitSave()).rejects.toThrow('Form validation failed');
    expect(mockOpenmrsFetch).not.toHaveBeenCalled();
    await waitFor(() => expect(screen.getByText('Service is required')).toBeInTheDocument());
  });

  it('reuses the matching active visit queue entry without issuing another write', async () => {
    const queueUuid = outpatientConsultationQueueUuid;
    const existingResponse = {
      data: {
        results: [{ visit: { uuid: mockVisitAlice.uuid }, queueEntry: { uuid: 'existing-queue-entry' } }],
      },
    } as FetchResponse;
    mockOpenmrsFetch.mockResolvedValueOnce(existingResponse);
    const { postQueueEntry } = await import('./queue-fields.resource');

    await expect(
      postQueueEntry(
        mockVisitAlice.uuid,
        queueUuid,
        mockVisitAlice.patient.uuid,
        '197852c7-5fd4-4b33-89cc-7bae6848c65a',
        '176052c7-5fd4-4b33-89cc-7bae6848c65a',
        0,
        '1',
        'c0c579b0-8e59-401d-8a4a-976a0b183519',
      ),
    ).resolves.toBe(existingResponse);

    expect(mockOpenmrsFetch).toHaveBeenCalledTimes(1);
    expect(mockOpenmrsFetch).toHaveBeenCalledWith(
      `${restBaseUrl}/visit-queue-entry?visit=${mockVisitAlice.uuid}&queue=${queueUuid}&patient=${mockVisitAlice.patient.uuid}&isEnded=false`,
    );
  });
});
