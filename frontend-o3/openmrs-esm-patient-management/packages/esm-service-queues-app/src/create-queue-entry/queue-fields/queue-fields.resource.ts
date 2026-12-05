import { openmrsFetch, restBaseUrl } from '@openmrs/esm-framework';

interface QueueEntryResult {
  uuid?: string;
  queueEntry?: { uuid?: string };
}

interface QueueEntryResponse {
  uuid?: string;
  queueEntry?: { uuid?: string };
  results?: Array<QueueEntryResult>;
}

export const outpatientConsultationQueueUuid = '13b656d3-e141-11ee-bad2-0242ac120002';

export async function generateVisitQueueNumber(
  location: string,
  visitUuid: string,
  queueUuid: string,
  visitQueueNumberAttributeUuid: string,
) {
  const abortController = new AbortController();

  await openmrsFetch(
    `${restBaseUrl}/queue-entry-number?location=${location}&queue=${queueUuid}&visit=${visitUuid}&visitAttributeType=${visitQueueNumberAttributeUuid}`,
    {
      method: 'GET',
      headers: {
        'Content-Type': 'application/json',
      },
      signal: abortController.signal,
    },
  );
}

export async function postQueueEntry(
  visitUuid: string,
  queueUuid: string,
  patientUuid: string,
  priority: string,
  status: string,
  sortWeight: number,
  locationUuid: string,
  visitQueueNumberAttributeUuid: string,
) {
  const abortController = new AbortController();

  const existingQueueEntry = await openmrsFetch<QueueEntryResponse>(
    `${restBaseUrl}/visit-queue-entry?visit=${visitUuid}&queue=${queueUuid}&patient=${patientUuid}&isEnded=false`,
  );
  if (existingQueueEntry.data?.results?.length) {
    return existingQueueEntry;
  }

  await Promise.all([generateVisitQueueNumber(locationUuid, visitUuid, queueUuid, visitQueueNumberAttributeUuid)]);

  return openmrsFetch(`${restBaseUrl}/visit-queue-entry`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    signal: abortController.signal,
    body: {
      visit: { uuid: visitUuid },
      queueEntry: {
        status: {
          uuid: status,
        },
        priority: {
          uuid: priority,
        },
        queue: {
          uuid: queueUuid,
        },
        patient: {
          uuid: patientUuid,
        },
        startedAt: new Date(),
        sortWeight: sortWeight,
      },
    },
  });
}

export function getQueueEntryUuid(response: { data?: QueueEntryResponse }): string {
  const result =
    response.data?.queueEntry ?? response.data?.results?.[0]?.queueEntry ?? response.data?.results?.[0] ?? response.data;
  if (!result?.uuid) {
    throw new Error('The queue entry response did not include its canonical UUID');
  }
  return result.uuid;
}

export function ensureConsultationServiceRequest(queueEntryUuid: string) {
  return openmrsFetch(`${restBaseUrl}/orderexpansion/consultations/ensure`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: { queueEntryUuid },
  });
}
