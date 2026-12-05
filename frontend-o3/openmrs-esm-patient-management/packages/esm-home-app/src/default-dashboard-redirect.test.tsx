import React from 'react';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useParams } from 'react-router-dom';
import { SWRConfig } from 'swr';
import { openmrsFetch, useAssignedExtensions, useConfig, useSession } from '@openmrs/esm-framework';
import { DefaultDashboardRedirect } from './default-dashboard-redirect.component';

vi.mock('@openmrs/esm-framework', async (importOriginal) => ({
  ...((await importOriginal()) as object),
  openmrsFetch: vi.fn(),
  useAssignedExtensions: vi.fn(),
  useConfig: vi.fn(),
  useSession: vi.fn(),
}));

const mockOpenmrsFetch = vi.mocked(openmrsFetch);
const mockUseAssignedExtensions = vi.mocked(useAssignedExtensions);
const mockUseConfig = vi.mocked(useConfig);
const mockUseSession = vi.mocked(useSession);

const wardLocationUuid = 'bb3fb87e-9059-4f92-b8cd-f0ddb33c5cac';
const clinicLocationUuid = '1fdd5d1e-f175-4663-a446-0003e4de6b14';

function Landing() {
  return <p>landed on {useParams().dashboard}</p>;
}

function renderRedirect(sessionLocationUuid: string) {
  mockUseSession.mockReturnValue({
    user: {
      roles: [
        { display: 'Organizational: Ward Admitting Clerk' },
        { display: 'Organizational: Registration Clerk' },
      ],
    },
    sessionLocation: { uuid: sessionLocationUuid },
  } as never);

  return render(
    <SWRConfig value={{ provider: () => new Map(), dedupingInterval: 0 }}>
      <MemoryRouter initialEntries={['/home']}>
        <Routes>
          <Route path="/home" element={<DefaultDashboardRedirect />} />
          <Route path="/home/:dashboard" element={<Landing />} />
        </Routes>
      </MemoryRouter>
    </SWRConfig>,
  );
}

describe('DefaultDashboardRedirect', () => {
  beforeEach(() => {
    mockUseConfig.mockReturnValue({
      defaultDashboardPerRole: {
        'Organizational: Ward Admitting Clerk': 'ward',
        'Organizational: Registration Clerk': 'appointments',
      },
    } as never);
    mockUseAssignedExtensions.mockReturnValue([
      { meta: { name: 'ward' } },
      { meta: { name: 'appointments' } },
      { meta: { name: 'service-queues' } },
    ] as never);
    mockOpenmrsFetch.mockImplementation((url: string) =>
      Promise.resolve({
        data: { entry: url.includes(`_id=${wardLocationUuid}`) ? [{ resource: { id: wardLocationUuid } }] : [] },
      }) as never,
    );
  });

  it('opens the first role dashboard, the ward, at an admission location', async () => {
    renderRedirect(wardLocationUuid);

    expect(await screen.findByText('landed on ward')).toBeInTheDocument();
    expect(mockOpenmrsFetch).toHaveBeenCalledWith(
      expect.stringContaining(`_id=${wardLocationUuid}&_tag=Admission%20Location`),
    );
  });

  it('skips the ward dashboard at a bedless clinic and opens the next role dashboard', async () => {
    renderRedirect(clinicLocationUuid);

    expect(await screen.findByText('landed on appointments')).toBeInTheDocument();
  });

  it('does not redirect before the location readback settles', () => {
    mockOpenmrsFetch.mockReturnValue(new Promise(() => {}) as never);

    renderRedirect(clinicLocationUuid);

    expect(screen.queryByText(/landed on/)).not.toBeInTheDocument();
  });
});
