import useSWR from 'swr';
import { useMemo } from 'react';
import { openmrsFetch, restBaseUrl, toOmrsIsoString, type FetchResponse } from '@openmrs/esm-framework';
import { type Order } from '@openmrs/esm-patient-common-lib';
import {
  ADMINISTERING_CLINICIAN_ROLE_UUID,
  MAR_CONCEPTS,
  MED_ADMIN_ENCOUNTER_TYPE_UUID,
  type MarEncounter,
  type MarOrderSchedule,
  type MarRound,
  type MarStatus,
} from './mar.types';

const customEncounterRepresentation =
  'custom:(uuid,encounterDatetime,voided,voidReason,' +
  'encounterProviders:(uuid,provider:(uuid,display,person:(display)),encounterRole:(uuid,display)),' +
  'obs:(uuid,concept:(uuid,display),value,order:(uuid)))';

export function useMedicationAdministrations(patientUuid: string | undefined) {
  const encounterUrl = useMemo(
    () =>
      patientUuid
        ? `${restBaseUrl}/encounter?patient=${patientUuid}&encounterType=${MED_ADMIN_ENCOUNTER_TYPE_UUID}&v=${customEncounterRepresentation}`
        : null,
    [patientUuid],
  );

  const { data, error, isLoading, isValidating, mutate } = useSWR<
    FetchResponse<{ results: MarEncounter[] }>,
    Error
  >(encounterUrl, openmrsFetch);

  const administrations = useMemo(() => {
    const raw = data?.data?.results ?? [];
    return raw.filter((enc) => !enc.voided);
  }, [data]);

  return {
    administrations,
    error,
    isLoading,
    isValidating,
    mutate,
  };
}

export function getStandardRoundHours(frequencyDisplay?: string): number[] | null {
  if (!frequencyDisplay) return null;
  const cleaned = frequencyDisplay.trim().toLowerCase();

  // Daily patterns first: "once daily" also contains "once".
  if (
    cleaned === 'od' ||
    cleaned === 'daily' ||
    cleaned === 'once daily' ||
    cleaned.includes('once daily') ||
    cleaned.includes('every day')
  ) {
    return [9];
  }
  if (cleaned.includes('stat') || cleaned.includes('once') || cleaned.includes('immediately')) {
    return []; // Special handled as stat
  }
  if (
    cleaned === 'bd' ||
    cleaned === 'bid' ||
    cleaned === 'twice daily' ||
    cleaned.includes('twice daily') ||
    cleaned.includes('twice a day')
  ) {
    return [9, 21];
  }
  if (
    cleaned === 'tds' ||
    cleaned === 'tid' ||
    cleaned === 'three times daily' ||
    cleaned.includes('three times daily') ||
    cleaned.includes('thrice daily')
  ) {
    return [9, 14, 21];
  }
  if (
    cleaned === 'qds' ||
    cleaned === 'qid' ||
    cleaned === 'four times daily' ||
    cleaned.includes('four times daily')
  ) {
    return [6, 12, 18, 24];
  }
  if (cleaned.includes('every 8 hours') || cleaned === 'q8h') {
    return [6, 14, 22];
  }
  if (cleaned.includes('every 12 hours') || cleaned === 'q12h') {
    return [8, 20];
  }
  if (cleaned.includes('every 6 hours') || cleaned === 'q6h') {
    return [0, 6, 12, 18];
  }
  if (cleaned.includes('every 4 hours') || cleaned === 'q4h') {
    return [0, 4, 8, 12, 16, 20];
  }
  if (cleaned.includes('bedtime') || cleaned === 'qhs') {
    return [21];
  }
  if (cleaned.includes('morning') || cleaned === 'qam') {
    return [8];
  }

  return null;
}

export function formatTimeLabel(date: Date): string {
  const hours = String(date.getHours()).padStart(2, '0');
  const minutes = String(date.getMinutes()).padStart(2, '0');
  return `${hours}:${minutes}`;
}

