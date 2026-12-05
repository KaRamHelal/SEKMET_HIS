import { describe, expect, it, vi } from 'vitest';
import { openmrsFetch } from '@openmrs/esm-framework';
import { saveServiceHours, type AppointmentServiceDefinition } from './service-hours.resource';

const mockOpenmrsFetch = vi.mocked(openmrsFetch);

const service: AppointmentServiceDefinition = {
  uuid: 'service-uuid',
  name: 'General Medicine',
  durationMins: 15,
  startTime: '',
  endTime: '',
  color: '#feecae',
  location: { uuid: 'location-uuid' },
  speciality: { uuid: 'speciality-uuid' },
  weeklyAvailability: [
    { uuid: 'kept', dayOfWeek: 'THURSDAY', startTime: '08:00:00', endTime: '17:00:00', providerUuid: null },
    { uuid: 'removed', dayOfWeek: 'SUNDAY', startTime: '08:00:00', endTime: '12:00:00', providerUuid: 'jake' },
    { uuid: 'old', dayOfWeek: 'MONDAY', startTime: '09:00:00', endTime: '10:00:00', voided: true },
  ],
};

describe('saveServiceHours', () => {
  it('posts the whole service with kept rows active and removed or voided rows voided', async () => {
    mockOpenmrsFetch.mockResolvedValue({ data: {} } as never);

    await saveServiceHours(service, '08:00', '', [
      { uuid: 'kept', dayOfWeek: 'THURSDAY', startTime: '09:00', endTime: '14:00', providerUuid: null },
      { dayOfWeek: 'SATURDAY', startTime: '10:00', endTime: '12:00', providerUuid: 'jane' },
    ]);

    const [url, init] = mockOpenmrsFetch.mock.calls[0];
    expect(url).toContain('/appointmentService');
    const body = (init as { body: Record<string, any> }).body;
    expect(body).toMatchObject({
      uuid: 'service-uuid',
      name: 'General Medicine',
      locationUuid: 'location-uuid',
      specialityUuid: 'speciality-uuid',
      color: '#feecae',
      startTime: '08:00:00',
      endTime: null,
    });
    expect(body.weeklyAvailability).toEqual([
      expect.objectContaining({ uuid: 'kept', startTime: '09:00:00', endTime: '14:00:00', voided: false }),
      expect.objectContaining({ dayOfWeek: 'SATURDAY', providerUuid: 'jane', voided: false }),
      expect.objectContaining({ uuid: 'removed', voided: true }),
      expect.objectContaining({ uuid: 'old', voided: true }),
    ]);
  });
});
