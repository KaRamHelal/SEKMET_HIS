import { toOmrsIsoString, type Visit } from '@openmrs/esm-framework';
import {
  type OrderBasketItem,
  priorityOptions,
  type OrderUrgency,
  type OrderPost,
  type OrderableConcept,
  careSettingUuid,
  type PostDataPrepFunction,
  serializeServiceFulfillmentSelection,
} from '@openmrs/esm-patient-common-lib';

export type GeneralOrderRestType = 'order' | 'procedureorder' | 'referralorder';

export function getGeneralOrderRestType(javaClassName: string): GeneralOrderRestType {
  switch (javaClassName) {
    case 'org.openmrs.Order':
      return 'order';
    case 'org.openmrs.module.orderexpansion.api.model.ProcedureOrder':
      return 'procedureorder';
    case 'org.openmrs.ReferralOrder':
      return 'referralorder';
    default:
      throw new Error(`Unsupported general order Java class: ${javaClassName}.`);
  }
}

export function createEmptyOrder(
  concept: OrderableConcept,
  visit: Visit,
  orderType: string,
  type: GeneralOrderRestType,
): OrderBasketItem {
  return {
    action: 'NEW',
    urgency: priorityOptions[0].value as OrderUrgency,
    display: concept.display,
    concept,
    visit,
    orderType,
    type,
  };
}

export function ordersEqual(order1: OrderBasketItem, order2: OrderBasketItem) {
  return order1.action === order2.action && order1.concept.uuid === order2.concept.uuid;
}

export const prepOrderPostData: PostDataPrepFunction = (
  order,
  patientUuid,
  encounterUuid,
  orderingProviderUuid,
): OrderPost => {
  if (order.action === 'NEW' || order.action === 'RENEW') {
    return {
      action: 'NEW',
      type: order.type,
      patient: patientUuid,
      careSetting: careSettingUuid,
      orderer: orderingProviderUuid,
      encounter: encounterUuid,
      concept: order.concept.uuid,
      orderType: order.orderType,
      instructions: order.instructions,
      // orderReason: order.orderReason,
      accessionNumber: order.accessionNumber,
      urgency: order.urgency,
      scheduledDate: order.scheduledDate ? toOmrsIsoString(order.scheduledDate) : null,
      attributes: serializeServiceFulfillmentSelection(order.serviceFulfillment),
    };
  } else if (order.action === 'REVISE') {
    return {
      action: 'REVISE',
      type: order.type,
      patient: patientUuid,
      careSetting: careSettingUuid,
      orderer: orderingProviderUuid,
      encounter: encounterUuid,
      concept: order?.concept?.uuid,
      orderType: order.orderType,
      instructions: order.instructions,
      previousOrder: order.previousOrder,
      accessionNumber: order.accessionNumber,
      urgency: order.urgency,
      scheduledDate: order.scheduledDate ? toOmrsIsoString(order.scheduledDate) : null,
      attributes: serializeServiceFulfillmentSelection(order.serviceFulfillment),
    };
  } else if (order.action === 'DISCONTINUE') {
    return {
      action: 'DISCONTINUE',
      type: order.type,
      patient: patientUuid,
      careSetting: careSettingUuid,
      orderer: orderingProviderUuid,
      encounter: encounterUuid,
      concept: order?.concept?.uuid,
      orderType: order.orderType,
      previousOrder: order.previousOrder,
      accessionNumber: order.accessionNumber,
      urgency: order.urgency,
      scheduledDate: order.scheduledDate ? toOmrsIsoString(order.scheduledDate) : null,
      attributes: serializeServiceFulfillmentSelection(order.serviceFulfillment),
    };
  } else {
    throw new Error(`Unknown order action: ${order.action}.`);
  }
};
