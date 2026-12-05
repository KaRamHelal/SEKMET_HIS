import { openmrsFetch, restBaseUrl } from '@openmrs/esm-framework';
import { changeDue, decideDiscount, openCashierSession, requestDiscount } from './cashier-desk.resource';

const mockedOpenmrsFetch = jest.mocked(openmrsFetch);

describe('cashier desk resource', () => {
  beforeEach(() => mockedOpenmrsFetch.mockResolvedValue({ data: {} } as any));

  it('computes change only for a tender that covers the amount due', () => {
    expect(changeDue(150, 200)).toBe(50);
    expect(changeDue(150, 150)).toBe(0);
    expect(changeDue(150, 100)).toBeNull();
    expect(changeDue(150, Number.NaN)).toBeNull();
  });

  it('sends commands only to the ERP facade and never a price', async () => {
    await openCashierSession(3, 100);
    await requestDiscount('11111111-1111-4111-8111-111111111111', 10, 'Hardship');
    await decideDiscount(7, 'approve');

    const urls = mockedOpenmrsFetch.mock.calls.map((call) => call[0]);
    expect(urls).toEqual([
      `${restBaseUrl}/erp/cashier/session/open`,
      `${restBaseUrl}/erp/cashier/discount-requests`,
      `${restBaseUrl}/erp/cashier/discount-requests/7/decision`,
    ]);
    const bodies = mockedOpenmrsFetch.mock.calls.map((call) => (call[1] as any).body);
    expect(bodies[1]).toEqual({ serviceRequestUuid: '11111111-1111-4111-8111-111111111111', percent: 10, reason: 'Hardship' });
    bodies.forEach((body) => expect(JSON.stringify(body)).not.toMatch(/price|amount/));
  });
});
