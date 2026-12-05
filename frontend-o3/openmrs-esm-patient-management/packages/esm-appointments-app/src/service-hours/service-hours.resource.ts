import useSWR from 'swr';
import { openmrsFetch, restBaseUrl } from '@openmrs/esm-framework';
import { type AppointmentServiceAttribute } from '../types';

export const daysOfWeek = ['SATURDAY', 'SUNDAY', 'MONDAY', 'TUESDAY', 'WEDNESDAY', 'THURSDAY', 'FRIDAY'] as const;
export type DayOfWeek = (typeof daysOfWeek)[number];

export interface WeeklyAvailability {
  uuid?: string;
  dayOfWeek: DayOfWeek;
  startTime: string;
  endTime: string;
  maxAppointmentsLimit?: number | null;
  providerUuid?: string | null;
  effectiveStart?: string | null;
  effectiveEnd?: string | null;
  voided?: boolean;
}

export interface AppointmentServiceDefinition {
  uuid: string;
  name: string;
  description?: string;
  durationMins?: number;
  startTime: string;
  endTime: string;
  maxAppointmentsLimit?: number | null;
  color?: string;
  initialAppointmentStatus?: string;
  location?: { uuid?: string };
  speciality?: { uuid?: string };
  weeklyAvailability?: Array<WeeklyAvailability>;
  attributes?: Array<AppointmentServiceAttribute>;
}

export function useAppointmentServiceDefinition(serviceUuid: string | undefined) {
  const { data, error, isLoading, mutate } = useSWR<{ data: AppointmentServiceDefinition }>(
    serviceUuid ? `${restBaseUrl}/appointmentService?uuid=${serviceUuid}` : null,
    openmrsFetch,
  );
  return { service: data?.data, error, isLoading, mutate };
}

/** The REST owner reads times as HH:mm:ss; an empty value means no limit. */
export const toServerTime = (value: string) => (value ? (value.length === 5 ? `${value}:00` : value) : null);
export const toInputTime = (value?: string | null) => (value ? value.slice(0, 5) : '');

/**
 * Saves service hours and weekly availability through the existing appointment service definition owner.
 * The owner replaces the whole weekly set, so every stored row is posted back: kept rows as they are, removed
 * and previously voided rows as voided.
 */
export function saveServiceHours(
  service: AppointmentServiceDefinition,
  startTime: string,
  endTime: string,
  rows: Array<WeeklyAvailability>,
  abortController?: AbortController,
) {
  const keptUuids = new Set(rows.filter((row) => row.uuid).map((row) => row.uuid));
  const removed = (service.weeklyAvailability ?? [])
    .filter((row) => row.voided || !keptUuids.has(row.uuid))
    .map((row) => ({ ...row, voided: true }));
  return openmrsFetch(`${restBaseUrl}/appointmentService`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    signal: abortController?.signal,
    body: {
      uuid: service.uuid,
      name: service.name,
      description: service.description,
      durationMins: service.durationMins,
      maxAppointmentsLimit: service.maxAppointmentsLimit,
      color: service.color,
      initialAppointmentStatus: service.initialAppointmentStatus,
      locationUuid: service.location?.uuid,
      specialityUuid: service.speciality?.uuid,
      startTime: toServerTime(startTime),
      endTime: toServerTime(endTime),
      weeklyAvailability: [
        ...rows.map((row) => ({
          ...row,
          startTime: toServerTime(row.startTime),
          endTime: toServerTime(row.endTime),
          providerUuid: row.providerUuid || null,
          voided: false,
        })),
        ...removed,
      ],
    },
  });
}
