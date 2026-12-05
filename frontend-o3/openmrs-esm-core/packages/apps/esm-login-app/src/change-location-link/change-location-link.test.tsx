import React from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import userEvent from '@testing-library/user-event';
import { render, screen } from '@testing-library/react';
import { navigate, type Session, useSession } from '@openmrs/esm-framework';
import { useValidateLocationUuid } from '../login.resource';
import ChangeLocationLink from './change-location-link.extension';

vi.mock('../login.resource', () => ({
  useValidateLocationUuid: vi.fn(),
}));

const mockNavigate = vi.mocked(navigate);
const mockUseSession = vi.mocked(useSession);
const mockUseValidateLocationUuid = vi.mocked(useValidateLocationUuid);

delete window.location;
(window.location as Location) = new URL('https://dev3.openmrs.org/openmrs/spa/home') as unknown as Location;

describe('ChangeLocationLink', () => {
  beforeEach(() => {
    mockUseSession.mockReturnValue({
      sessionLocation: {
        uuid: 'waffle-house-uuid',
        display: 'Waffle House',
      },
    } as Session);
    mockUseValidateLocationUuid.mockReturnValue({
      isLocationValid: true,
      defaultLocation: [{ resource: { name: 'بيت الوافل' } }],
      error: null,
      isLoading: false,
    } as ReturnType<typeof useValidateLocationUuid>);
  });

  it('should display the `Change location` link', async () => {
    render(<ChangeLocationLink />);

    const user = userEvent.setup();
    const changeLocationButton = await screen.findByRole('button', {
      name: /Change/i,
    });

    expect(changeLocationButton).toHaveTextContent('بيت الوافل');

    await user.click(changeLocationButton);

    expect(mockNavigate).toHaveBeenCalledWith({
      to: '${openmrsSpaBase}/login/location?returnToUrl=%2Fopenmrs%2Fspa%2Fhome&update=true',
    });
  });

  it('should retain the session display while the localized location is loading', async () => {
    mockUseValidateLocationUuid.mockReturnValue({
      isLocationValid: undefined,
      defaultLocation: [],
      error: undefined,
      isLoading: true,
    } as ReturnType<typeof useValidateLocationUuid>);

    render(<ChangeLocationLink />);

    expect(
      await screen.findByRole('button', { name: /Change/i }),
    ).toHaveTextContent('Waffle House');
  });
});
