import { beforeEach, describe, expect, it, vi } from 'vitest';
import { openmrsFetch } from '@openmrs/esm-framework';
import {
  arabicServiceNameAttributeTypeUuid,
  locationArabicNameAttributeTypeUuid,
  outpatientClinicLocationUuid,
} from '../constants';
import { serviceDisplayName } from '../hooks/useAppointmentService';
import { type AppointmentService } from '../types';
import { createClinic, retireClinic, saveServiceDetails, servicesAtClinic } from './clinics.resource';

const mockOpenmrsFetch = vi.mocked(openmrsFetch);

const service = (uuid: string, locationUuid?: string) =>
  ({ uuid, name: uuid, location: locationUuid ? { uuid: locationUuid } : undefined }) as unknown as AppointmentService;

describe('clinic services', () => {
  it('lists only the services located at the chosen clinic', () => {
    const services = [service('cardiology', 'clinic-a'), service('dental', 'clinic-b'), service('dialysis')];
    expect(servicesAtClinic(services, 'clinic-a').map(({ uuid }) => uuid)).toEqual(['cardiology']);
    expect(servicesAtClinic(services, undefined)).toHaveLength(3);
  });
});

describe('serviceDisplayName', () => {
  const cardiology = {
    name: 'Cardiology Consultation',
    attributes: [
      { uuid: 'old', attributeTypeUuid: arabicServiceNameAttributeTypeUuid, value: 'قديم', voided: true },
      { uuid: 'current', attributeTypeUuid: arabicServiceNameAttributeTypeUuid, value: 'كشف القلب' },
    ],
  };

  it('uses the active Arabic attribute in Arabic', () => {
    expect(serviceDisplayName(cardiology, 'ar')).toBe('كشف القلب');
  });

  it('keeps the canonical name in English or when no Arabic name exists', () => {
    expect(serviceDisplayName(cardiology, 'en')).toBe('Cardiology Consultation');
    expect(serviceDisplayName({ name: 'Urology Consultation' }, 'ar')).toBe('Urology Consultation');
  });
});

describe('createClinic', () => {
  beforeEach(() => mockOpenmrsFetch.mockReset());

  it('resolves the clinic tags by name and creates a child of the Outpatient Clinic with its Arabic name', async () => {
    mockOpenmrsFetch.mockImplementation((url) => {
      const path = String(url);
      const tag = decodeURIComponent(path.split('q=')[1] ?? '');
      return Promise.resolve(
        (path.includes('/locationtag')
          ? { data: { results: [{ uuid: `${tag}-uuid`, display: tag }] } }
          : { data: { uuid: 'new-clinic' } }) as never,
      );
    });

    await expect(createClinic('Neurology Clinic', 'عيادة المخ والأعصاب')).resolves.toBe('new-clinic');

    const [, request] = mockOpenmrsFetch.mock.calls.find(([url]) => String(url).endsWith('/location'));
    expect(request.body).toEqual({
      name: 'Neurology Clinic',
      description: 'Neurology Clinic',
      parentLocation: outpatientClinicLocationUuid,
      tags: ['Login Location-uuid', 'Queue Location-uuid', 'Appointment Location-uuid'],
      attributes: [{ attributeType: locationArabicNameAttributeTypeUuid, value: 'عيادة المخ والأعصاب' }],
    });
  });

  it('refuses to create a clinic when a clinic tag is missing', async () => {
    mockOpenmrsFetch.mockResolvedValue({ data: { results: [] } } as never);
    await expect(createClinic('Neurology Clinic', 'عيادة المخ والأعصاب')).rejects.toThrow('Location tag not found');
  });
});

describe('retireClinic', () => {
  beforeEach(() => mockOpenmrsFetch.mockReset());

  it("retires the clinic's walk-in queues with the clinic", async () => {
    mockOpenmrsFetch.mockImplementation((url) =>
      Promise.resolve(
        (String(url).includes('/queue?location=clinic-a')
          ? { data: { results: [{ uuid: 'queue-a' }] } }
          : { data: {} }) as never,
      ),
    );

    await retireClinic('clinic-a', 'Clinic closed');

    const deleted = mockOpenmrsFetch.mock.calls
      .filter(([, init]) => init?.method === 'DELETE')
      .map(([url]) => String(url).replace(/^.*\/ws\/rest\/v1/, ''));
    expect(deleted).toEqual(['/queue/queue-a', '/location/clinic-a?reason=Clinic%20closed']);
  });
});

describe('saveServiceDetails', () => {
  beforeEach(() => mockOpenmrsFetch.mockReset());

  it('keeps the schedule and replaces the Arabic name on the same attribute when editing', async () => {
    mockOpenmrsFetch.mockResolvedValue({ data: { uuid: 'service-uuid' } } as never);
    const weeklyAvailability = [{ uuid: 'row', dayOfWeek: 'SUNDAY', startTime: '09:00:00', endTime: '13:00:00' }];

    await saveServiceDetails(
      { name: 'Cardiology Consultation', arabicName: 'كشف القلب', specialityUuid: 'cardiology', durationMins: 20, clinicUuid: 'clinic-a' },
      {
        uuid: 'service-uuid',
        startTime: '09:00:00',
        endTime: '13:00:00',
        weeklyAvailability,
        attributes: [{ uuid: 'arabic', attributeTypeUuid: arabicServiceNameAttributeTypeUuid, value: 'قديم' }],
      },
    );

    const [, request] = mockOpenmrsFetch.mock.calls[0];
    expect(request.body).toMatchObject({
      uuid: 'service-uuid',
      name: 'Cardiology Consultation',
      locationUuid: 'clinic-a',
      specialityUuid: 'cardiology',
      durationMins: 20,
      startTime: '09:00:00',
      endTime: '13:00:00',
      weeklyAvailability,
      attributes: [{ uuid: 'arabic', attributeTypeUuid: arabicServiceNameAttributeTypeUuid, value: 'كشف القلب', voided: false }],
    });
  });

  it('voids the Arabic name when it is cleared', async () => {
    mockOpenmrsFetch.mockResolvedValue({ data: {} } as never);
    await saveServiceDetails(
      { name: 'Cardiology Consultation', arabicName: ' ', specialityUuid: '', durationMins: null, clinicUuid: 'clinic-a' },
      { uuid: 'service-uuid', attributes: [{ uuid: 'arabic', attributeTypeUuid: arabicServiceNameAttributeTypeUuid, value: 'قديم' }] },
    );
    const [, request] = mockOpenmrsFetch.mock.calls[0];
    expect(request.body).toMatchObject({
      attributes: [{ uuid: 'arabic', attributeTypeUuid: arabicServiceNameAttributeTypeUuid, value: 'قديم', voided: true }],
    });
  });
});