export function calculateOrderRounds(
  order: Order,
  administrations: MarEncounter[],
  referenceDate = new Date(),
  now = new Date(),
): MarOrderSchedule {
  const isPrn = Boolean(order.asNeeded);
  const urgency = (order.urgency ?? '').toUpperCase();
  const freqDisplay = order.frequency?.display || '';
  const isStat = urgency === 'STAT' || freqDisplay.toLowerCase().includes('stat');

  // Filter administrations belonging to this specific order
  const orderAdministrations = administrations.filter((enc) =>
    enc.obs?.some((o) => o.order?.uuid === order.uuid),
  );

  const recentAdministrations: MarRound[] = orderAdministrations.map((enc) => {
    const encDate = new Date(enc.encounterDatetime);
    const statusObs = enc.obs?.find((o) => o.concept?.uuid === MAR_CONCEPTS.status);
    const isCompleted =
      typeof statusObs?.value === 'object'
        ? statusObs.value?.uuid === MAR_CONCEPTS.completed
        : statusObs?.value === MAR_CONCEPTS.completed;

    const doseObs = enc.obs?.find((o) => o.concept?.uuid === MAR_CONCEPTS.doseAdministered);
    const doseUnitObs = enc.obs?.find((o) => o.concept?.uuid === MAR_CONCEPTS.doseUnit);
    const reasonObs = enc.obs?.find((o) => o.concept?.uuid === MAR_CONCEPTS.nonAdminReason);
    const commentObs = enc.obs?.find((o) => o.concept?.uuid === MAR_CONCEPTS.comment);

    const providerObj = enc.encounterProviders?.[0]?.provider;
    const providerName = providerObj?.person?.display || providerObj?.display;

    return {
      timeLabel: formatTimeLabel(encDate),
      scheduledTime: encDate,
      status: isCompleted ? 'COMPLETED' : 'NOT_DONE',
      orderUuid: order.uuid,
      administrationEncounter: enc,
      doseAdministered: typeof doseObs?.value === 'number' ? doseObs.value : undefined,
      doseUnit:
        typeof doseUnitObs?.value === 'object'
          ? doseUnitObs.value?.display
          : typeof doseUnitObs?.value === 'string'
            ? doseUnitObs.value
            : undefined,
      reasonNotDone:
        typeof reasonObs?.value === 'object'
          ? reasonObs.value?.display
          : typeof reasonObs?.value === 'string'
            ? reasonObs.value
            : undefined,
      comment: typeof commentObs?.value === 'string' ? commentObs.value : undefined,
      administeringClinician: providerName,
      administeredTime: enc.encounterDatetime,
    };
  });

  if (isPrn) {
    return {
      order,
      isPrn: true,
      isStat: false,
      isScheduled: false,
      rounds: [],
      recentAdministrations,
      dueCount: 0,
      overdueCount: 0,
    };
  }

  const standardHours = getStandardRoundHours(freqDisplay);
  const isScheduled = isStat || standardHours !== null;

  if (!isScheduled) {
    return {
      order,
      isPrn: false,
      isStat: false,
      isScheduled: false,
      rounds: [],
      recentAdministrations,
      dueCount: 0,
      overdueCount: 0,
    };
  }

  const rounds: MarRound[] = [];
  const orderStartDate = new Date(order.scheduledDate || order.dateActivated);
  const orderStopDate = order.dateStopped
    ? new Date(order.dateStopped)
    : order.autoExpireDate
      ? new Date(order.autoExpireDate)
      : null;

  const targetDay = new Date(referenceDate);
  targetDay.setHours(0, 0, 0, 0);

  const candidateTimes: Date[] = [];

  if (isStat) {
    candidateTimes.push(orderStartDate);
  } else if (standardHours) {
    standardHours.forEach((hour) => {
      const scheduled = new Date(targetDay);
      if (hour === 24) {
        scheduled.setDate(scheduled.getDate() + 1);
        scheduled.setHours(0, 0, 0, 0);
      } else {
        scheduled.setHours(hour, 0, 0, 0);
      }
      candidateTimes.push(scheduled);
    });
  }

  candidateTimes.forEach((scheduledTime) => {
    // Validate order active window:
    // Exclude if scheduledTime < orderStartDate (prior to prescription)
    // or if scheduledTime > orderStopDate (discontinued or expired)
    if (scheduledTime.getTime() < orderStartDate.getTime() - 60 * 60 * 1000) {
      return;
    }
    if (orderStopDate && scheduledTime.getTime() > orderStopDate.getTime()) {
      return;
    }

    // Check if an administration exists within +/- 90 minutes of this round
    const matchedAdmin = recentAdministrations.find((admin) => {
      const diffMs = Math.abs(admin.scheduledTime.getTime() - scheduledTime.getTime());
      return diffMs <= 90 * 60 * 1000;
    });

    let status: MarStatus = 'SCHEDULED';
    if (matchedAdmin) {
      status = matchedAdmin.status;
    } else {
      const diffFromNow = now.getTime() - scheduledTime.getTime();
      if (diffFromNow > 60 * 60 * 1000) {
        // Scheduled time has passed by more than 1 hour without documentation
        status = 'OVERDUE';
      } else if (Math.abs(diffFromNow) <= 60 * 60 * 1000) {
        // Within 1 hour window before/after scheduled time
        status = 'DUE';
      } else {
        status = 'SCHEDULED';
      }
    }

    rounds.push({
      timeLabel: formatTimeLabel(scheduledTime),
      scheduledTime,
      status,
      orderUuid: order.uuid,
      administrationEncounter: matchedAdmin?.administrationEncounter,
      doseAdministered: matchedAdmin?.doseAdministered,
      doseUnit: matchedAdmin?.doseUnit,
      reasonNotDone: matchedAdmin?.reasonNotDone,
      comment: matchedAdmin?.comment,
      administeringClinician: matchedAdmin?.administeringClinician,
      administeredTime: matchedAdmin?.administeredTime,
    });
  });

  const dueCount = rounds.filter((r) => r.status === 'DUE').length;
  const overdueCount = rounds.filter((r) => r.status === 'OVERDUE').length;

  return {
    order,
    isPrn,
    isStat,
    isScheduled: true,
    rounds,
    recentAdministrations,
    dueCount,
    overdueCount,
  };
}

