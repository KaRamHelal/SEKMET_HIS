import type { Order } from '@openmrs/esm-patient-common-lib';
import { describe, it, expect } from 'vitest';
import { buildGeneralOrder, buildLabOrder, buildMedicationOrder } from './index';
import {
  createEmptyOrder,
  getGeneralOrderRestType,
  prepOrderPostData,
} from '../order-basket/general-order-type/resources';

const medicationOrder = {
  uuid: 'order-uuid',
  action: 'NEW',
  asNeeded: false,
  asNeededCondition: null,
  autoExpireDate: null,
  careSetting: { uuid: 'care-setting-uuid', display: 'Outpatient' },
  commentToFulfiller: '',
  concept: { uuid: 'concept-uuid', display: 'Aspirin' },
  dateActivated: '2026-03-15T08:00:00.000+0000',
  dateStopped: null,
  dispenseAsWritten: false,
  dose: 1,
  doseUnits: { uuid: 'unit-uuid', display: 'tablet' },
  dosingInstructions: 'Take with food',
  dosingType: 'org.openmrs.SimpleDosingInstructions',
  drug: {
    uuid: 'drug-uuid',
    display: 'Aspirin 81 mg',
    strength: '81 mg',
    concept: { uuid: 'concept-uuid', display: 'Aspirin' },
    dosageForm: { uuid: 'dosage-form-uuid', display: 'Tablet' },
  },
  duration: 10,
  durationUnits: { uuid: 'duration-unit-uuid', display: 'Days' },
  encounter: { uuid: 'encounter-uuid', visit: { uuid: 'visit-uuid' } },
  frequency: { uuid: 'frequency-uuid', display: 'Once daily' },
  instructions: null,
  numRefills: 1,
  orderNumber: 'ORD-1',
  orderReason: null,
  orderReasonNonCoded: 'Pain',
  orderType: {
    conceptClasses: [],
    description: '',
    display: 'Drug order',
    name: 'Drug order',
    parent: null,
    retired: false,
    uuid: 'order-type-uuid',
  },
  orderer: {
    display: 'Provider',
    person: { display: 'Provider' },
    uuid: 'provider-uuid',
  },
  patient: { uuid: 'patient-uuid', display: 'Patient' },
  previousOrder: null,
  quantity: 10,
  quantityUnits: { uuid: 'quantity-unit-uuid', display: 'tablet' },
  route: { uuid: 'route-uuid', display: 'Oral' },
  scheduleDate: null,
  urgency: 'ROUTINE',
  accessionNumber: '',
  scheduledDate: '',
  display: 'Aspirin 81 mg',
  auditInfo: {
    creator: { uuid: 'creator-uuid', display: 'Creator' },
    dateCreated: '2026-03-15T08:00:00.000+0000',
    changedBy: '',
    dateChanged: '',
  },
  fulfillerStatus: 'RECEIVED',
  fulfillerComment: '',
  specimenSource: '',
  laterality: '',
  clinicalHistory: '',
  numberOfRepeats: '',
  type: 'drugorder',
} as unknown as Order;

describe('buildMedicationOrder', () => {
  it('defaults RENEW basket items to now instead of the previous activation date', () => {
    const before = Date.now();
    const result = buildMedicationOrder(medicationOrder, 'RENEW');
    const after = Date.now();

    expect(result.scheduledDate).toBeInstanceOf(Date);
    expect((result.scheduledDate as Date).getTime()).toBeGreaterThanOrEqual(before);
    expect((result.scheduledDate as Date).getTime()).toBeLessThanOrEqual(after);
    expect(result.scheduledDate).not.toBe(medicationOrder.dateActivated);
  });

  it('defaults REVISE basket items to now instead of the previous activation or scheduled date', () => {
    const before = Date.now();
    const scheduledDate = '2026-05-01T00:00:00.000+0000';
    const result = buildMedicationOrder({ ...medicationOrder, scheduledDate } as Order, 'REVISE');
    const after = Date.now();

    expect(result.scheduledDate).toBeInstanceOf(Date);
    expect((result.scheduledDate as Date).getTime()).toBeGreaterThanOrEqual(before);
    expect((result.scheduledDate as Date).getTime()).toBeLessThanOrEqual(after);
    expect(result.scheduledDate).not.toBe(scheduledDate);
    expect(result.scheduledDate).not.toBe(medicationOrder.dateActivated);
  });

  it.each(['RENEW', 'REVISE'] as const)(
    'preserves the future scheduled date when building a %s basket item for an upcoming order',
    (action) => {
      const scheduledDate = new Date(Date.now() + 24 * 60 * 60 * 1000);
      const result = buildMedicationOrder(
        {
          ...medicationOrder,
          urgency: 'ON_SCHEDULED_DATE',
          scheduledDate: scheduledDate.toISOString(),
        } as Order,
        action,
      );

      expect(result.scheduledDate).toEqual(scheduledDate);
    },
  );

  it.each(['RENEW', 'REVISE'] as const)(
    'defaults %s basket items to now when a future scheduled date is not marked ON_SCHEDULED_DATE',
    (action) => {
      const before = Date.now();
      const scheduledDate = new Date(Date.now() + 24 * 60 * 60 * 1000).toISOString();
      const result = buildMedicationOrder(
        {
          ...medicationOrder,
          urgency: 'ROUTINE',
          scheduledDate,
        } as Order,
        action,
      );
      const after = Date.now();

      expect(result.scheduledDate).toBeInstanceOf(Date);
      expect((result.scheduledDate as Date).getTime()).toBeGreaterThanOrEqual(before);
      expect((result.scheduledDate as Date).getTime()).toBeLessThanOrEqual(after);
      expect(result.scheduledDate).not.toEqual(new Date(scheduledDate));
    },
  );

  it('uses the original activation date when building a DISCONTINUE basket item', () => {
    const result = buildMedicationOrder(medicationOrder, 'DISCONTINUE');

    expect(result.scheduledDate).toBeInstanceOf(Date);
    expect((result.scheduledDate as Date).toISOString()).toBe(new Date(medicationOrder.dateActivated).toISOString());
  });

  it('captures the previous order activation date for REVISE validation', () => {
    const result = buildMedicationOrder(medicationOrder, 'REVISE');

    expect(result.previousOrderDateActivated).toBe(medicationOrder.dateActivated);
  });
});

