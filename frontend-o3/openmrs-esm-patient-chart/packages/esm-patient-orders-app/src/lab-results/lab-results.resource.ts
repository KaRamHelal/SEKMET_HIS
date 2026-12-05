import { useMemo } from 'react';
import useSWR from 'swr';
import {
  fhirBaseUrl,
  openmrsFetch,
  restBaseUrl,
  type FetchResponse,
  type OpenmrsResource,
} from '@openmrs/esm-framework';
import { type Order } from '@openmrs/esm-patient-common-lib';
import { type Encounter, type Observation } from '../types/encounter';
import { type OrderDiscontinuationPayload } from '../types/order';

const labEncounterRepresentation =
  'custom:(uuid,encounterDatetime,encounterType:(uuid,display),location:(uuid,name),patient:(uuid,display,person:(uuid,display,gender,age)),encounterProviders:(uuid,provider:(uuid,name)),obs:(uuid,obsDatetime,voided,groupMembers:(uuid,concept:(uuid,name:(uuid,name)),value:(uuid,display,name:(uuid,name),names:(uuid,conceptNameType,name)),interpretation),formFieldNamespace,formFieldPath,order:(uuid,display),concept:(uuid,name:(uuid,name)),value:(uuid,display,name:(uuid,name),names:(uuid,conceptNameType,name)),interpretation))';
const labConceptRepresentation =
  'custom:(uuid,display,name,datatype,set,answers,hiNormal,hiAbsolute,hiCritical,lowNormal,lowAbsolute,lowCritical,units,allowDecimal,' +
  'setMembers:(uuid,display,answers,datatype,hiNormal,hiAbsolute,hiCritical,lowNormal,lowAbsolute,lowCritical,units,allowDecimal,set,setMembers:(uuid)))';
const conceptObsRepresentation = 'custom:(uuid,display,concept:(uuid,display),groupMembers,value)';

type NullableNumber = number | null | undefined;

// The ambient `fhir` namespace is STU3: @types/fhir is pinned at 0.0.31 to match
// upstream openmrs-esm-core, which has no migration planned. STU3 named this field
// `context`; R4 renamed it to `encounter`, and the server this talks to serves R4.
// These two aliases are the deliberate local correction for that, not leftover
// duplication -- see HIS-0022-D-25, which measured the divergence at twelve sites
// out of 233 and decided against a 147-file migration. Revisit only if upstream
// moves off 0.0.31 or an external consumer needs one of the divergent resources.
type FhirR4Observation = Omit<fhir.Observation, 'context'> & {
  encounter?: fhir.Reference;
};

type FhirR4DiagnosticReport = Omit<fhir.DiagnosticReport, 'context' | 'performer'> & {
  encounter?: fhir.Reference;
  performer?: Array<fhir.Reference>;
};

interface DiagnosticReportBundle {
  entry?: Array<{ resource?: FhirR4DiagnosticReport }>;
}

interface ObservationBundle {
  entry?: Array<{ resource?: FhirR4Observation }>;
}

export const imagingOrderTypeUuid = '80a9242f-bf45-4f7d-9654-8b7fd7412532';
export const radiologyResultsConceptUuid = '1392AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA';
export const radiologyAttachmentFilename = 'radiology-image.png';
export const orthancStudyViewerPath = '/stone-webviewer/index.html?study=';

export type ImagingNarrativeResolution =
  | { kind: 'pending' }
  | { kind: 'ambiguous' | 'invalid' }
  | { kind: 'ready'; observation: FhirR4Observation };

type ImagingOrderContext = Pick<Order, 'uuid' | 'patient' | 'concept' | 'encounter'>;

