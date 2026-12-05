import { useMemo } from 'react';
import useSWR from 'swr';
import { type FetchResponse, openmrsFetch, restBaseUrl, useOpenmrsFetchAll } from '@openmrs/esm-framework';

export interface WardLocationOption {
  uuid: string;
  display: string;
}

/** One cell of a ward's bed layout grid, as the admissionLocation resource returns it. */
interface BedLayoutSlot {
  rowNumber: number;
  columnNumber: number;
  bedUuid?: string | null;
}

export interface Ward {
  ward: {
    uuid: string;
    display: string;
    name: string;
    description: string | null;
    parentLocation?: WardLocationOption | null;
  };
  totalBeds: number;
  occupiedBeds: number;
  bedLayouts?: Array<BedLayoutSlot>;
}

export interface WardPayload {
  name: string;
  description: string;
  parentLocationUuid?: string;
}

export interface BedLayoutSize {
  rows: number;
  columns: number;
}

const wardsUrl = `${restBaseUrl}/admissionLocation?v=full`;

/** Every ward (admission location) with its beds, occupancy and bed layout grid. */
export function useWards() {
  const { data, error, isLoading, isValidating, mutate } = useSWR<FetchResponse<{ results: Array<Ward> }>, Error>(
    wardsUrl,
    openmrsFetch,
  );

  return useMemo(
    () => ({
      wards: data?.data?.results ?? [],
      errorLoadingWards: error,
      isLoadingWards: isLoading,
      isValidatingWards: isValidating,
      mutateWards: mutate,
    }),
    [data, error, isLoading, isValidating, mutate],
  );
}

/** Every location, so a ward can be placed under its department or facility. */
export function useParentLocationOptions() {
  const { data, error, isLoading } = useOpenmrsFetchAll<WardLocationOption>(
    `${restBaseUrl}/location?v=custom:(uuid,display)`,
  );
  return { locations: data ?? [], errorLoadingLocations: error, isLoadingLocations: isLoading };
}

/** The grid size currently configured for a ward: the largest row and column that hold a slot. */
export function getBedLayoutSize(ward: Ward): BedLayoutSize {
  return (ward.bedLayouts ?? []).reduce<BedLayoutSize>(
    (size, slot) => ({
      rows: Math.max(size.rows, Number(slot.rowNumber) || 0),
      columns: Math.max(size.columns, Number(slot.columnNumber) || 0),
    }),
    { rows: 0, columns: 0 },
  );
}

/** A location attribute type that every location must carry, such as the Arabic location name. */
export interface RequiredLocationAttributeType {
  uuid: string;
  display: string;
}

export interface WardAttribute {
  uuid: string;
  value: string;
  attributeType: { uuid: string };
  voided?: boolean;
}

/** Location attribute types with a minimum occurrence, which OpenMRS requires on every location it saves. */
export function useRequiredLocationAttributeTypes() {
  const { data, error, isLoading } = useSWR<
    FetchResponse<{ results: Array<RequiredLocationAttributeType & { minOccurs: number; retired: boolean }> }>,
    Error
  >(`${restBaseUrl}/locationattributetype?v=full`, openmrsFetch);
  const attributeTypes = useMemo(
    () => (data?.data?.results ?? []).filter((type) => !type.retired && type.minOccurs > 0),
    [data],
  );
  return { attributeTypes, errorLoadingAttributeTypes: error, isLoadingAttributeTypes: isLoading };
}

/** The ward's current attributes, so an edit changes the existing value instead of adding another. */
export function useWardAttributes(wardUuid: string) {
  const representation = 'custom:(uuid,attributes:(uuid,value,voided,attributeType:(uuid)))';
  const { data, isLoading } = useSWR<FetchResponse<{ attributes: Array<WardAttribute> }>, Error>(
    wardUuid ? `${restBaseUrl}/location/${wardUuid}?v=${representation}` : null,
    openmrsFetch,
  );
  const attributes = useMemo(() => (data?.data?.attributes ?? []).filter((attribute) => !attribute.voided), [data]);
  return { attributes, isLoadingAttributes: isLoading };
}

/** The configured admission location tag; the core location resource accepts tags by UUID only. */
export function useAdmissionLocationTag(admissionLocationTagName: string) {
  const { data, isLoading } = useSWR<FetchResponse<{ results: Array<{ uuid: string; name: string }> }>, Error>(
    admissionLocationTagName
      ? `${restBaseUrl}/locationtag?q=${encodeURIComponent(admissionLocationTagName)}&v=custom:(uuid,name)`
      : null,
    openmrsFetch,
  );
  const tag = (data?.data?.results ?? []).find((result) => result.name === admissionLocationTagName);
  return { admissionLocationTagUuid: tag?.uuid, isLoadingAdmissionLocationTag: isLoading };
}

/**
 * A ward is an OpenMRS Location carrying the admission location tag. It is created through the core
 * location resource, which also saves the attributes every location requires.
 */
export function createWard(
  payload: WardPayload,
  admissionLocationTagUuid: string,
  attributes: Array<{ attributeType: string; value: string }>,
) {
  return openmrsFetch<{ uuid: string }>(`${restBaseUrl}/location`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: {
      name: payload.name,
      description: payload.description,
      ...(payload.parentLocationUuid ? { parentLocation: payload.parentLocationUuid } : {}),
      tags: [admissionLocationTagUuid],
      attributes,
    },
  });
}

export function updateWardDetails(wardUuid: string, payload: WardPayload) {
  return openmrsFetch(`${restBaseUrl}/location/${wardUuid}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: {
      name: payload.name,
      description: payload.description,
      ...(payload.parentLocationUuid ? { parentLocation: payload.parentLocationUuid } : {}),
    },
  });
}

export function saveWardAttribute(
  wardUuid: string,
  attributeTypeUuid: string,
  value: string,
  existing?: WardAttribute,
) {
  return openmrsFetch(`${restBaseUrl}/location/${wardUuid}/attribute${existing ? `/${existing.uuid}` : ''}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: existing ? { value } : { attributeType: attributeTypeUuid, value },
  });
}

/** The bed layout is owned by Bed Management's admission location. */
export function setWardBedLayout(wardUuid: string, bedLayout: { row: number; column: number }) {
  return openmrsFetch(`${restBaseUrl}/admissionLocation/${wardUuid}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: { bedLayout },
  });
}

export function retireWard(wardUuid: string, reason: string) {
  return openmrsFetch(`${restBaseUrl}/admissionLocation/${wardUuid}?reason=${encodeURIComponent(reason)}`, {
    method: 'DELETE',
  });
}
