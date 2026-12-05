import useSWR from 'swr';
import { type FetchResponse, openmrsFetch, restBaseUrl } from '@openmrs/esm-framework';

export const SAVED_QUERY_EVALUATOR = 'org.openmrs.module.patientflags.evaluator.SavedQueryFlagEvaluator';
export const SQL_EVALUATOR = 'org.openmrs.module.patientflags.evaluator.SQLFlagEvaluator';
export const GROOVY_EVALUATOR = 'org.openmrs.module.patientflags.evaluator.GroovyFlagEvaluator';
/** SQL and Groovy criteria run code on the server; the backend only lets users with this privilege save them. */
export const SQL_LEVEL_ACCESS = 'SQL Level Access';

export interface FlagPriority {
  uuid: string;
  name: string;
  rank: number;
  style: string | null;
}

export interface FlagTag {
  uuid: string;
  name: string;
}

export interface FlagDefinition {
  uuid: string;
  name: string;
  criteria: string;
  evaluator: string;
  message: string;
  enabled: boolean;
  priority: FlagPriority | null;
  tags: Array<FlagTag>;
}

export interface SavedQuery {
  uuid: string;
  name: string;
  description: string | null;
}

export interface FlaggedPatient {
  uuid: string;
  voided: boolean;
  patient: { uuid: string; display: string };
}

type Results<T> = FetchResponse<{ results: Array<T> }>;

function useList<T>(url: string) {
  const { data, error, isLoading, mutate } = useSWR<Results<T>, Error>(url, openmrsFetch);
  return { items: data?.data?.results ?? [], error, isLoading, mutate };
}

// Patient Flags' default and full representations omit the uuid of priorities and tags, so every
// list asks for the fields it needs explicitly.
const flagRepresentation =
  'custom:(uuid,name,criteria,evaluator,message,enabled,priority:(uuid,name,rank,style),tags:(uuid,name))';

export function useFlagDefinitions() {
  return useList<FlagDefinition>(`${restBaseUrl}/patientflags/flag?v=${flagRepresentation}`);
}

export function useFlagPriorities() {
  return useList<FlagPriority>(`${restBaseUrl}/patientflags/priority?v=custom:(uuid,name,rank,style)`);
}

export function useFlagTags() {
  return useList<FlagTag>(`${restBaseUrl}/patientflags/tag?v=custom:(uuid,name)`);
}

/** Queries saved in the O3 Cohort Builder, which staff use as flag rules. */
export function useSavedQueries() {
  const { items, error, isLoading } = useList<SavedQuery>(`${restBaseUrl}/reportingrest/dataSetDefinition?v=full`);
  return {
    queries: items.map((query) => ({ ...query, name: query.name?.replace('[AdHocDataExport]', '').trim() })),
    error,
    isLoading,
  };
}

export function useFlaggedPatients(flagUuid: string) {
  return useList<FlaggedPatient>(
    flagUuid ? `${restBaseUrl}/patientflags/patientflag?flag=${flagUuid}&v=default` : null,
  );
}

function post<T>(resource: string, body: object, uuid?: string) {
  return openmrsFetch<T>(`${restBaseUrl}/patientflags/${resource}${uuid ? `/${uuid}` : ''}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body,
  });
}

export interface FlagPayload {
  name: string;
  message: string;
  evaluator: string;
  criteria: string;
  enabled: boolean;
  priority: string | null;
  tags: Array<string>;
}

/** Saving a flag also re-evaluates it for every patient (Patient Flags `saveFlag`). */
export function saveFlag(payload: FlagPayload, uuid?: string) {
  return post<FlagDefinition>('flag', payload, uuid);
}

export function reevaluateFlag(flag: FlagDefinition) {
  return saveFlag(
    {
      name: flag.name,
      message: flag.message,
      evaluator: flag.evaluator,
      criteria: flag.criteria,
      enabled: flag.enabled,
      priority: flag.priority?.uuid ?? null,
      tags: flag.tags.map((tag) => tag.uuid),
    },
    flag.uuid,
  );
}

export function savePriority(payload: { name: string; rank: number; style: string }, uuid?: string) {
  return post<FlagPriority>('priority', payload, uuid);
}

/** Tags only group flags in O3; the legacy role and display-point filters are left empty. */
export function saveTag(name: string, uuid?: string) {
  return post<FlagTag>('tag', { name, roles: [], displayPoints: [] }, uuid);
}

export function deleteFlagItem(resource: 'flag' | 'priority' | 'tag', uuid: string) {
  return openmrsFetch(`${restBaseUrl}/patientflags/${resource}/${uuid}?purge=true`, { method: 'DELETE' });
}