export function resolveImagingNarrative(
  observations: Array<FhirR4Observation>,
  order: ImagingOrderContext,
  patientUuid: string,
): ImagingNarrativeResolution {
  if (!observations.length) return { kind: 'pending' };
  if (observations.length > 1) return { kind: 'ambiguous' };
  const observation = observations[0];
  const basedOn = observation.basedOn ?? [];
  const code = observation.code?.coding?.map((coding) => coding.code).filter(Boolean) ?? [];
  if (
    observation.id !== order.uuid ||
    basedOn.length !== 1 ||
    basedOn[0].reference !== `ServiceRequest/${order.uuid}` ||
    !code.includes(radiologyResultsConceptUuid) ||
    order.patient?.uuid !== patientUuid ||
    observation.subject?.reference !== `Patient/${patientUuid}` ||
    observation.encounter?.reference !== `Encounter/${order.encounter?.uuid}` ||
    !['preliminary', 'final'].includes(observation.status) ||
    !observation.valueString?.trim()
  ) {
    return { kind: 'invalid' };
  }
  return { kind: 'ready', observation };
}

export function useImagingNarrative(order: ImagingOrderContext | undefined, patientUuid: string) {
  const url = order
    ? `${fhirBaseUrl}/Observation?based-on=ServiceRequest/${order.uuid}&code=${radiologyResultsConceptUuid}&_count=2`
    : null;
  const { data, error, isLoading, mutate } = useSWR<FetchResponse<ObservationBundle>, Error>(url, openmrsFetch);
  const observations =
    data?.data?.entry
      ?.map((entry) => entry.resource)
      .filter((observation): observation is FhirR4Observation => observation?.resourceType === 'Observation') ?? [];
  return {
    resolution: order ? resolveImagingNarrative(observations, order, patientUuid) : { kind: 'pending' as const },
    error,
    isLoading,
    mutate,
  };
}

export function imagingReportMatchesOrder(
  report: FhirR4DiagnosticReport,
  order: ImagingOrderContext,
  patientUuid: string,
  attachmentUuid: string,
  expectedStatus?: 'preliminary' | 'final',
  expectedProviderUuid?: string,
) {
  const resultReferences = report.result?.map((result) => result.reference) ?? [];
  const performerReferences = report.performer?.map((performer) => performer.reference) ?? [];
  return Boolean(
    report.id === order.uuid &&
    report.basedOn?.length === 1 &&
    report.basedOn[0].reference === `ServiceRequest/${order.uuid}` &&
    order.patient?.uuid === patientUuid &&
    report.subject?.reference === `Patient/${patientUuid}` &&
    report.encounter?.reference === `Encounter/${order.encounter?.uuid}` &&
    report.code?.coding?.some((coding) => coding.code === order.concept?.uuid) &&
    Boolean(report.issued) &&
    ['preliminary', 'final'].includes(report.status) &&
    (!expectedStatus || report.status === expectedStatus) &&
    performerReferences.length === 1 &&
    Boolean(getExactReferenceUuid(performerReferences[0], 'Practitioner')) &&
    (!expectedProviderUuid || performerReferences[0] === `Practitioner/${expectedProviderUuid}`) &&
    resultReferences.length === 2 &&
    new Set(resultReferences).size === 2 &&
    resultReferences.includes(`Observation/${order.uuid}`) &&
    resultReferences.includes(`Observation/${attachmentUuid}`),
  );
}

type SaveImagingReportInput = {
  order: Order;
  patientUuid: string;
  providerUuid: string;
  attachmentUuid: string;
  narrative: string;
  status: 'preliminary' | 'final';
  existingNarrative?: FhirR4Observation;
  existingReport?: FhirR4DiagnosticReport;
};

async function writeAndReadFhir<T extends { id?: string }>(
  resourceType: 'Observation' | 'DiagnosticReport',
  payload: T,
  exists: boolean,
  matches: (resource: T) => boolean,
) {
  const writeUrl = exists ? `${fhirBaseUrl}/${resourceType}/${payload.id}` : `${fhirBaseUrl}/${resourceType}`;
  let writeError: unknown;
  try {
    await openmrsFetch(writeUrl, {
      method: exists ? 'PUT' : 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: payload,
    });
  } catch (error) {
    writeError = error;
  }
  try {
    const readback = await openmrsFetch<T>(`${fhirBaseUrl}/${resourceType}/${payload.id}`);
    if (matches(readback.data)) return readback.data;
  } catch (readError) {
    if (!writeError) throw readError;
  }
  throw writeError ?? new Error(`${resourceType} readback did not match the exact imaging order`);
}

