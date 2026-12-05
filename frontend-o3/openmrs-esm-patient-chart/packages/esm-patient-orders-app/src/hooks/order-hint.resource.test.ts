import { type FetchResponse, openmrsFetch } from '@openmrs/esm-framework';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import {
  type AvailabilityHintRequest,
  type OrderHintRequest,
  type OrderHintSearchResult,
  type PriceHintRequest,
  resetOrderHintStateForTests,
  subscribeToOrderHint,
} from './order-hint.resource';

const mockedOpenmrsFetch = vi.mocked(openmrsFetch);
const orderableUuid = '34c43cd4-6c28-460c-9e01-5a2776c5483c';
const patientUuid = 'ef11f797-075d-4afc-a31b-9c04ad83c163';
const locationUuid = '7f65d926-57d6-4402-ae10-a5b3bcbf7986';
const digest = 'a'.repeat(64);

const priceRequest: PriceHintRequest = { kind: 'price', orderableUuid, patientUuid, locationUuid };
const availabilityRequest: AvailabilityHintRequest = {
  kind: 'availability',
  orderableUuid,
  patientUuid,
  locationUuid,
};

describe('order hint resource', () => {
  beforeEach(() => {
    resetOrderHintStateForTests();
    vi.clearAllMocks();
  });

  it('posts the exact patient price search and preserves numeric zero', async () => {
    mockedOpenmrsFetch.mockResolvedValue({ data: priceBundle(0) } as FetchResponse);

    const result = await load(priceRequest);

    expect(mockedOpenmrsFetch).toHaveBeenCalledWith(
      '/ws/fhir2/R4/ChargeItemDefinition/_search',
      expect.objectContaining({
        method: 'POST',
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
        body: `code=${orderableUuid}&subject=${patientUuid}&location=${locationUuid}`,
      }),
    );
    expect(result.status).toBe('ready');
    expect(result.status === 'ready' && 'amount' in result.hint ? result.hint.amount : null).toBe(0);
  });

  it('omits patient identity from the availability form while retaining it in the local key', async () => {
    mockedOpenmrsFetch.mockResolvedValue({ data: availabilityBundle(12) } as FetchResponse);

    const result = await load(availabilityRequest);

    expect(mockedOpenmrsFetch).toHaveBeenCalledWith(
      '/ws/fhir2/R4/InventoryItem/_search',
      expect.objectContaining({
        method: 'POST',
        body: `code=${orderableUuid}&location=${locationUuid}`,
      }),
    );
    expect(result.status).toBe('ready');
    expect(result.status === 'ready' && 'quantity' in result.hint ? result.hint.quantity : null).toBe(12);
  });

  it('deduplicates simultaneous searches for one exact context', async () => {
    let resolveFetch: ((value: FetchResponse) => void) | undefined;
    mockedOpenmrsFetch.mockImplementation(
      () =>
        new Promise<FetchResponse>((resolve) => {
          resolveFetch = resolve;
        }),
    );

    const first = load(priceRequest);
    const second = load(priceRequest);
    expect(mockedOpenmrsFetch).toHaveBeenCalledTimes(1);

    resolveFetch?.({ data: priceBundle(25) } as FetchResponse);
    await expect(first).resolves.toMatchObject({ status: 'ready' });
    await expect(second).resolves.toMatchObject({ status: 'ready' });
  });

  it('rejects a response whose echoed context does not match the active basket', async () => {
    const response = priceBundle(25);
    response.entry[0].resource.extension[0].extension[2].valueString =
      '19dbe2c0-289d-11ed-bdcb-507b9dea1806';
    mockedOpenmrsFetch.mockResolvedValue({ data: response } as FetchResponse);

    await expect(load(priceRequest)).resolves.toEqual({ status: 'unavailable' });
  });

  it('recognizes the explicit non-stockable search outcome', async () => {
    mockedOpenmrsFetch.mockResolvedValue({ data: nonStockableBundle() } as FetchResponse);

    await expect(load(availabilityRequest)).resolves.toMatchObject({ status: 'not-applicable' });
  });

  it('rejects a successful response after its display freshness bound', async () => {
    mockedOpenmrsFetch.mockResolvedValue({
      data: availabilityBundle(3, Date.now() - 31_000),
    } as FetchResponse);

    await expect(load(availabilityRequest)).resolves.toEqual({ status: 'unavailable' });
  });
});

