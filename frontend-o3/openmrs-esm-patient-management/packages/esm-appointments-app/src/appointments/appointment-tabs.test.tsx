import React from 'react';
import { vi, describe, it, expect, beforeEach } from 'vitest';
import userEvent from '@testing-library/user-event';
import { screen } from '@testing-library/react';
import {
  type FetchResponse,
  getDefaultsFromConfigSchema,
  openmrsFetch,
  useConfig,
} from '@openmrs/esm-framework';
import { renderWithSwr, waitForLoadingToFinish } from 'tools';
import { mockAppointmentsData } from '__mocks__';
import { configSchema, type ConfigObject } from '../config-schema';
import AppointmentTabs from './appointment-tabs.component';

const mockOpenmrsFetch = vi.mocked(openmrsFetch);
const mockUseConfig = vi.mocked(useConfig<ConfigObject>);

describe('AppointmentTabs', () => {
  beforeEach(() => {
    mockUseConfig.mockReturnValue({
      ...getDefaultsFromConfigSchema(configSchema),
      showUnscheduledAppointmentsTab: true,
      showEarlyAppointmentsTab: true,
      appointmentsTableColumns: ['patientName', 'dateTime', 'serviceType', 'provider', 'location', 'actions'],
    });
  });

  it(`renders tabs showing different appointment lists`, async () => {
    const user = userEvent.setup();

    mockOpenmrsFetch.mockImplementation((url) => {
      if (String(url).includes('/appointment/unScheduledAppointment')) {
        return Promise.resolve({ data: [] } as unknown as FetchResponse);
      }
      if (String(url).includes('/appointment/earlyAppointment')) {
        return Promise.resolve({ data: [] } as unknown as FetchResponse);
      }
      return Promise.resolve({ ...mockAppointmentsData } as unknown as FetchResponse);
    });

    renderWithSwr(<AppointmentTabs appointmentServiceTypes={['service-type-uuid']} />);

    await waitForLoadingToFinish();

    const scheduledAppointmentsTab = screen.getByRole('tab', { name: /^scheduled$/i });
    const unscheduledAppointmentsTab = screen.getByRole('tab', { name: /^unscheduled$/i });
    const earlyAppointmentsTab = screen.getByRole('tab', { name: /^early$/i });

    expect(scheduledAppointmentsTab).toBeInTheDocument();
    expect(unscheduledAppointmentsTab).toBeInTheDocument();
    expect(earlyAppointmentsTab).toBeInTheDocument();

    expect(scheduledAppointmentsTab).toHaveAttribute('aria-selected', 'true');
    expect(unscheduledAppointmentsTab).toHaveAttribute('aria-selected', 'false');
    expect(earlyAppointmentsTab).toHaveAttribute('aria-selected', 'false');

    expect(screen.getByRole('table')).toBeInTheDocument();
    const expectedColumnHeaders = ['patientName', 'dateTime', 'serviceType', 'provider', 'location', 'actions'];
    expectedColumnHeaders.forEach((header) => {
      expect(screen.getByRole('columnheader', { name: new RegExp(header, 'i') })).toBeInTheDocument();
    });

    const expectedTableRows = [
      'John Wilson.*30-Aug-2021, 12:35 PM.*Outpatient.*HIV Clinic',
      'Elon Musketeer.*14-Sept-2021, 07:50 AM.*Outpatient.*HIV Clinic',
      'Hopkins Derrick.*14-Sept-2021, 12:50 PM.*Outpatient.*TB Clinic',
      'Amos Strong.*15-Sept-2021, 01:32 PM.*Outpatient.*TB Clinic',
    ];
    expectedTableRows.forEach((row) => {
      expect(screen.getByRole('row', { name: new RegExp(row, 'i') })).toBeInTheDocument();
    });

    await user.click(unscheduledAppointmentsTab);
    expect(scheduledAppointmentsTab).toHaveAttribute('aria-selected', 'false');
    expect(unscheduledAppointmentsTab).toHaveAttribute('aria-selected', 'true');

    await user.click(earlyAppointmentsTab);
    expect(unscheduledAppointmentsTab).toHaveAttribute('aria-selected', 'false');
    expect(earlyAppointmentsTab).toHaveAttribute('aria-selected', 'true');
  });
});