export async function saveImagingClinicalReport(input: SaveImagingReportInput) {
  const encounterUuid = input.order.encounter?.uuid;
  const conceptUuid = input.order.concept?.uuid;
  if (
    !encounterUuid ||
    !conceptUuid ||
    !input.patientUuid ||
    input.order.patient?.uuid !== input.patientUuid ||
    !input.providerUuid ||
    !input.narrative.trim()
  ) {
    throw new Error('The imaging report requires its exact order, patient, encounter, provider and narrative');
  }
  const observation: FhirR4Observation = {
    resourceType: 'Observation',
    id: input.order.uuid,
    status: input.status,
    code: { coding: [{ code: radiologyResultsConceptUuid }] },
    subject: { reference: `Patient/${input.patientUuid}` },
    encounter: { reference: `Encounter/${encounterUuid}` },
    basedOn: [{ reference: `ServiceRequest/${input.order.uuid}` }],
    valueString: input.narrative.trim(),
  };
  await writeAndReadFhir('Observation', observation, Boolean(input.existingNarrative), (resource) => {
    const resolution = resolveImagingNarrative([resource], input.order, input.patientUuid);
    return (
      resolution.kind === 'ready' &&
      resolution.observation.status === observation.status &&
      resolution.observation.valueString === observation.valueString
    );
  });

  const report: FhirR4DiagnosticReport = {
    resourceType: 'DiagnosticReport',
    id: input.order.uuid,
    status: input.status,
    code: { coding: [{ code: conceptUuid }] },
    subject: { reference: `Patient/${input.patientUuid}` },
    encounter: { reference: `Encounter/${encounterUuid}` },
    basedOn: [{ reference: `ServiceRequest/${input.order.uuid}` }],
    performer: [{ reference: `Practitioner/${input.providerUuid}` }],
    issued: new Date().toISOString(),
    result: [
      { reference: `Observation/${input.order.uuid}` },
      { reference: `Observation/${input.attachmentUuid}` },
    ],
  };
  return writeAndReadFhir(
    'DiagnosticReport',
    report,
    Boolean(input.existingReport),
    (resource) =>
      imagingReportMatchesOrder(
        resource,
        input.order,
        input.patientUuid,
        input.attachmentUuid,
        input.status,
        input.providerUuid,
      ) && Date.parse(resource.issued!) === Date.parse(report.issued!),
  );
}

export type ClinicalResultReportResolution =
  | { kind: 'pending' }
  | { kind: 'ambiguous' }
  | { kind: 'invalid' }
  | {
      kind: 'ready';
      report: FhirR4DiagnosticReport;
      resultEncounterUuid: string;
      resultUuids: Array<string>;
    };

export function resolveClinicalResultReport(
  reports: Array<FhirR4DiagnosticReport>,
): ClinicalResultReportResolution {
  if (!reports.length) {
    return { kind: 'pending' };
  }
  if (reports.length > 1) {
    return { kind: 'ambiguous' };
  }

  const report = reports[0];
  const resultEncounterUuid = getExactReferenceUuid(report.encounter?.reference, 'Encounter');
  if (!resultEncounterUuid || !report.meta?.lastUpdated) {
    return { kind: 'invalid' };
  }

  return {
    kind: 'ready',
    report,
    resultEncounterUuid,
    resultUuids:
      report.result
        ?.map((result) => getExactReferenceUuid(result.reference, 'Observation'))
        .filter((uuid): uuid is string => Boolean(uuid)) ?? [],
  };
}

function getExactReferenceUuid(reference: string | undefined, expectedType: string) {
  const [resourceType, uuid, extra] = reference?.split('/') ?? [];
  return resourceType === expectedType && uuid && !extra ? uuid : undefined;
}