function load(request: OrderHintRequest): Promise<OrderHintSearchResult> {
  return new Promise((resolve) => subscribeToOrderHint(request, resolve));
}

function contextExtension(computedAt: string, includePatient: boolean) {
  return {
    url: 'https://sekmet-his.org/fhir/StructureDefinition/order-hint-context',
    extension: [
      ...(includePatient ? [{ url: 'patient', valueString: patientUuid }] : []),
      { url: 'orderable', valueString: orderableUuid },
      { url: 'location', valueString: locationUuid },
      ...(includePatient
        ? [
            { url: 'productUom', valueString: 'Unit' },
            {
              url: 'quantityBasis',
              valueQuantity: {
                value: 1,
                unit: 'Unit',
                system: 'https://sekmet-his.org/fhir/CodeSystem/odoo-uom',
                code: '1',
              },
            },
            { url: 'taxTreatment', valueString: 'excluded-not-evaluated' },
          ]
        : [
            { url: 'reservationsDeducted', valueBoolean: true },
            { url: 'childLocationsIncluded', valueBoolean: true },
            { url: 'expirationExcluded', valueBoolean: true },
            { url: 'reservationMade', valueBoolean: false },
          ]),
      { url: 'computedAt', valueInstant: computedAt },
      { url: 'contextDigest', valueString: digest },
    ],
  };
}

function priceBundle(amount: number, computedAtMs = Date.now() - 100) {
  const computedAt = new Date(computedAtMs).toISOString();
  return {
    resourceType: 'Bundle',
    type: 'searchset',
    total: 1,
    entry: [
      {
        search: { mode: 'match' },
        resource: {
          resourceType: 'ChargeItemDefinition',
          id: orderableUuid,
          status: 'active',
          date: computedAt,
          meta: { lastUpdated: computedAt },
          code: {
            coding: [
              {
                system: 'http://fhir.openmrs.org/concept-system/inventory-item',
                code: orderableUuid,
              },
            ],
          },
          propertyGroup: [{ priceComponent: [{ type: 'base', amount: { value: amount, currency: 'EGP' } }] }],
          extension: [contextExtension(computedAt, true)],
        },
      },
    ],
  };
}

function availabilityBundle(quantity: number, computedAtMs = Date.now() - 100) {
  const computedAt = new Date(computedAtMs).toISOString();
  return {
    resourceType: 'Bundle',
    type: 'searchset',
    total: 1,
    entry: [
      {
        search: { mode: 'match' },
        resource: {
          resourceType: 'InventoryItem',
          id: orderableUuid,
          status: 'active',
          meta: { lastUpdated: computedAt },
          code: [
            {
              coding: [
                {
                  system: 'http://fhir.openmrs.org/concept-system/inventory-item',
                  code: orderableUuid,
                },
              ],
            },
          ],
          netContent: {
            value: quantity,
            unit: 'Unit',
            system: 'https://sekmet-his.org/fhir/CodeSystem/odoo-uom',
            code: '1',
          },
          extension: [contextExtension(computedAt, false)],
        },
      },
    ],
  };
}

function nonStockableBundle() {
  return {
    resourceType: 'Bundle',
    type: 'searchset',
    total: 0,
    entry: [
      {
        search: { mode: 'outcome' },
        resource: {
          resourceType: 'OperationOutcome',
          issue: [
            {
              severity: 'information',
              code: 'not-supported',
              diagnostics: 'SRX_AVAILABILITY_NOT_APPLICABLE_NON_STOCKABLE',
              details: {
                coding: [
                  {
                    system: 'https://sekmet-his.org/fhir/CodeSystem/operation-outcome',
                    code: 'not-applicable/non-stockable',
                  },
                ],
              },
            },
          ],
        },
      },
    ],
  };
}
