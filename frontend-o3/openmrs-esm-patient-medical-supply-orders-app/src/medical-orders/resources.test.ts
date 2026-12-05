import { openmrsFetch } from '@openmrs/esm-framework';
import type { Order, OrderableConcept } from '@openmrs/esm-patient-common-lib';
import {
  buildMedicalSupplyOrderItem,
  createMedicalSupplyDispensePayload,
  createEmptyOrder,
  getMedicalSupplyDispensesUrl,
  hasValidMedicalSupplyDispenseLineage,
  maximumMedicalSupplyQuantity,
  ordersEqual,
  prepOrderPostData,
  saveMedicalSupplyDispense,
} from './resources';
import type { MedicalSupplyDispense, MedicalSupplyOrderBasketItem } from './types';

jest.mock('@openmrs/esm-framework', () => ({
  openmrsFetch: jest.fn(),
  restBaseUrl: '/ws/rest/v1',
  toOmrsIsoString: (date: Date) => date.toISOString(),
  useConfig: jest.fn(),
}));

jest.mock('@openmrs/esm-patient-common-lib', () => ({
  careSettingUuid: '6f0c9a92-6f24-11e3-af88-005056821db0',
  priorityOptions: [{ value: 'ROUTINE', label: 'Routine' }],
}));

const concept = { uuid: 'concept-uuid', display: 'Gloves', label: 'Gloves' } as OrderableConcept;
const scheduledDate = new Date('2026-08-22T08:30:00.000Z');
const visit = { uuid: 'visit-uuid' };

const fulfillmentOrder = {
  uuid: 'medical-supply-order-uuid',
  encounter: { uuid: 'encounter-uuid', visit },
  concept: { uuid: 'concept-uuid', display: 'Gloves' },
  quantity: 10,
  quantityUnits: { uuid: 'unit-uuid', display: 'Pair' },
} as Order;

function fulfillmentFact(overrides: Partial<MedicalSupplyDispense> = {}): MedicalSupplyDispense {
  return {
    uuid: 'medical-supply-dispense-uuid',
    revision: 0,
    patient: { uuid: 'patient-uuid' },
    encounter: { uuid: 'encounter-uuid' },
    medicalSupplyOrder: { uuid: 'medical-supply-order-uuid' },
    concept: { uuid: 'concept-uuid', display: 'Gloves' },
    quantity: 3,
    quantityUnits: { uuid: 'unit-uuid', display: 'Pair' },
    dateDispensed: '2026-09-02T11:30:00.000Z',
    status: 'COMPLETED',
    location: { uuid: 'location-uuid', display: 'Main Store' },
    dispenser: { uuid: 'user-uuid', display: 'Storekeeper' },
    ...overrides,
  } as MedicalSupplyDispense;
}

function basketOrder(action: MedicalSupplyOrderBasketItem['action']): MedicalSupplyOrderBasketItem {
  return {
    action,
    concept,
    urgency: 'ROUTINE',
    previousOrder: 'previous-order-uuid',
    instructions: 'Use once',
    accessionNumber: 'ACC-1',
    orderType: 'order-type-uuid',
    scheduledDate,
    quantity: 4,
    quantityUnits: { uuid: 'unit-uuid' },
    display: 'Gloves order',
    visit,
  } as MedicalSupplyOrderBasketItem;
}