export function useClinicalResultReport(orderUuid: string) {
  const url = orderUuid
    ? `${fhirBaseUrl}/DiagnosticReport?based-on=ServiceRequest/${orderUuid}&_count=2`
    : null;
  const { data, error, isLoading, mutate } = useSWR<FetchResponse<DiagnosticReportBundle>, Error>(url, openmrsFetch);
  const reports =
    data?.data?.entry
      ?.map((entry) => entry.resource)
      .filter((report): report is FhirR4DiagnosticReport => report?.resourceType === 'DiagnosticReport') ?? [];

  return {
    resolution: resolveClinicalResultReport(reports),
    error,
    isLoading,
    mutate,
  };
}

export interface LabOrderConcept {
  uuid: string;
  display: string;
  name?: ConceptName;
  datatype: Datatype;
  set: boolean;
  version: string;
  retired: boolean;
  descriptions: Array<Description>;
  mappings?: Array<Mapping>;
  answers?: Array<OpenmrsResource>;
  setMembers?: Array<LabOrderConcept>;
  hiNormal?: NullableNumber;
  hiAbsolute?: NullableNumber;
  hiCritical?: NullableNumber;
  lowNormal?: NullableNumber;
  lowAbsolute?: NullableNumber;
  lowCritical?: NullableNumber;
  allowDecimal?: boolean | null;
  units?: string;
}

export interface ConceptName {
  display: string;
  uuid: string;
  name: string;
  locale: string;
  localePreferred: boolean;
  conceptNameType: string;
}

export interface Datatype {
  uuid: string;
  display: string;
  name: string;
  description: string;
  hl7Abbreviation: string;
  retired: boolean;
  resourceVersion: string;
}

export interface Description {
  display: string;
  uuid: string;
  description: string;
  locale: string;
  resourceVersion: string;
}

export interface Mapping {
  display: string;
  uuid: string;
  conceptReferenceTerm: OpenmrsResource;
  conceptMapType: OpenmrsResource;
  resourceVersion: string;
}

function getUrlForConcept(conceptUuid: string) {
  return `${restBaseUrl}/concept/${conceptUuid}?v=${labConceptRepresentation}`;
}

/**
 * This function fetches all the different levels of set members for a concept,
 * while fetching 2 levels of set members at one go.
 * @param conceptUuid - The UUID of the concept to fetch.
 * @returns The concept with all its set members and their set members.
 */
async function fetchAllSetMembers(conceptUuid: string): Promise<LabOrderConcept> {
  const conceptResponse = await openmrsFetch<LabOrderConcept>(getUrlForConcept(conceptUuid));
  let concept = conceptResponse.data;
  const secondLevelSetMembers = concept.set
    ? concept.setMembers
        .map((member) => (member.set ? member.setMembers.map((lowerMember) => lowerMember.uuid) : []))
        .flat()
    : [];
  if (secondLevelSetMembers.length > 0) {
    const concepts = await Promise.all(secondLevelSetMembers.map((uuid) => fetchAllSetMembers(uuid)));
    const uuidMap = concepts.reduce(
      (acc, c) => {
        acc[c.uuid] = c;
        return acc;
      },
      {} as Record<string, LabOrderConcept>,
    );
    concept.setMembers = concept.setMembers.map((member) => {
      if (member.set) {
        member.setMembers = member.setMembers.map((lowerMember) => uuidMap[lowerMember.uuid]);
      }
      return member;
    });
  }

  return concept;
}

export function useOrderConceptByUuid(uuid: string) {
  const apiUrl = `${restBaseUrl}/concept/${uuid}?v=${labConceptRepresentation}`;

  const { data, error, isLoading, isValidating, mutate } = useSWR<LabOrderConcept, Error>(uuid, fetchAllSetMembers);
  /**
   * We are fetching 2 levels of set members at one go.
   */

  const results = useMemo(
    () => ({
      concept: data,
      isLoading,
      error,
      isValidating,
      mutate,
    }),
    [data, error, isLoading, isValidating, mutate],
  );

  return results;
}

