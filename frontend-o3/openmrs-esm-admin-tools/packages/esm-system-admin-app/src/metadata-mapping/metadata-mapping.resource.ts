import useSWR from 'swr';
import { type FetchResponse, openmrsFetch, restBaseUrl, useOpenmrsFetchAll } from '@openmrs/esm-framework';

export interface MetadataSource {
  uuid: string;
  display: string;
  name: string;
  description: string | null;
  retired: boolean;
}

export interface TermMapping {
  uuid: string;
  display: string;
  name: string | null;
  description: string | null;
  code: string;
  metadataSource: { uuid: string; display: string };
  metadataClass: string;
  metadataUuid: string | null;
  retired: boolean;
}

export interface MetadataOption {
  uuid: string;
  display: string;
}

/**
 * The metadata types a mapping can point to. `labelKey` is the translation key shown to staff;
 * `className` is what the Metadata Mapping module stores.
 */
export const metadataClasses: Array<{ className: string; labelKey: string; label: string }> = [
  ['PatientIdentifierType', 'Patient identifier type'],
  ['VisitType', 'Visit type'],
  ['EncounterType', 'Encounter type'],
  ['EncounterRole', 'Encounter role'],
  ['Location', 'Location'],
  ['LocationTag', 'Location tag'],
  ['Concept', 'Concept'],
  ['ConceptSource', 'Concept source'],
  ['PersonAttributeType', 'Person attribute type'],
  ['RelationshipType', 'Relationship type'],
  ['OrderType', 'Order type'],
  ['CareSetting', 'Care setting'],
  ['Program', 'Program'],
  ['Form', 'Form'],
  ['Role', 'Role'],
].map(([simpleName, label]) => ({ className: `org.openmrs.${simpleName}`, labelKey: `class${simpleName}`, label }));

/**
 * The REST resource that lists objects of a metadata class, derived the same way the retired
 * Metadata Mapping admin app derived it: core classes use their lower-case simple name, module
 * classes are namespaced by their module.
 */
export function getResourceForClass(className: string): string {
  const parts = (className ?? '').split('.');
  const simpleName = parts[parts.length - 1]?.toLowerCase() ?? '';
  if (parts.length > 3 && parts[1] === 'openmrs' && parts[2] === 'module') {
    return `${parts[parts.length - 2].toLowerCase()}/${simpleName}`;
  }
  return simpleName;
}

/** A mapping that a core workflow reads, such as the primary identifier used by registration. */
export function isCoreMapping(mapping: Pick<TermMapping, 'code' | 'metadataSource'>): boolean {
  return (
    mapping.code?.startsWith('emr.') || mapping.metadataSource?.display?.toLowerCase() === 'org.openmrs.module.emrapi'
  );
}

export function useMetadataSources(includeRetired = false) {
  const { data, error, isLoading, mutate } = useOpenmrsFetchAll<MetadataSource>(
    `${restBaseUrl}/metadatamapping/source?v=full${includeRetired ? '&includeAll=true' : ''}`,
  );
  return { sources: data ?? [], error, isLoading, mutate };
}

export function useTermMappings(sourceUuid: string, onlyUnmapped: boolean) {
  const params = new URLSearchParams({ v: 'full' });
  if (sourceUuid) {
    params.set('source', sourceUuid);
  }
  if (onlyUnmapped) {
    params.set('mapped', 'false');
  }
  const { data, error, isLoading, mutate } = useOpenmrsFetchAll<TermMapping>(
    `${restBaseUrl}/metadatamapping/termmapping?${params.toString()}`,
  );
  return { mappings: data ?? [], error, isLoading, mutate };
}

/** The name of the object a mapping points to, so staff never have to read a UUID. */
export function useMetadataDisplay(className: string, uuid: string) {
  const resource = getResourceForClass(className);
  const { data, error, isLoading } = useSWR<FetchResponse<MetadataOption>, Error>(
    resource && uuid ? `${restBaseUrl}/${resource}/${uuid}?v=custom:(uuid,display)` : null,
    openmrsFetch,
  );
  return { display: data?.data?.display, error, isLoading };
}

/** Objects of a metadata class matching what the user typed, for choosing a mapping's target. */
export function useMetadataOptions(className: string, searchTerm: string) {
  const resource = getResourceForClass(className);
  const query = searchTerm?.trim();
  const url = resource
    ? `${restBaseUrl}/${resource}?v=custom:(uuid,display)&limit=50${query ? `&q=${encodeURIComponent(query)}` : ''}`
    : null;
  const { data, error, isLoading } = useSWR<FetchResponse<{ results: Array<MetadataOption> }>, Error>(
    url,
    openmrsFetch,
  );
  return { options: data?.data?.results ?? [], error, isLoading };
}

export function saveMetadataSource(source: { name: string; description: string }, uuid?: string) {
  return openmrsFetch<MetadataSource>(`${restBaseUrl}/metadatamapping/source${uuid ? `/${uuid}` : ''}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: source,
  });
}

export function saveTermMapping(
  mapping: {
    code: string;
    name: string;
    metadataSource?: string;
    metadataClass: string;
    metadataUuid: string | null;
  },
  uuid?: string,
) {
  return openmrsFetch<TermMapping>(`${restBaseUrl}/metadatamapping/termmapping${uuid ? `/${uuid}` : ''}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: mapping,
  });
}

export function retireMetadataItem(kind: 'source' | 'termmapping', uuid: string, reason: string) {
  return openmrsFetch(`${restBaseUrl}/metadatamapping/${kind}/${uuid}?reason=${encodeURIComponent(reason)}`, {
    method: 'DELETE',
  });
}
