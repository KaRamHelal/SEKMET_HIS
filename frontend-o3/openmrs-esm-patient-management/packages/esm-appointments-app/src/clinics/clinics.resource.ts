import { useMemo } from 'react';
import useSWR from 'swr';
import { fhirBaseUrl, openmrsFetch, restBaseUrl } from '@openmrs/esm-framework';
import {
  arabicServiceNameAttributeTypeUuid,
  clinicLocationTagNames,
  consultationServicesConceptSetUuid,
  locationArabicNameAttributeTypeUuid,
  outpatientClinicLocationUuid,
} from '../constants';
import { type AppointmentService } from '../types';

export interface Clinic {
  uuid: string;
  name: string;
}

interface FhirLocation {
  id: string;
  name: string;
  status?: string;
}

/**
 * The general Outpatient Clinic and its specialty clinics. Names come from FHIR, the one Location reader that returns
 * the Arabic name in an Arabic session (decision 0016).
 */
export function useClinics() {
  const parent = useSWR<{ data: FhirLocation }>(`${fhirBaseUrl}/Location/${outpatientClinicLocationUuid}`, openmrsFetch);
  const children = useSWR<{ data: { entry?: Array<{ resource: FhirLocation }> } }>(
    `${fhirBaseUrl}/Location?partof=${outpatientClinicLocationUuid}&_count=100`,
    openmrsFetch,
  );
  const clinics = useMemo(() => {
    const specialties = (children.data?.data?.entry ?? [])
      .map(({ resource }) => resource)
      .filter((location) => location.status !== 'inactive')
      .map((location) => ({ uuid: location.id, name: location.name }))
      .sort((a, b) => a.name.localeCompare(b.name));
    const general = parent.data?.data ? [{ uuid: parent.data.data.id, name: parent.data.data.name }] : [];
    return [...general, ...specialties];
  }, [parent.data, children.data]);

  return {
    clinics,
    isLoading: parent.isLoading || children.isLoading,
    error: parent.error ?? children.error,
    mutate: () => Promise.all([parent.mutate(), children.mutate()]),
  };
}

/** Services offered at a clinic: those whose native location is the clinic. */
export function servicesAtClinic(services: Array<AppointmentService>, clinicUuid: string | undefined) {
  return clinicUuid ? services.filter((service) => service.location?.uuid === clinicUuid) : services;
}

interface LocationWithAttributes {
  uuid: string;
  name: string;
  attributes: Array<{ uuid: string; attributeType: { uuid: string }; value: string; voided: boolean }>;
}

export function useClinicDetails(clinicUuid: string | undefined) {
  const { data, isLoading, mutate } = useSWR<{ data: LocationWithAttributes }>(
    clinicUuid
      ? `${restBaseUrl}/location/${clinicUuid}?v=custom:(uuid,name,attributes:(uuid,attributeType:(uuid),value,voided))`
      : null,
    openmrsFetch,
  );
  const arabicName = data?.data?.attributes?.find(
    (attribute) => !attribute.voided && attribute.attributeType?.uuid === locationArabicNameAttributeTypeUuid,
  );
  return { clinic: data?.data, arabicName, isLoading, mutate };
}

/** Location tags are addressed by UUID in REST, and their UUIDs differ between databases, so find them by name. */
async function clinicTagUuids() {
  return Promise.all(
    clinicLocationTagNames.map(async (tagName) => {
      const { data } = await openmrsFetch<{ results: Array<{ uuid: string; display: string }> }>(
        `${restBaseUrl}/locationtag?q=${encodeURIComponent(tagName)}`,
      );
      const tag = data.results.find((result) => result.display === tagName);
      if (!tag) {
        throw new Error(`Location tag not found: ${tagName}`);
      }
      return tag.uuid;
    }),
  );
}

/** Creates a bedless clinic under the Outpatient Clinic, with both required names and the clinic tags. */
export async function createClinic(name: string, arabicName: string) {
  const tags = await clinicTagUuids();
  const { data } = await openmrsFetch<{ uuid: string }>(`${restBaseUrl}/location`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: {
      name,
      description: name,
      parentLocation: outpatientClinicLocationUuid,
      tags,
      attributes: [{ attributeType: locationArabicNameAttributeTypeUuid, value: arabicName }],
    },
  });
  return data.uuid;
}