describe('buildGeneralOrder', () => {
  it('preserves signed fulfillment for discontinue and revision basket items', () => {
    const order = {
      ...medicationOrder,
      type: 'order',
      attributes: [
        {
          uuid: 'destination-attribute',
          attributeType: { uuid: '9e949566-a448-40c2-a7eb-e10378abb074', display: 'fulfillmentDestination' },
          value: 'internal',
        },
        {
          uuid: 'location-attribute',
          attributeType: { uuid: '75734900-5d9e-4a29-90ec-b3752bc01bf5', display: 'serviceLocation' },
          value: 'on-site:8d6cc2c8-0f2a-4a8a-9f4d-8672ebef9853',
        },
        {
          uuid: 'billing-attribute',
          attributeType: { uuid: '9bfe1876-5abf-4d32-9f9e-3999ec777fbc', display: 'billingResponsibility' },
          value: 'hospital',
        },
      ],
    } as Order;

    for (const action of ['REVISE', 'DISCONTINUE'] as const) {
      expect(buildGeneralOrder(order, action).serviceFulfillment).toEqual({
        fulfillmentDestination: 'internal',
        serviceLocation: 'on-site:8d6cc2c8-0f2a-4a8a-9f4d-8672ebef9853',
        billingResponsibility: 'hospital',
      });
    }
  });

  it('preserves the REST subtype when an existing procedure order enters the basket', () => {
    const result = buildGeneralOrder({ ...medicationOrder, type: 'procedureorder' } as Order, 'REVISE');

    expect(result.type).toBe('procedureorder');
    expect(result.orderType).toBe('order-type-uuid');
  });
});

describe('buildLabOrder', () => {
  it('preserves signed fulfillment for discontinue and revision basket items', () => {
    const order = {
      ...medicationOrder,
      type: 'testorder',
      attributes: [
        {
          uuid: 'destination-attribute',
          attributeType: { uuid: '9e949566-a448-40c2-a7eb-e10378abb074', display: 'fulfillmentDestination' },
          value: 'internal',
        },
        {
          uuid: 'location-attribute',
          attributeType: { uuid: '75734900-5d9e-4a29-90ec-b3752bc01bf5', display: 'serviceLocation' },
          value: 'on-site:8d6cc2c8-0f2a-4a8a-9f4d-8672ebef9853',
        },
        {
          uuid: 'billing-attribute',
          attributeType: { uuid: '9bfe1876-5abf-4d32-9f9e-3999ec777fbc', display: 'billingResponsibility' },
          value: 'hospital',
        },
      ],
    } as Order;

    for (const action of ['REVISE', 'DISCONTINUE'] as const) {
      expect(buildLabOrder(order, action).serviceFulfillment).toEqual({
        fulfillmentDestination: 'internal',
        serviceLocation: 'on-site:8d6cc2c8-0f2a-4a8a-9f4d-8672ebef9853',
        billingResponsibility: 'hospital',
      });
    }
  });
});

describe('general order REST serialization', () => {
  it('maps only the supported native general-order Java classes', () => {
    expect(getGeneralOrderRestType('org.openmrs.Order')).toBe('order');
    expect(getGeneralOrderRestType('org.openmrs.module.orderexpansion.api.model.ProcedureOrder')).toBe(
      'procedureorder',
    );
    expect(getGeneralOrderRestType('org.openmrs.ReferralOrder')).toBe('referralorder');
    expect(() => getGeneralOrderRestType('org.openmrs.SomeOtherOrder')).toThrow(
      'Unsupported general order Java class',
    );
  });

  it.each(['NEW', 'RENEW', 'REVISE', 'DISCONTINUE'] as const)(
    'retains ProcedureOrder type and Imaging Order identity for %s',
    (action) => {
      const visit = medicationOrder.encounter.visit as never;
      const emptyOrder = createEmptyOrder(medicationOrder.concept, visit, 'order-type-uuid', 'procedureorder');
      const basketItem = {
        ...emptyOrder,
        action,
        previousOrder: action === 'NEW' || action === 'RENEW' ? undefined : 'previous-order-uuid',
      };

      expect(prepOrderPostData(basketItem, 'patient-uuid', 'encounter-uuid', 'provider-uuid')).toMatchObject({
        type: 'procedureorder',
        orderType: 'order-type-uuid',
      });
    },
  );

  it.each(['NEW', 'RENEW', 'REVISE', 'DISCONTINUE'] as const)(
    'retains ReferralOrder type and Referral Order identity for %s',
    (action) => {
      const visit = medicationOrder.encounter.visit as never;
      const emptyOrder = createEmptyOrder(medicationOrder.concept, visit, 'referral-order-type-uuid', 'referralorder');
      const basketItem = {
        ...emptyOrder,
        action,
        previousOrder: action === 'NEW' || action === 'RENEW' ? undefined : 'previous-order-uuid',
      };

      expect(prepOrderPostData(basketItem, 'patient-uuid', 'encounter-uuid', 'provider-uuid')).toMatchObject({
        type: 'referralorder',
        orderType: 'referral-order-type-uuid',
      });
    },
  );
});
