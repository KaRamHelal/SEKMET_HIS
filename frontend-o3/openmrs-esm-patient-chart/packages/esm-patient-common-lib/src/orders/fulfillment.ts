import { useMemo } from 'react';
import useSWR from 'swr';
import useSWRImmutable from 'swr/immutable';
import { type FetchResponse, openmrsFetch, restBaseUrl } from '@openmrs/esm-framework';

export const fulfillmentAttributeTypeUuids = {
  policy: '7c3a3235-1588-413b-90dc-ff31ea97c7c3',
  fulfillmentDestination: '9e949566-a448-40c2-a7eb-e10378abb074',
  operatingOrganization: 'c8822d27-7482-49e6-8b64-a773886d08fa',
  serviceLocation: '75734900-5d9e-4a29-90ec-b3752bc01bf5',
  billingResponsibility: '9bfe1876-5abf-4d32-9f9e-3999ec777fbc',
  specimenCollectionLocation: '64a4a9c3-88ec-4582-80d4-56729d05e6cd',
} as const;

export type FulfillmentPolicy = 'internal' | 'external' | 'internal,external';
export type FulfillmentDestination = 'internal' | 'external';
export type BillingResponsibility = 'hospital' | 'patient-pays-provider';

export interface ServiceFulfillmentSelection {
  fulfillmentDestination?: FulfillmentDestination;
  operatingOrganization?: string;
  serviceLocation?: string;
  billingResponsibility?: BillingResponsibility;
  specimenCollectionLocation?: string;
}

export interface NativeOrderAttributePost {
  attributeType: string;
  value: string;
}

export interface NativeOrderAttribute {
  uuid?: string;
  attributeType: { uuid: string; display?: string };
  value: string | { uuid?: string };
}

interface NativeConceptAttribute {
  attributeType: { uuid: string };
  value: string;
}

interface FulfillmentConcept {
  attributes?: Array<NativeConceptAttribute>;
}

export const clinicalResultAcknowledgementUuids = {
  encounterType: 'b7571b40-4f7b-5226-bfb2-e3008b2f29d9',
  concept: '8cde306c-9df3-5a90-85f2-e2d03d5d2565',
  clinicianRole: '240b26f9-dd88-4172-823d-4a8bfeb7841f',
} as const;

interface ClinicalResultAcknowledgementObservation {
  uuid: string;
  voided?: boolean;
  value: unknown;
  concept?: { uuid: string };
  order?: { uuid: string };
}

export interface ClinicalResultAcknowledgementEncounter {
  uuid: string;
  encounterDatetime: string;
  obs?: Array<ClinicalResultAcknowledgementObservation>;
}

interface ClinicalResultAcknowledgementSearchResponse {
  results: Array<ClinicalResultAcknowledgementEncounter>;
}

export interface ClinicalResultAcknowledgementState {
  acknowledgedAt?: string;
  isAcknowledged: boolean;
  isStale: boolean;
}

interface CreateClinicalResultAcknowledgementParams {
  patientUuid: string;
  orderUuid: string;
  providerUuid?: string;
  locationUuid?: string;
  encounterDatetime?: string;
}

const clinicalResultAcknowledgementRepresentation =
  'custom:(uuid,encounterDatetime,obs:(uuid,voided,value,concept:(uuid),order:(uuid)))';

export interface ErpSupplier {
  id: number;
  name: string;
  ref?: string | false;
}

export interface ServiceLocation {
  uuid: string;
  display: string;
  name?: string;
}

const canonicalSelectionFields = [
  'fulfillmentDestination',
  'operatingOrganization',
  'serviceLocation',
  'billingResponsibility',
  'specimenCollectionLocation',
] as const;

const uuidToSelectionField = new Map<string, (typeof canonicalSelectionFields)[number]>(
  canonicalSelectionFields.map((field) => [fulfillmentAttributeTypeUuids[field], field] as const),
);

export function serializeServiceFulfillmentSelection(
  selection?: ServiceFulfillmentSelection,
): Array<NativeOrderAttributePost> {
  if (!selection) {
    return [];
  }

  return canonicalSelectionFields.flatMap((field) => {
    const value = selection[field];
    return value ? [{ attributeType: fulfillmentAttributeTypeUuids[field], value }] : [];
  });
}

