import { useCallback, useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import { openmrsFetch, restBaseUrl } from '@openmrs/esm-framework';
import useSWR from 'swr';
import { arabicServiceNameAttributeTypeUuid } from '../constants';
import { type AppointmentService } from '../types';

export function useAppointmentServices() {
  const { data, error, isLoading, mutate } = useSWR<{ data: Array<AppointmentService> }>(
    `${restBaseUrl}/appointmentService/all/default`,
    openmrsFetch,
  );
  const sortedServices = useMemo(
    () => (data?.data ? [...data.data].sort((a, b) => a.name.localeCompare(b.name)) : []),
    [data?.data],
  );
  return { serviceTypes: sortedServices, isLoading, error, mutate };
}

/** The service's Arabic name from its native attribute when the language is Arabic, otherwise its canonical name. */
export function serviceDisplayName(service: Pick<AppointmentService, 'name' | 'attributes'> | undefined, language: string) {
  if (!service) {
    return '';
  }
  if (language?.startsWith('ar')) {
    const arabic = service.attributes?.find(
      (attribute) => attribute.attributeTypeUuid === arabicServiceNameAttributeTypeUuid && !attribute.voided,
    )?.value;
    if (typeof arabic === 'string' && arabic.trim()) {
      return arabic;
    }
  }
  return service.name ?? '';
}

export function useServiceDisplayName() {
  const { i18n } = useTranslation();
  return useCallback(
    (service: Pick<AppointmentService, 'name' | 'attributes'> | undefined) => serviceDisplayName(service, i18n.language),
    [i18n.language],
  );
}