export async function renameClinic(
  clinicUuid: string,
  name: string,
  arabicName: string,
  existingArabicAttributeUuid: string | undefined,
) {
  await openmrsFetch(`${restBaseUrl}/location/${clinicUuid}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: { name },
  });
  await openmrsFetch(
    existingArabicAttributeUuid
      ? `${restBaseUrl}/location/${clinicUuid}/attribute/${existingArabicAttributeUuid}`
      : `${restBaseUrl}/location/${clinicUuid}/attribute`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: existingArabicAttributeUuid
        ? { value: arabicName }
        : { attributeType: locationArabicNameAttributeTypeUuid, value: arabicName },
    },
  );
}

/**
 * Retires the clinic's walk-in queues, then the clinic. Retiring keeps every visit, encounter, appointment and queue
 * entry that references them.
 */
export async function retireClinic(clinicUuid: string, reason: string) {
  const { data } = await openmrsFetch<{ results: Array<{ uuid: string }> }>(
    `${restBaseUrl}/queue?location=${clinicUuid}`,
  );
  await Promise.all(
    data.results.map((queue) => openmrsFetch(`${restBaseUrl}/queue/${queue.uuid}`, { method: 'DELETE' })),
  );
  await openmrsFetch(`${restBaseUrl}/location/${clinicUuid}?reason=${encodeURIComponent(reason)}`, {
    method: 'DELETE',
  });
}

export interface ConsultationService {
  uuid: string;
  display: string;
  englishName: string;
}

interface ConceptName {
  name: string;
  locale: string;
  conceptNameType: string | null;
}

/** The billable consultation services a clinic's walk-in queue may serve. */
export function useConsultationServices() {
  const { data, isLoading } = useSWR<{
    data: { setMembers: Array<{ uuid: string; display: string; names: Array<ConceptName> }> };
  }>(
    `${restBaseUrl}/concept/${consultationServicesConceptSetUuid}?v=custom:(setMembers:(uuid,display,names:(name,locale,conceptNameType)))`,
    openmrsFetch,
  );
  const consultations = useMemo<Array<ConsultationService>>(
    () =>
      (data?.data?.setMembers ?? [])
        .map((member) => ({
          uuid: member.uuid,
          display: member.display,
          englishName:
            member.names.find((name) => name.locale === 'en' && name.conceptNameType === 'FULLY_SPECIFIED')?.name ??
            member.display,
        }))
        .sort((a, b) => a.display.localeCompare(b.display)),
    [data],
  );
  return { consultations, isLoading };
}

/** A walk-in queue at the clinic, named after its consultation service (HIS-0027 D7). */
export function createClinicQueue(clinicUuid: string, consultation: ConsultationService) {
  return openmrsFetch(`${restBaseUrl}/queue`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: {
      name: consultation.englishName,
      description: consultation.englishName,
      service: { uuid: consultation.uuid },
      location: { uuid: clinicUuid },
    },
  });
}

export interface Speciality {
  uuid: string;
  name: string;
}

export function useSpecialities() {
  const { data } = useSWR<{ data: Array<Speciality> }>(`${restBaseUrl}/speciality/all`, openmrsFetch);
  return useMemo(() => [...(data?.data ?? [])].sort((a, b) => a.name.localeCompare(b.name)), [data]);
}

export interface ServiceDetails {
  name: string;
  arabicName: string;
  specialityUuid: string;
  durationMins: number | null;
  clinicUuid: string;
}

/**
 * Creates or edits a service's own fields through the appointment service definition owner. Hours and weekly rows stay
 * with the schedule editor, so an edit posts the service's current times and weekly rows back unchanged.
 */
export function saveServiceDetails(details: ServiceDetails, existing?: AppointmentServiceForEdit) {
  const arabicAttribute = existing?.attributes?.find(
    (attribute) => attribute.attributeTypeUuid === arabicServiceNameAttributeTypeUuid && !attribute.voided,
  );
  const arabicName = details.arabicName.trim();
  const attributes = arabicAttribute
    ? [
        {
          uuid: arabicAttribute.uuid,
          attributeTypeUuid: arabicServiceNameAttributeTypeUuid,
          value: arabicName || String(arabicAttribute.value),
          voided: !arabicName,
        },
      ]
    : arabicName
      ? [{ attributeTypeUuid: arabicServiceNameAttributeTypeUuid, value: arabicName }]
      : [];
  return openmrsFetch<AppointmentService>(`${restBaseUrl}/appointmentService`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: {
      ...(existing
        ? {
            uuid: existing.uuid,
            description: existing.description,
            maxAppointmentsLimit: existing.maxAppointmentsLimit,
            color: existing.color,
            initialAppointmentStatus: existing.initialAppointmentStatus,
            startTime: existing.startTime,
            endTime: existing.endTime,
            weeklyAvailability: existing.weeklyAvailability,
          }
        : {}),
      name: details.name.trim(),
      durationMins: details.durationMins,
      specialityUuid: details.specialityUuid || null,
      locationUuid: details.clinicUuid,
      attributes,
    },
  });
}

export interface AppointmentServiceForEdit {
  uuid: string;
  description?: string;
  maxAppointmentsLimit?: number | null;
  color?: string;
  initialAppointmentStatus?: string;
  startTime?: string;
  endTime?: string;
  weeklyAvailability?: Array<unknown>;
  attributes?: AppointmentService['attributes'];
}