export function useOrderConceptsByUuids(uuids: Array<string>) {
  const { data, error, isLoading, isValidating, mutate } = useSWR<Array<LabOrderConcept>, Error>(
    uuids.length ? ['concepts', ...uuids] : null,
    () => Promise.all(uuids.map((uuid) => fetchAllSetMembers(uuid))),
  );

  const results = useMemo(
    () => ({
      concepts: data ?? [],
      isLoading,
      error,
      isValidating,
      mutate,
    }),
    [data, error, isLoading, isValidating, mutate],
  );

  return results;
}

export function useLabEncounter(encounterUuid?: string) {
  const apiUrl = encounterUuid ? `${restBaseUrl}/encounter/${encounterUuid}?v=${labEncounterRepresentation}` : null;

  const { data, error, isLoading, isValidating, mutate } = useSWR<FetchResponse<Encounter>, Error>(
    apiUrl,
    openmrsFetch,
  );

  return {
    encounter: data?.data,
    isLoading,
    error: error,
    isValidating,
    mutate,
  };
}

export function useObservation(obsUuid: string) {
  const url = `${restBaseUrl}/obs/${obsUuid}?v=${conceptObsRepresentation}`;

  const { data, error, isLoading, isValidating, mutate } = useSWR<{ data: Observation }, Error>(
    obsUuid ? url : null,
    openmrsFetch,
  );
  return {
    data: data?.data,
    isLoading,
    error,
    isValidating,
    mutate,
  };
}

export function useObservations(obsUuids: Array<string>) {
  const fetchMultipleObservations = async (): Promise<Array<Observation>> => {
    const results = await Promise.all(
      obsUuids.map(async (uuid) => {
        const url = `${restBaseUrl}/obs/${uuid}?v=${conceptObsRepresentation}`;
        const res = await openmrsFetch(url);
        return res.data;
      }),
    );

    return results;
  };

  const { data, error, isLoading, isValidating, mutate } = useSWR<Observation[], Error>(
    obsUuids && obsUuids.length > 0 ? ['observations', ...obsUuids] : null,
    fetchMultipleObservations,
  );

  return {
    data: data ?? [],
    isLoading,
    error,
    isValidating,
    mutate,
  };
}

export function useCompletedLabResults(order: Order) {
  const {
    encounter,
    isLoading: isLoadingEncounter,
    mutate: mutateLabOrders,
    error: encounterError,
  } = useLabEncounter(order.encounter.uuid);
  const {
    data: observation,
    isLoading: isLoadingObs,
    error: isErrorObs,
    mutate: mutateObs,
  } = useObservation(encounter?.obs.find((obs) => obs?.concept?.uuid === order?.concept?.uuid)?.uuid ?? '');

  return {
    isLoading: isLoadingEncounter || isLoadingObs,
    completeLabResult: observation,
    mutate: () => {
      mutateLabOrders();
      mutateObs();
    },
    error: isErrorObs ?? encounterError,
  };
}

export function useCompletedLabResultsArray(order: Order) {
  const {
    encounter,
    isLoading: isLoadingEncounter,
    mutate: mutateLabOrders,
    error: encounterError,
  } = useLabEncounter(order.encounter.uuid);

  const obsUuids = encounter?.obs.filter((o) => o?.order.uuid === order?.uuid).map((o) => o.uuid);

  const { data: observations, isLoading: isLoadingObs, error: errorObs, mutate: mutateObs } = useObservations(obsUuids);

  return {
    isLoading: isLoadingEncounter || isLoadingObs,
    completeLabResults: observations,
    mutate: () => {
      mutateLabOrders();
      mutateObs();
    },
    error: errorObs ?? encounterError,
  };
}

// TODO: the calls to update order and observations for results should be transactional to allow for rollback
export async function updateOrderResult(
  orderUuid: string,
  encounterUuid: string,
  obsPayload: any,
  fulfillerPayload: any,
  orderPayload: OrderDiscontinuationPayload,
  abortController: AbortController,
) {
  const saveEncounter = await openmrsFetch(`${restBaseUrl}/encounter/${encounterUuid}`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    signal: abortController.signal,
    body: obsPayload,
  });

  if (saveEncounter.ok) {
    const updateOrderCall = await openmrsFetch(`${restBaseUrl}/order`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      signal: abortController.signal,
      body: orderPayload,
    });

    if (updateOrderCall.status === 201) {
      const fulfillOrder = await openmrsFetch(`${restBaseUrl}/order/${orderUuid}/fulfillerdetails/`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        signal: abortController.signal,
        body: fulfillerPayload,
      });
      return fulfillOrder;
    }
  }
  throw new Error('Failed to update order');
}

