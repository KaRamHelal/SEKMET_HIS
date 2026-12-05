import {
  type OrderBasketItem,
  priorityOptions,
  type OrderUrgency,
  type OrderPost,
  type OrderableConcept,
  type Order,
  type OrderAction,
  careSettingUuid,
  type PostDataPrepFunction,
} from '@openmrs/esm-patient-common-lib';
import {
  medicalSupplyDispenseStatuses,
  type CreateMedicalSupplyDispensePayload,
  type MedicalSupplyDispense,
  type MedicalSupplyDispenseSearchResponse,
  type MedicalSupplyDispenseStatus,
  type MedicalSupplyOrderBasketItem,
  type UpdateMedicalSupplyDispensePayload,
} from './types';
import {
  openmrsFetch,
  type OpenmrsResource,
  restBaseUrl,
  type FetchResponse,
  useConfig,
  toOmrsIsoString,
} from '@openmrs/esm-framework';
import useSWR from 'swr';
import useSWRImmutable from 'swr/immutable';
import { useEffect, useMemo } from 'react';
import { type ConfigObject } from '../config-schema';

export function createEmptyOrder(concept: OrderableConcept, visit: import('@openmrs/esm-framework').Visit): MedicalSupplyOrderBasketItem {
  return {
    action: 'NEW',
    urgency: priorityOptions[0].value as OrderUrgency,
    display: concept.display,
    concept,
    visit,
  };
}

export function ordersEqual(order1: OrderBasketItem, order2: OrderBasketItem) {
  return order1.action === order2.action && order1.concept.uuid === order2.concept.uuid;
}

interface MedicalSupplyOrderPostData extends OrderPost {
  quantity?: number;
  quantityUnits?: string;
}

export const prepOrderPostData: PostDataPrepFunction = (
  basketItem: OrderBasketItem,
  patientUuid: string,
  encounterUuid: string | null,
  orderingProviderUuid: string,
): MedicalSupplyOrderPostData => {
  const order = basketItem as MedicalSupplyOrderBasketItem;
  if (order.action === 'NEW' || order.action === 'RENEW') {
    return {
      action: 'NEW',
      type: 'medicalsupplyorder',
      patient: patientUuid,
      careSetting: careSettingUuid,
      orderer: orderingProviderUuid,
      encounter: encounterUuid,
      concept: order.concept.uuid,
      instructions: order.instructions,
      // orderReason: order.orderReason,
      accessionNumber: order.accessionNumber,
      urgency: order.urgency,
      orderType: order.orderType,
      scheduledDate: order.scheduledDate ? toOmrsIsoString(order.scheduledDate) : null,
      quantity: order.quantity,
      quantityUnits: order.quantityUnits.uuid,
    };
  } else if (order.action === 'REVISE') {
    return {
      action: 'REVISE',
      type: 'medicalsupplyorder',
      patient: patientUuid,
      careSetting: careSettingUuid,
      orderer: orderingProviderUuid,
      encounter: encounterUuid,
      concept: order?.concept?.uuid,
      instructions: order.instructions,
      previousOrder: order.previousOrder,
      accessionNumber: order.accessionNumber,
      urgency: order.urgency,
      orderType: order.orderType,
      scheduledDate: order.scheduledDate ? toOmrsIsoString(order.scheduledDate) : null,
      quantity: order.quantity,
      quantityUnits: order.quantityUnits.uuid,
    };
  } else if (order.action === 'DISCONTINUE') {
    return {
      action: 'DISCONTINUE',
      type: 'medicalsupplyorder',
      patient: patientUuid,
      careSetting: careSettingUuid,
      orderer: orderingProviderUuid,
      encounter: encounterUuid,
      concept: order?.concept?.uuid,
      previousOrder: order.previousOrder,
      accessionNumber: order.accessionNumber,
      urgency: order.urgency,
      orderType: order.orderType,
      scheduledDate: order.scheduledDate ? toOmrsIsoString(order.scheduledDate) : null,
    };
  } else {
    throw new Error(`Unknown order action: ${order.action}.`);
  }
};

export interface Concept extends OpenmrsResource {
  setMembers: Array<Concept>;
  answers: Array<Concept>;
}

export function useQuantityUnits() {
  const config = useConfig<ConfigObject>();
  const { quantityUnits } = config;
  const { data, isLoading, isValidating, error } = useSWRImmutable<FetchResponse<Concept>>(
    quantityUnits.conceptUuid ? `${restBaseUrl}/concept/${quantityUnits.conceptUuid}` : null,
    openmrsFetch,
  );

  useEffect(() => {
    if (error) {
      reportError(error);
    }
  }, [error]);

  const results = useMemo(
    () => ({
      concepts: quantityUnits.map == 'setMembers' ? data?.data.setMembers : data?.data.answers,
      isLoadingQuantityUnits: isLoading,
      errorFetchingQuantityUnits: error,
    }),
    [data, isLoading, error, quantityUnits],
  );
  return results;
}

export function buildMedicalSupplyOrderItem(order: Order, action: OrderAction): MedicalSupplyOrderBasketItem {
  return {
    action: action,
    uuid: order.uuid,
    display: order.display,
    previousOrder: action !== 'NEW' ? order.uuid : null,
    instructions: order.instructions || '',
    urgency: order.urgency,
    accessionNumber: order.accessionNumber || '',
    concept: order.concept,
    orderNumber: order.orderNumber,
    orderType: order.orderType.uuid,
    quantity: order.quantity,
    quantityUnits: order.quantityUnits,
    scheduledDate: order.scheduledDate ? new Date(order.scheduledDate) : null,
    visit: order.encounter.visit,
  };
}