export function calculatePatientMedsDue(
  orders: Order[] | null | undefined,
  administrations: MarEncounter[] | null | undefined,
  now = new Date(),
): { dueCount: number; overdueCount: number; totalCalculableActive: number } {
  if (!orders || !orders.length) {
    return { dueCount: 0, overdueCount: 0, totalCalculableActive: 0 };
  }

  const activeOrders = orders.filter((o) => {
    const isStopped = o.dateStopped && new Date(o.dateStopped) <= now;
    const isExpired = o.autoExpireDate && new Date(o.autoExpireDate) <= now;
    return !isStopped && !isExpired;
  });

  const adminList = administrations || [];

  let dueCount = 0;
  let overdueCount = 0;
  let totalCalculableActive = 0;

  activeOrders.forEach((order) => {
    const schedule = calculateOrderRounds(order, adminList, now, now);
    if (schedule.isScheduled) {
      totalCalculableActive += 1;
      dueCount += schedule.dueCount;
      overdueCount += schedule.overdueCount;
    }
  });

  return { dueCount, overdueCount, totalCalculableActive };
}

export async function administerDose({
  patientUuid,
  order,
  dose,
  doseUnitUuid,
  providerUuid,
  locationUuid,
  encounterDatetime = new Date(),
}: {
  patientUuid: string;
  order: Order;
  dose?: number;
  doseUnitUuid?: string;
  providerUuid?: string;
  locationUuid?: string;
  encounterDatetime?: Date;
}): Promise<MarEncounter> {
  const obs: Array<{ concept: string; value: any; order: string }> = [
    {
      concept: MAR_CONCEPTS.status,
      value: MAR_CONCEPTS.completed,
      order: order.uuid,
    },
  ];

  if (dose != null && !isNaN(dose)) {
    obs.push({
      concept: MAR_CONCEPTS.doseAdministered,
      value: Number(dose),
      order: order.uuid,
    });
  }

  if (doseUnitUuid) {
    obs.push({
      concept: MAR_CONCEPTS.doseUnit,
      value: doseUnitUuid,
      order: order.uuid,
    });
  }

  const payload = {
    patient: patientUuid,
    encounterType: MED_ADMIN_ENCOUNTER_TYPE_UUID,
    encounterDatetime: toOmrsIsoString(encounterDatetime),
    location: locationUuid,
    encounterProviders: providerUuid
      ? [
          {
            provider: providerUuid,
            encounterRole: ADMINISTERING_CLINICIAN_ROLE_UUID,
          },
        ]
      : [],
    obs,
  };

  const response = await openmrsFetch(`${restBaseUrl}/encounter`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: payload,
  });

  return response.data as MarEncounter;
}

export async function recordNotDone({
  patientUuid,
  order,
  reasonUuid,
  comment,
  providerUuid,
  locationUuid,
  encounterDatetime = new Date(),
}: {
  patientUuid: string;
  order: Order;
  reasonUuid: string;
  comment?: string;
  providerUuid?: string;
  locationUuid?: string;
  encounterDatetime?: Date;
}): Promise<MarEncounter> {
  const obs: Array<{ concept: string; value: any; order: string }> = [
    {
      concept: MAR_CONCEPTS.status,
      value: MAR_CONCEPTS.notDone,
      order: order.uuid,
    },
    {
      concept: MAR_CONCEPTS.nonAdminReason,
      value: reasonUuid,
      order: order.uuid,
    },
  ];

  if (comment && comment.trim()) {
    obs.push({
      concept: MAR_CONCEPTS.comment,
      value: comment.trim(),
      order: order.uuid,
    });
  }

  const payload = {
    patient: patientUuid,
    encounterType: MED_ADMIN_ENCOUNTER_TYPE_UUID,
    encounterDatetime: toOmrsIsoString(encounterDatetime),
    location: locationUuid,
    encounterProviders: providerUuid
      ? [
          {
            provider: providerUuid,
            encounterRole: ADMINISTERING_CLINICIAN_ROLE_UUID,
          },
        ]
      : [],
    obs,
  };

  const response = await openmrsFetch(`${restBaseUrl}/encounter`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: payload,
  });

  return response.data as MarEncounter;
}

export async function voidAdministration(
  encounterUuid: string,
  reason: string,
): Promise<void> {
  await openmrsFetch(
    `${restBaseUrl}/encounter/${encounterUuid}?reason=${encodeURIComponent(reason)}`,
    {
      method: 'DELETE',
    },
  );
}
