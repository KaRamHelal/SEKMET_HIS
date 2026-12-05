import React from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { usePatient, useVisit, type Workspace2DefinitionProps } from '@openmrs/esm-framework';
import CreateQueueEntryWorkspace from './create-queue-entry.workspace';

const patient = {
  resourceType: 'Patient',
  id: 'patient-uuid',
  name: [{ given: ['Amina'], family: 'Hassan' }],
} as fhir.Patient;

const mockUsePatient = vi.mocked(usePatient);
const mockUseVisit = vi.mocked(useVisit);
const closeWorkspace = vi.fn();
const launchChildWorkspace = vi.fn().mockResolvedValue(undefined);

const props = {
  closeWorkspace,
  launchChildWorkspace,
  workspaceProps: {
    selectedPatientUuid: patient.id,
  },
  windowProps: {
    startVisitWorkspaceName: 'queue-patient-search-start-visit-workspace',
  },
  groupProps: {},
  workspaceName: 'create-queue-entry-workspace',
  windowName: 'add-queue-entry',
  isRootWorkspace: true,
  showActionMenu: true,
} as Workspace2DefinitionProps<
  { selectedPatientUuid: string; currentServiceQueueUuid?: string },
  { startVisitWorkspaceName: string },
  {}
>;

describe('CreateQueueEntryWorkspace', () => {
  beforeEach(() => {
    closeWorkspace.mockClear();
    launchChildWorkspace.mockClear();
    mockUsePatient.mockReturnValue({ patient, isLoading: false, error: null } as ReturnType<typeof usePatient>);
    mockUseVisit.mockReturnValue({ activeVisit: null, isLoading: false, error: null } as ReturnType<typeof useVisit>);
  });

  it('launches the registered visit form directly while preserving the service queue context', async () => {
    const user = userEvent.setup();
    render(<CreateQueueEntryWorkspace {...props} />);

    expect(screen.getByText('Visit handled automatically')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Check in patient' }));

    expect(launchChildWorkspace).toHaveBeenCalledWith('queue-patient-search-start-visit-workspace', {
      openedFrom: 'service-queues-add-patient',
      onVisitStarted: expect.any(Function),
      patient,
      patientUuid: patient.id,
      showPatientHeader: true,
    });

    const onVisitStarted = launchChildWorkspace.mock.calls[0][1].onVisitStarted;
    onVisitStarted();
    expect(closeWorkspace).toHaveBeenCalledWith({ closeWindow: true, discardUnsavedChanges: true });
  });
});