export function createObservationPayload(
  concept: LabOrderConcept,
  order: Order,
  values: Record<string, unknown>,
  status: string,
) {
  if (concept.set && concept.setMembers.length > 0) {
    const groupMembers = concept.setMembers
      .map((member) => createGroupMember(member, order, values, status))
      .filter((member) => member !== null && member.value !== null && member.value !== undefined);

    if (groupMembers.length === 0) {
      return { obs: [] };
    }

    return { obs: [createObservation(order, groupMembers, null, status)] };
  } else {
    const value = getValue(concept, values);
    if (value === null || value === undefined) {
      return { obs: [] };
    }
    return { obs: [createObservation(order, null, value, status)] };
  }
}

export function createCompositeObservationPayload(
  concepts: LabOrderConcept[],
  order: Order,
  values: Record<string, unknown>,
  status: string,
) {
  if (!concepts || concepts.length === 0) return { obs: [] };

  const allObs = concepts.flatMap((concept) => {
    if (concept.set && concept.setMembers.length > 0) {
      const groupMembers = concept.setMembers
        .map((member) => createGroupMember(member, order, values, status))
        .filter((member) => member !== null && member.value !== null && member.value !== undefined);

      if (groupMembers.length === 0) return [];

      return [createObservationByConcept(concept, order, groupMembers, null, status)];
    } else {
      const value = getValue(concept, values);
      if (value === null || value === undefined) return [];
      return [createObservationByConcept(concept, order, null, value, status)];
    }
  });

  return { obs: allObs };
}

export function updateObservation(observationUuid: string, payload: Record<string, any>) {
  return openmrsFetch(`${restBaseUrl}/obs/${observationUuid}`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(payload),
  });
}

function createGroupMember(member: LabOrderConcept, order: Order, values: Record<string, unknown>, status: string) {
  const value = getValue(member, values);
  if (value === null || value === undefined) {
    return null;
  }
  return {
    concept: { uuid: member.uuid },
    value: value,
    status: status,
    order: { uuid: order.uuid },
  };
}

function createObservation(order: Order, groupMembers = null, value = null, status: string) {
  return {
    concept: { uuid: order.concept.uuid },
    status: status,
    order: { uuid: order.uuid },
    ...(groupMembers && groupMembers.length > 0 && { groupMembers }),
    ...(value !== null && value !== undefined && { value }),
  };
}

function createObservationByConcept(
  concept: LabOrderConcept,
  order: Order,
  groupMembers = null,
  value = null,
  status: string,
) {
  return {
    concept: { uuid: concept.uuid },
    status: status,
    order: { uuid: order.uuid },
    ...(groupMembers && groupMembers.length > 0 && { groupMembers }),
    ...(value !== null && value !== undefined && { value }),
  };
}

function getValue(concept: LabOrderConcept, values: Record<string, unknown>) {
  const { datatype, uuid } = concept;
  const value = values[uuid];

  if (value === null || value === undefined) {
    return null;
  }

  // hl7Abbreviation is NM for Numeric and ST for Text
  if (['NM', 'ST'].includes(datatype.hl7Abbreviation)) {
    return value;
  }
  // hl7Abbreviation is CWE for Coded with exceptions datatype
  if (datatype.hl7Abbreviation === 'CWE') {
    return { uuid: value };
  }

  return null;
}

export const isCoded = (concept: LabOrderConcept) => concept.datatype?.display === 'Coded';
export const isNumeric = (concept: LabOrderConcept) => concept.datatype?.display === 'Numeric';
export const isPanel = (concept: LabOrderConcept) => concept.setMembers?.length > 0;
export const isText = (concept: LabOrderConcept) => concept.datatype?.display === 'Text';