describe('medical supply order resources', () => {
  beforeEach(() => {
    jest.clearAllMocks();
  });

  it('creates a routine NEW basket item from an orderable concept', () => {
    expect(createEmptyOrder(concept, visit as never)).toEqual({
      action: 'NEW',
      urgency: 'ROUTINE',
      display: 'Gloves',
      concept,
      visit,
    });
  });

  it('compares basket items by action and concept identity', () => {
    expect(ordersEqual(basketOrder('NEW'), basketOrder('NEW'))).toBe(true);
    expect(ordersEqual(basketOrder('NEW'), basketOrder('REVISE'))).toBe(false);
  });

  it.each(['NEW', 'RENEW'] as const)('serializes %s as a new medical-supply order', (action) => {
    expect(prepOrderPostData(basketOrder(action), 'patient-uuid', 'encounter-uuid', 'provider-uuid')).toEqual({
      action: 'NEW',
      type: 'medicalsupplyorder',
      patient: 'patient-uuid',
      careSetting: '6f0c9a92-6f24-11e3-af88-005056821db0',
      orderer: 'provider-uuid',
      encounter: 'encounter-uuid',
      concept: 'concept-uuid',
      instructions: 'Use once',
      accessionNumber: 'ACC-1',
      urgency: 'ROUTINE',
      orderType: 'order-type-uuid',
      scheduledDate: scheduledDate.toISOString(),
      quantity: 4,
      quantityUnits: 'unit-uuid',
    });
  });

  it('serializes a revision with the previous order and standard care setting', () => {
    expect(prepOrderPostData(basketOrder('REVISE'), 'patient-uuid', null, 'provider-uuid')).toMatchObject({
      action: 'REVISE',
      type: 'medicalsupplyorder',
      patient: 'patient-uuid',
      encounter: null,
      careSetting: '6f0c9a92-6f24-11e3-af88-005056821db0',
      orderer: 'provider-uuid',
      previousOrder: 'previous-order-uuid',
      quantity: 4,
      quantityUnits: 'unit-uuid',
    });
  });

  it('serializes a discontinuation without new-order quantity fields', () => {
    const post = prepOrderPostData(
      basketOrder('DISCONTINUE'),
      'patient-uuid',
      'encounter-uuid',
      'provider-uuid',
    );
    expect(post).toMatchObject({
      action: 'DISCONTINUE',
      type: 'medicalsupplyorder',
      patient: 'patient-uuid',
      previousOrder: 'previous-order-uuid',
    });
    expect(post).not.toHaveProperty('quantity');
    expect(post).not.toHaveProperty('quantityUnits');
  });

  it('fails closed for an unsupported order action', () => {
    expect(() =>
      prepOrderPostData(basketOrder('UNKNOWN' as never), 'patient-uuid', null, 'provider-uuid'),
    ).toThrow(
      'Unknown order action: UNKNOWN.',
    );
  });

  it('converts an existing order into a revision basket item', () => {
    const order = {
      uuid: 'order-uuid',
      display: 'Gloves order',
      orderer: { uuid: 'provider-uuid' },
      careSetting: { uuid: 'care-setting-uuid' },
      instructions: 'Use once',
      urgency: 'ROUTINE',
      accessionNumber: 'ACC-1',
      concept,
      orderNumber: 'ORDER-1',
      orderType: { uuid: 'order-type-uuid' },
      quantity: 4,
      quantityUnits: { uuid: 'unit-uuid' },
      scheduledDate: scheduledDate.toISOString(),
      encounter: { visit },
    } as Order;

    expect(buildMedicalSupplyOrderItem(order, 'REVISE')).toMatchObject({
      action: 'REVISE',
      uuid: 'order-uuid',
      previousOrder: 'order-uuid',
      concept,
      scheduledDate,
    });
  });

  it('builds the one order-scoped clinical fulfillment search', () => {
    const url = new URL(getMedicalSupplyDispensesUrl('medical-supply-order-uuid'), 'http://localhost');

    expect(url.pathname).toBe('/ws/rest/v1/medicalsupplydispense');
    expect([...url.searchParams.keys()]).toEqual(['medicalSupplyOrder', 'v']);
    expect(url.searchParams.get('medicalSupplyOrder')).toBe('medical-supply-order-uuid');
    expect(url.searchParams.get('v')).toContain('uuid,revision,patient:(uuid)');
  });

  it('creates a fulfillment payload from canonical clinical references', () => {
    const dateDispensed = new Date('2026-09-02T11:30:00.000Z');

    expect(
      createMedicalSupplyDispensePayload({
        order: fulfillmentOrder,
        patientUuid: 'patient-uuid',
        locationUuid: 'location-uuid',
        dispenserUuid: 'user-uuid',
        quantity: 3,
        status: 'COMPLETED',
        dateDispensed,
      }),
    ).toEqual({
      patient: 'patient-uuid',
      encounter: 'encounter-uuid',
      medicalSupplyOrder: 'medical-supply-order-uuid',
      concept: 'concept-uuid',
      quantity: 3,
      quantityUnits: 'unit-uuid',
      dateDispensed: dateDispensed.toISOString(),
      status: 'COMPLETED',
      location: 'location-uuid',
      dispenser: 'user-uuid',
    });
  });

  it('posts new fulfillment facts only to the owning OpenMRS resource', () => {
    const payload = createMedicalSupplyDispensePayload({
      order: fulfillmentOrder,
      patientUuid: 'patient-uuid',
      locationUuid: 'location-uuid',
      dispenserUuid: 'user-uuid',
      quantity: 3,
      status: 'COMPLETED',
      dateDispensed: new Date('2026-09-02T11:30:00.000Z'),
    });

    saveMedicalSupplyDispense(payload);

    expect(openmrsFetch).toHaveBeenCalledWith('/ws/rest/v1/medicalsupplydispense', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: payload,
    });
  });

  it('corrects a fulfillment fact without rewriting its clinical lineage', () => {
    saveMedicalSupplyDispense({ quantity: 2, status: 'STOPPED' }, 'medical-supply-dispense-uuid');

    expect(openmrsFetch).toHaveBeenCalledWith(
      '/ws/rest/v1/medicalsupplydispense/medical-supply-dispense-uuid',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: { quantity: 2, status: 'STOPPED' },
      },
    );
  });

  it('caps independent cumulative fulfillment facts against the ordered quantity', () => {
    const first = fulfillmentFact({ uuid: 'dispense-1', quantity: 3 });
    const second = fulfillmentFact({ uuid: 'dispense-2', quantity: 2 });
    const onHold = fulfillmentFact({ uuid: 'dispense-3', quantity: 9, status: 'ON_HOLD' });

    expect(maximumMedicalSupplyQuantity(10, [first, second])).toBe(5);
    expect(maximumMedicalSupplyQuantity(10, [first, second], first.uuid)).toBe(8);
    expect(maximumMedicalSupplyQuantity(10, [first, onHold])).toBe(7);
  });

  it('fails closed for duplicate, mismatched or malformed fulfillment lineage', () => {
    const valid = fulfillmentFact();

    expect(hasValidMedicalSupplyDispenseLineage(fulfillmentOrder, 'patient-uuid', [valid])).toBe(true);
    expect(hasValidMedicalSupplyDispenseLineage(fulfillmentOrder, 'patient-uuid', [valid, valid])).toBe(false);
    expect(
      hasValidMedicalSupplyDispenseLineage(fulfillmentOrder, 'patient-uuid', [
        fulfillmentFact({ patient: { uuid: 'other-patient-uuid' } }),
      ]),
    ).toBe(false);
    expect(
      hasValidMedicalSupplyDispenseLineage(fulfillmentOrder, 'patient-uuid', [
        fulfillmentFact({ quantity: Number.NaN }),
      ]),
    ).toBe(false);
  });
});