export function parseServiceFulfillmentSelection(
  attributes?: Array<NativeOrderAttribute>,
): ServiceFulfillmentSelection | undefined {
  if (!attributes?.length) {
    return undefined;
  }

  const selection: ServiceFulfillmentSelection = {};
  const seen = new Set<string>();
  for (const attribute of attributes) {
    const field = uuidToSelectionField.get(attribute?.attributeType?.uuid);
    if (!field) {
      continue;
    }
    if (seen.has(field)) {
      return undefined;
    }
    seen.add(field);
    const value =
      typeof attribute.value === 'object' && attribute.value !== null ? attribute.value.uuid : attribute.value;
    if (typeof value === 'string') {
      switch (field) {
        case 'fulfillmentDestination':
          selection.fulfillmentDestination = value as FulfillmentDestination;
          break;
        case 'billingResponsibility':
          selection.billingResponsibility = value as BillingResponsibility;
          break;
        default:
          selection[field] = value;
      }
    }
  }

  return seen.size ? selection : undefined;
}

export function parseFulfillmentPolicy(value?: string): FulfillmentPolicy | undefined {
  return value === 'internal' || value === 'external' || value === 'internal,external' ? value : undefined;
}

export function validateServiceFulfillmentSelection(
  policy?: FulfillmentPolicy | string,
  selection?: ServiceFulfillmentSelection,
): Array<keyof ServiceFulfillmentSelection> {
  const errors = new Set<keyof ServiceFulfillmentSelection>();
  const admittedPolicy = parseFulfillmentPolicy(policy);
  const destination = selection?.fulfillmentDestination;
  const location = selection?.serviceLocation;
  const billing = selection?.billingResponsibility;
  const organization = selection?.operatingOrganization;

  if (!admittedPolicy || !destination || !admittedPolicy.split(',').includes(destination)) {
    errors.add('fulfillmentDestination');
  }
  if (!location || !isCanonicalServiceLocation(location)) {
    errors.add('serviceLocation');
  }
  if (!billing) {
    errors.add('billingResponsibility');
  }
  if (organization && !/^[1-9][0-9]*$/.test(organization)) {
    errors.add('operatingOrganization');
  }

  if (destination === 'internal') {
    if (!location?.startsWith('on-site:')) {
      errors.add('serviceLocation');
    }
    if (billing !== 'hospital') {
      errors.add('billingResponsibility');
    }
    if (organization) {
      errors.add('operatingOrganization');
    }
  } else if (destination === 'external') {
    if (billing === 'hospital' && !organization) {
      errors.add('operatingOrganization');
    }
    if (billing === 'patient-pays-provider') {
      if (!location?.startsWith('off-site:')) {
        errors.add('serviceLocation');
      }
      if (selection?.specimenCollectionLocation) {
        errors.add('specimenCollectionLocation');
      }
    }
  }

  return [...errors];
}

function isCanonicalServiceLocation(value: string) {
  if (value.startsWith('on-site:')) {
    return /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(value.slice(8));
  }
  if (value.startsWith('off-site:')) {
    const description = value.slice(9);
    return Boolean(description) && description.trim() === description;
  }
  return false;
}

export function getClinicalResultAcknowledgementState(
  encounters: Array<ClinicalResultAcknowledgementEncounter>,
  orderUuid: string,
  sourceVersion?: string,
): ClinicalResultAcknowledgementState {
  const acknowledgedAt = encounters
    .filter((encounter) =>
      encounter.obs?.some(
        (obs) =>
          !obs.voided &&
          obs.value === true &&
          obs.concept?.uuid === clinicalResultAcknowledgementUuids.concept &&
          obs.order?.uuid === orderUuid,
      ),
    )
    .map((encounter) => encounter.encounterDatetime)
    .filter((dateTime) => !Number.isNaN(Date.parse(dateTime)))
    .sort((left, right) => Date.parse(right) - Date.parse(left))[0];

  const hasAcknowledgement = Boolean(acknowledgedAt);
  const isStale = Boolean(
    acknowledgedAt && sourceVersion && Date.parse(sourceVersion) > Date.parse(acknowledgedAt),
  );
  return {
    ...(acknowledgedAt ? { acknowledgedAt } : {}),
    isAcknowledged: hasAcknowledgement && !isStale,
    isStale,
  };
}