const medicalSupplyDispenseRepresentation =
  'custom:(uuid,revision,patient:(uuid),encounter:(uuid),medicalSupplyOrder:(uuid),concept:(uuid,display),quantity,quantityUnits:(uuid,display),dateDispensed,status,location:(uuid,display),dispenser:(uuid,display))';

export function getMedicalSupplyDispensesUrl(medicalSupplyOrderUuid: string) {
  const params = new URLSearchParams({
    medicalSupplyOrder: medicalSupplyOrderUuid,
    v: medicalSupplyDispenseRepresentation,
  });
  return `${restBaseUrl}/medicalsupplydispense?${params}`;
}

export function useMedicalSupplyDispenses(medicalSupplyOrderUuid: string) {
  const { data, error, isLoading, mutate } = useSWR<FetchResponse<MedicalSupplyDispenseSearchResponse>>(
    medicalSupplyOrderUuid ? getMedicalSupplyDispensesUrl(medicalSupplyOrderUuid) : null,
    openmrsFetch,
  );

  return {
    dispenses: data?.data.results ?? [],
    error,
    isLoading,
    mutate,
  };
}

export function createMedicalSupplyDispensePayload({
  order,
  patientUuid,
  locationUuid,
  dispenserUuid,
  quantity,
  status,
  dateDispensed,
}: {
  order: Order;
  patientUuid: string;
  locationUuid: string;
  dispenserUuid: string;
  quantity: number;
  status: MedicalSupplyDispenseStatus;
  dateDispensed: Date;
}): CreateMedicalSupplyDispensePayload {
  if (
    !patientUuid ||
    !locationUuid ||
    !dispenserUuid ||
    !order.uuid ||
    !order.encounter?.uuid ||
    !order.concept?.uuid ||
    !order.quantityUnits?.uuid
  ) {
    throw new Error('Medical supply fulfillment requires complete clinical context');
  }
  return {
    patient: patientUuid,
    encounter: order.encounter.uuid,
    medicalSupplyOrder: order.uuid,
    concept: order.concept.uuid,
    quantity,
    quantityUnits: order.quantityUnits.uuid,
    dateDispensed: toOmrsIsoString(dateDispensed),
    status,
    location: locationUuid,
    dispenser: dispenserUuid,
  };
}

export function saveMedicalSupplyDispense(
  payload: CreateMedicalSupplyDispensePayload | UpdateMedicalSupplyDispensePayload,
  medicalSupplyDispenseUuid?: string,
) {
  const url = medicalSupplyDispenseUuid
    ? `${restBaseUrl}/medicalsupplydispense/${medicalSupplyDispenseUuid}`
    : `${restBaseUrl}/medicalsupplydispense`;
  return openmrsFetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: payload,
  });
}

export function desiredMedicalSupplyQuantity(dispense: MedicalSupplyDispense) {
  if (!Number.isFinite(dispense.quantity) || dispense.quantity < 0) {
    throw new Error('MedicalSupplyDispense has an invalid quantity');
  }
  return dispense.status === 'COMPLETED' || dispense.status === 'STOPPED' ? dispense.quantity : 0;
}

export function hasValidMedicalSupplyDispenseLineage(
  order: Order,
  patientUuid: string,
  dispenses: Array<MedicalSupplyDispense>,
) {
  if (
    !patientUuid ||
    !order.uuid ||
    !order.encounter?.uuid ||
    !order.concept?.uuid ||
    !order.quantityUnits?.uuid ||
    typeof order.quantity !== 'number' ||
    !Number.isFinite(order.quantity) ||
    order.quantity < 0
  ) {
    return false;
  }

  const uuids = new Set<string>();
  return dispenses.every((dispense) => {
    if (!dispense.uuid || uuids.has(dispense.uuid)) {
      return false;
    }
    uuids.add(dispense.uuid);
    return (
      Number.isInteger(dispense.revision) &&
      dispense.revision >= 0 &&
      Number.isFinite(dispense.quantity) &&
      dispense.quantity >= 0 &&
      medicalSupplyDispenseStatuses.includes(dispense.status) &&
      dispense.patient?.uuid === patientUuid &&
      dispense.encounter?.uuid === order.encounter.uuid &&
      dispense.medicalSupplyOrder?.uuid === order.uuid &&
      dispense.concept?.uuid === order.concept.uuid &&
      dispense.quantityUnits?.uuid === order.quantityUnits.uuid &&
      Boolean(dispense.location?.uuid) &&
      Boolean(dispense.dispenser?.uuid) &&
      Boolean(dispense.dateDispensed) &&
      !Number.isNaN(Date.parse(dispense.dateDispensed))
    );
  });
}

export function maximumMedicalSupplyQuantity(
  orderedQuantity: number | null,
  dispenses: Array<MedicalSupplyDispense>,
  selectedDispenseUuid?: string,
) {
  if (typeof orderedQuantity !== 'number' || !Number.isFinite(orderedQuantity) || orderedQuantity < 0) {
    throw new Error('MedicalSupplyOrder has an invalid quantity');
  }
  const quantityAlreadyOwnedByOtherFacts = dispenses
    .filter((dispense) => dispense.uuid !== selectedDispenseUuid)
    .reduce((total, dispense) => total + desiredMedicalSupplyQuantity(dispense), 0);
  const remaining = orderedQuantity - quantityAlreadyOwnedByOtherFacts;
  if (remaining < 0) {
    throw new Error('MedicalSupplyDispense total exceeds the MedicalSupplyOrder quantity');
  }
  return remaining;
}
