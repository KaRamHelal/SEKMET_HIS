import { openmrsFetch, restBaseUrl } from '@openmrs/esm-framework';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import {
  clinicalResultAcknowledgementUuids,
  createClinicalResultAcknowledgement,
  getClinicalResultAcknowledgementState,
  parseServiceFulfillmentSelection,
  serializeServiceFulfillmentSelection,
  validateServiceFulfillmentSelection,
} from './fulfillment';

const mockOpenmrsFetch = vi.mocked(openmrsFetch);

beforeEach(() => {
  mockOpenmrsFetch.mockReset();
});

const externalSelection = {
  fulfillmentDestination: 'external' as const,
  operatingOrganization: '42',
  serviceLocation: 'off-site:Cairo Reference Laboratory',
  billingResponsibility: 'hospital' as const,
};

describe('signed service fulfillment', () => {
  it('serializes and reads the one canonical native Order attribute shape', () => {
    const attributes = serializeServiceFulfillmentSelection(externalSelection);

    expect(attributes).toEqual([
      { attributeType: '9e949566-a448-40c2-a7eb-e10378abb074', value: 'external' },
      { attributeType: 'c8822d27-7482-49e6-8b64-a773886d08fa', value: '42' },
      { attributeType: '75734900-5d9e-4a29-90ec-b3752bc01bf5', value: 'off-site:Cairo Reference Laboratory' },
      { attributeType: '9bfe1876-5abf-4d32-9f9e-3999ec777fbc', value: 'hospital' },
    ]);
    expect(
      parseServiceFulfillmentSelection(
        attributes.map((attribute, index) => ({
          uuid: `attribute-${index}`,
          attributeType: { uuid: attribute.attributeType, display: attribute.attributeType },
          value: attribute.value,
        })),
      ),
    ).toEqual(externalSelection);
  });

  it('rejects the complete invalid selection class before an order can be signed', () => {
    expect(validateServiceFulfillmentSelection('internal,external', undefined)).toContain('fulfillmentDestination');
    expect(
      validateServiceFulfillmentSelection('external', {
        fulfillmentDestination: 'external',
        serviceLocation: 'off-site: Cairo Lab ',
        billingResponsibility: 'hospital',
      }),
    ).toEqual(expect.arrayContaining(['serviceLocation', 'operatingOrganization']));
    expect(
      validateServiceFulfillmentSelection('internal', {
        fulfillmentDestination: 'external',
        serviceLocation: 'off-site:Cairo Lab',
        billingResponsibility: 'patient-pays-provider',
      }),
    ).toContain('fulfillmentDestination');
    expect(
      validateServiceFulfillmentSelection('external', {
        fulfillmentDestination: 'external',
        serviceLocation: 'off-site:C Lab',
        billingResponsibility: 'patient-pays-provider',
        specimenCollectionLocation: 'location-uuid',
      }),
    ).toContain('specimenCollectionLocation');
  });
});

describe('clinical result acknowledgement', () => {
  const orderUuid = 'order-uuid';

  it('uses only the latest nonvoided true acknowledgement for the exact order and becomes stale on amendment', () => {
    const encounters = [
      acknowledgementEncounter('2026-09-12T08:00:00.000Z', orderUuid, true),
      acknowledgementEncounter('2026-09-12T10:00:00.000Z', 'another-order', true),
      acknowledgementEncounter('2026-09-12T11:00:00.000Z', orderUuid, false),
      acknowledgementEncounter('2026-09-12T12:00:00.000Z', orderUuid, true, true),
      acknowledgementEncounter('2026-09-12T09:00:00.000Z', orderUuid, true),
    ];

    expect(getClinicalResultAcknowledgementState(encounters, orderUuid, '2026-09-12T08:30:00.000Z')).toEqual({
      acknowledgedAt: '2026-09-12T09:00:00.000Z',
      isAcknowledged: true,
      isStale: false,
    });
    expect(getClinicalResultAcknowledgementState(encounters, orderUuid, '2026-09-12T09:30:00.000Z')).toEqual({
      acknowledgedAt: '2026-09-12T09:00:00.000Z',
      isAcknowledged: false,
      isStale: true,
    });
  });

  it('creates one native encounter and exact order-linked true observation', async () => {
    mockOpenmrsFetch.mockResolvedValue({ ok: true, status: 201, data: { uuid: 'ack-encounter' } } as never);

    await createClinicalResultAcknowledgement({
      patientUuid: 'patient-uuid',
      orderUuid,
      providerUuid: 'provider-uuid',
      locationUuid: 'location-uuid',
      encounterDatetime: '2026-09-12T10:00:00.000Z',
    });

    expect(mockOpenmrsFetch).toHaveBeenCalledWith(`${restBaseUrl}/encounter`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: {
        patient: 'patient-uuid',
        encounterType: clinicalResultAcknowledgementUuids.encounterType,
        encounterDatetime: '2026-09-12T10:00:00.000Z',
        location: 'location-uuid',
        encounterProviders: [
          { encounterRole: clinicalResultAcknowledgementUuids.clinicianRole, provider: 'provider-uuid' },
        ],
        obs: [
          {
            concept: clinicalResultAcknowledgementUuids.concept,
            order: orderUuid,
            value: true,
          },
        ],
      },
    });
  });

  it('fails before POST when the session has no clinical provider or location', async () => {
    await expect(
      createClinicalResultAcknowledgement({
        patientUuid: 'patient-uuid',
        orderUuid,
        providerUuid: undefined,
        locationUuid: 'location-uuid',
      }),
    ).rejects.toThrow('provider and location');
    await expect(
      createClinicalResultAcknowledgement({
        patientUuid: 'patient-uuid',
        orderUuid,
        providerUuid: 'provider-uuid',
        locationUuid: undefined,
      }),
    ).rejects.toThrow('provider and location');
    expect(mockOpenmrsFetch).not.toHaveBeenCalled();
  });
});

function acknowledgementEncounter(
  encounterDatetime: string,
  orderUuid: string,
  value: boolean,
  voided = false,
) {
  return {
    uuid: `encounter-${encounterDatetime}`,
    encounterDatetime,
    obs: [
      {
        uuid: `obs-${encounterDatetime}`,
        voided,
        value,
        concept: { uuid: clinicalResultAcknowledgementUuids.concept },
        order: { uuid: orderUuid },
      },
    ],
  };
}
