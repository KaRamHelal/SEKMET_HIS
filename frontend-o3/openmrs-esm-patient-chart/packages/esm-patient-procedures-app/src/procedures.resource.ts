import { useState } from 'react';
import useSWR, { useSWRConfig } from 'swr';
import { openmrsFetch, restBaseUrl, useDebounce } from '@openmrs/esm-framework';
import type { Order } from '@openmrs/esm-patient-common-lib';
import type { ConceptSourceType } from './config-schema';
import type { ConceptReference, Procedure, ProcedureApiResponse, ProcedureTypeApiResponse, RawProcedure } from './types';

export type ConceptSource = { uuid: string; sourceType: ConceptSourceType };

const sourceTypeToRestParam: Record<Exclude<ConceptSourceType, 'any'>, string> = {
  'Concept class': 'class',
  'Concept set': 'memberOf',
  'Answer to': 'answerTo',
};

const buildConceptSearchUrl = (query: string, source: ConceptSource): string => {
  const params = new URLSearchParams({ v: 'custom:(uuid,display)' });
  if (query) {
    params.set('name', query);
    params.set('searchType', 'fuzzy');
  }
  if (source.uuid && source.sourceType !== 'any') {
    params.set(sourceTypeToRestParam[source.sourceType], source.uuid);
  }
  return `${restBaseUrl}/concept?${params.toString()}`;
};

export const useProcedureTypes = (enabled = true) => {
  const url = enabled ? `${restBaseUrl}/proceduretype?v=full` : null;
  const { data, isLoading } = useSWR<{ data: ProcedureTypeApiResponse }, Error>(url, openmrsFetch);
  return { procedureTypes: data?.data?.results ?? [], isLoading };
};

export const imagingProcedureTypeUuid = 'b8bd2919-21c2-4f44-b5ea-8b40a124e33f';
export const completedConceptUuid = '1267AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA';

export const useProviders = (enabled = true) => {
  const url = enabled ? `${restBaseUrl}/provider?v=custom:(uuid,display)&limit=1000` : null;
  const { data, error, isLoading } = useSWR<{ data: { results: ConceptReference[] } }, Error>(url, openmrsFetch);
  return { providers: data?.data?.results ?? [], error, isLoading };
};

export function buildImagingProcedurePayload(
  order: Pick<Order, 'uuid' | 'patient' | 'encounter' | 'concept'>,
  values: { bodySite: string; startDateTime: Date; endDateTime: Date; performer: string },
): RawProcedure {
  return {
    patient: order.patient.uuid,
    encounter: order.encounter.uuid,
    requestedOrder: order.uuid,
    procedureCoded: order.concept.uuid,
    procedureType: imagingProcedureTypeUuid,
    bodySite: values.bodySite,
    startDateTime: values.startDateTime.toISOString(),
    endDateTime: values.endDateTime.toISOString(),
    performer: values.performer,
    status: completedConceptUuid,
    estimatedStartDate: null,
  };
}

export function imagingProcedureMatchesOrder(
  procedure: Procedure,
  order: Pick<Order, 'uuid' | 'patient' | 'encounter' | 'concept'>,
) {
  const start = Date.parse(procedure.startDateTime);
  const end = Date.parse(procedure.endDateTime);
  return (
    procedure.uuid === order.uuid &&
    procedure.requestedOrder?.uuid === order.uuid &&
    procedure.patient?.uuid === order.patient?.uuid &&
    procedure.encounter?.uuid === order.encounter?.uuid &&
    procedure.procedureCoded?.uuid === order.concept?.uuid &&
    procedure.procedureType?.uuid === imagingProcedureTypeUuid &&
    procedure.status?.uuid === completedConceptUuid &&
    Boolean(procedure.bodySite?.uuid && procedure.performer?.uuid) &&
    Number.isFinite(start) &&
    Number.isFinite(end) &&
    end >= start &&
    !procedure.estimatedStartDate &&
    !procedure.voided
  );
}