export function useClinicalResultAcknowledgement(patientUuid: string, orderUuid: string, sourceVersion?: string) {
  const url =
    patientUuid && orderUuid
      ? `${restBaseUrl}/encounter?patient=${patientUuid}&encounterType=${clinicalResultAcknowledgementUuids.encounterType}&order=desc&v=${clinicalResultAcknowledgementRepresentation}`
      : null;
  const { data, error, isLoading, mutate } = useSWR<
    FetchResponse<ClinicalResultAcknowledgementSearchResponse>,
    Error
  >(url, openmrsFetch);

  return {
    ...getClinicalResultAcknowledgementState(data?.data?.results ?? [], orderUuid, sourceVersion),
    error,
    isLoading,
    mutate,
  };
}

export function createClinicalResultAcknowledgement({
  patientUuid,
  orderUuid,
  providerUuid,
  locationUuid,
  encounterDatetime = new Date().toISOString(),
}: CreateClinicalResultAcknowledgementParams) {
  if (!providerUuid || !locationUuid) {
    return Promise.reject(new Error('A current provider and location are required to acknowledge a clinical result'));
  }

  return openmrsFetch(`${restBaseUrl}/encounter`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: {
      patient: patientUuid,
      encounterType: clinicalResultAcknowledgementUuids.encounterType,
      encounterDatetime,
      location: locationUuid,
      encounterProviders: [
        {
          encounterRole: clinicalResultAcknowledgementUuids.clinicianRole,
          provider: providerUuid,
        },
      ],
      obs: [
        {
          concept: clinicalResultAcknowledgementUuids.concept,
          order: orderUuid,
          value: true,
        },
      ],
    },
  });
}

export function useServiceFulfillmentPolicy(conceptUuid?: string) {
  const url = conceptUuid
    ? `${restBaseUrl}/concept/${conceptUuid}?v=custom:(uuid,attributes:(attributeType:(uuid),value))`
    : null;
  const { data, error, isLoading } = useSWRImmutable<FetchResponse<FulfillmentConcept>, Error>(url, openmrsFetch);

  return useMemo(() => {
    const policyAttributes =
      data?.data?.attributes?.filter(
        (attribute) => attribute.attributeType?.uuid === fulfillmentAttributeTypeUuids.policy,
      ) ?? [];
    const policy = policyAttributes.length === 1 ? parseFulfillmentPolicy(policyAttributes[0].value) : undefined;
    return {
      policy,
      isLoading,
      error: error ?? (!isLoading && data && !policy ? new Error('Service has no canonical fulfillment policy') : null),
    };
  }, [data, error, isLoading]);
}

export function useErpSuppliers(query: string, enabled = true) {
  const url = enabled
    ? `${restBaseUrl}/erp/partner?q=${encodeURIComponent(query.trim())}&limit=20`
    : null;
  const { data, error, isLoading } = useSWR<FetchResponse<Array<ErpSupplier>>, Error>(url, openmrsFetch);
  return { suppliers: data?.data ?? [], error, isLoading };
}

// Location tag of the departments that fulfil orders (HIS-0020 D237); rooms, beds and stations lack it
const SERVICE_LOCATION_TAG = 'Service Location';

export function useServiceLocations(query: string, enabled = true) {
  const trimmedQuery = query.trim();
  const url = enabled
    ? `${restBaseUrl}/location?tag=${encodeURIComponent(SERVICE_LOCATION_TAG)}&${
        trimmedQuery ? `q=${encodeURIComponent(trimmedQuery)}&` : ''
      }limit=50&v=custom:(uuid,display,name)`
    : null;
  const { data, error, isLoading } = useSWR<FetchResponse<{ results: Array<ServiceLocation> }>, Error>(url, openmrsFetch);
  return { locations: data?.data?.results ?? [], error, isLoading };
}