export async function readImagingProcedure(orderUuid: string) {
  const response = await openmrsFetch(`${restBaseUrl}/procedure/${orderUuid}?v=full`);
  return response.data as ProcedureApiResponse['results'][number];
}

export const useConceptSearch = (query: string, source: ConceptSource) => {
  const hasSourceFilter = Boolean(source.uuid) && source.sourceType !== 'any';
  const url = query || hasSourceFilter ? buildConceptSearchUrl(query, source) : null;
  const { data, error, isLoading } = useSWR<{ data: { results: ConceptReference[] } }, Error>(url, openmrsFetch);

  const results = data?.data?.results ?? [];

  // TODO: RESTWS-1035: Currently the API returns duplicated results, remove the following once the bug is fixed
  const uniqueSearchResults = Array.from(new Map(results.map((concept) => [concept.uuid, concept])).values());

  return { searchResults: uniqueSearchResults, isSearching: isLoading, error };
};

export const saveProcedure = async (payload: RawProcedure) => {
  return openmrsFetch(`${restBaseUrl}/procedure`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: payload,
  });
};

export async function saveImagingProcedure(payload: RawProcedure, orderUuid: string) {
  let writeError: unknown;
  try {
    await saveProcedure(payload);
  } catch (error) {
    writeError = error;
  }
  try {
    const readback = await readImagingProcedure(orderUuid);
    if (
      readback.uuid === orderUuid &&
      readback.requestedOrder?.uuid === orderUuid &&
      readback.patient?.uuid === payload.patient &&
      readback.encounter?.uuid === payload.encounter &&
      readback.procedureCoded?.uuid === payload.procedureCoded &&
      readback.procedureType?.uuid === payload.procedureType &&
      readback.bodySite?.uuid === payload.bodySite &&
      readback.performer?.uuid === payload.performer &&
      readback.status?.uuid === payload.status &&
      Date.parse(readback.startDateTime) === Date.parse(payload.startDateTime!) &&
      Date.parse(readback.endDateTime) === Date.parse(payload.endDateTime!) &&
      !readback.estimatedStartDate &&
      !readback.voided
    ) {
      return readback;
    }
  } catch (readError) {
    if (!writeError) throw readError;
  }
  throw writeError ?? new Error('Performed procedure readback did not match the exact imaging order');
}

export const updateProcedure = async (procedureUuid: string, payload: RawProcedure) => {
  return openmrsFetch(`${restBaseUrl}/procedure/${procedureUuid}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: payload,
  });
};

export const useMutatePatientProcedures = (patientUuid: string) => {
  const { mutate } = useSWRConfig();
  return () =>
    mutate((key) => typeof key === 'string' && key.startsWith(`${restBaseUrl}/procedure?patient=${patientUuid}`));
};

export const useProcedures = (patientUuid: string, startIndex = 0, limit = 100) => {
  const url = `${restBaseUrl}/procedure?patient=${patientUuid}&v=full&startIndex=${startIndex}&limit=${limit}&totalCount=true`;
  const { data, error, isLoading, isValidating } = useSWR<{ data: ProcedureApiResponse }, Error>(
    patientUuid ? url : null,
    openmrsFetch,
  );
  return {
    procedures: data ? data.data?.results ?? [] : null,
    totalCount: data?.data?.totalCount ?? 0,
    error,
    isLoading,
    isValidating,
  };
};

export const deleteProcedure = async (procedureId: string) => {
  return await openmrsFetch(`${restBaseUrl}/procedure/${procedureId}`, {
    method: 'DELETE',
  });
};

export const useConceptSearchField = (source: ConceptSource) => {
  const [searchTerm, setSearchTerm] = useState('');
  const debouncedSearchTerm = useDebounce(searchTerm);
  const { searchResults, isSearching, error } = useConceptSearch(debouncedSearchTerm, source);
  const clear = () => setSearchTerm('');
  return { searchTerm, setSearchTerm, searchResults, isSearching, error, clear };
};
