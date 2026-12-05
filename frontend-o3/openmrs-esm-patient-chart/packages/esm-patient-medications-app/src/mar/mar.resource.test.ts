import { describe, expect, it } from 'vitest';
import { type Order } from '@openmrs/esm-patient-common-lib';
import {
  getStandardRoundHours,
  calculateOrderRounds,
  calculatePatientMedsDue,
} from './mar.resource';
import { MAR_CONCEPTS, type MarEncounter } from './mar.types';

describe('MAR Resource & Round Calculation Logic', () => {
  describe('getStandardRoundHours', () => {
    it('returns exact hours for standard daily frequencies', () => {
      expect(getStandardRoundHours('Once daily')).toEqual([9]);
      expect(getStandardRoundHours('OD')).toEqual([9]);
      expect(getStandardRoundHours('Daily')).toEqual([9]);
      expect(getStandardRoundHours('Twice daily')).toEqual([9, 21]);
      expect(getStandardRoundHours('BID')).toEqual([9, 21]);
      expect(getStandardRoundHours('Three times daily')).toEqual([9, 14, 21]);
      expect(getStandardRoundHours('TID')).toEqual([9, 14, 21]);
      expect(getStandardRoundHours('Four times daily')).toEqual([6, 12, 18, 24]);
      expect(getStandardRoundHours('QID')).toEqual([6, 12, 18, 24]);
      expect(getStandardRoundHours('Every 8 hours')).toEqual([6, 14, 22]);
      expect(getStandardRoundHours('Every 12 hours')).toEqual([8, 20]);
      expect(getStandardRoundHours('Bedtime')).toEqual([21]);
      expect(getStandardRoundHours('Morning')).toEqual([8]);
    });

    it('returns empty array for STAT/Once orders', () => {
      expect(getStandardRoundHours('STAT')).toEqual([]);
      expect(getStandardRoundHours('Once')).toEqual([]);
    });

    it('returns null for ambiguous or unrecognized frequencies', () => {
      expect(getStandardRoundHours(undefined)).toBeNull();
      expect(getStandardRoundHours('As needed for pain')).toBeNull();
      expect(getStandardRoundHours('Alternate days')).toBeNull();
    });
  });

  describe('calculateOrderRounds', () => {
    const baseDate = new Date(2026, 8, 20, 10, 0, 0); // 10:00 AM
    const todayStr = '2026-09-20T00:00:00.000Z';

    it('treats PRN orders as on-demand: never due, never overdue', () => {
      const prnOrder: Partial<Order> = {
        uuid: 'prn-order-1',
        asNeeded: true,
        dateActivated: todayStr,
        frequency: { uuid: 'freq-1', display: 'Once daily' },
      };

      const result = calculateOrderRounds(prnOrder as Order, [], baseDate, baseDate);
      expect(result.isPrn).toBe(true);
      expect(result.isScheduled).toBe(false);
      expect(result.rounds).toHaveLength(0);
      expect(result.dueCount).toBe(0);
      expect(result.overdueCount).toBe(0);
    });

    it('treats ambiguous frequency orders as unscheduled without invented rounds', () => {
      const ambiguousOrder: Partial<Order> = {
        uuid: 'ambig-order-1',
        asNeeded: false,
        dateActivated: todayStr,
        frequency: { uuid: 'freq-custom', display: 'Tapering dose as directed' },
      };

      const result = calculateOrderRounds(ambiguousOrder as Order, [], baseDate, baseDate);
      expect(result.isPrn).toBe(false);
      expect(result.isScheduled).toBe(false);
      expect(result.rounds).toHaveLength(0);
      expect(result.dueCount).toBe(0);
      expect(result.overdueCount).toBe(0);
    });

    it('calculates exact rounds for scheduled orders and detects Due/Overdue states', () => {
      // Order activated at 00:00 on 2026-09-20 with BID frequency (09:00 and 21:00)
      const bidOrder: Partial<Order> = {
        uuid: 'bid-order-1',
        asNeeded: false,
        dateActivated: todayStr,
        frequency: { uuid: 'freq-bid', display: 'Twice daily' },
      };

      // At 10:00 AM:
      // 09:00 round is within 1 hour (diff = 60 min) -> DUE
      // 21:00 round is in the evening -> SCHEDULED
      const resultAt10 = calculateOrderRounds(bidOrder as Order, [], baseDate, baseDate);
      expect(resultAt10.isScheduled).toBe(true);
      expect(resultAt10.rounds).toHaveLength(2);
      expect(resultAt10.rounds[0].timeLabel).toBe('09:00');
      expect(resultAt10.rounds[0].status).toBe('DUE');
      expect(resultAt10.rounds[1].timeLabel).toBe('21:00');
      expect(resultAt10.rounds[1].status).toBe('SCHEDULED');
      expect(resultAt10.dueCount).toBe(1);
      expect(resultAt10.overdueCount).toBe(0);

      // At 12:00 PM:
      // 09:00 round is > 1 hour past without documentation -> OVERDUE
      const dateAt12 = new Date(2026, 8, 20, 12, 0, 0);
      const resultAt12 = calculateOrderRounds(bidOrder as Order, [], dateAt12, dateAt12);
      expect(resultAt12.rounds[0].status).toBe('OVERDUE');
      expect(resultAt12.overdueCount).toBe(1);
      expect(resultAt12.dueCount).toBe(0);
    });

    it('recognizes completed administrations and matches them to scheduled rounds', () => {
      const bidOrder: Partial<Order> = {
        uuid: 'bid-order-1',
        asNeeded: false,
        dateActivated: todayStr,
        frequency: { uuid: 'freq-bid', display: 'Twice daily' },
      };

      const completedEncounter: MarEncounter = {
        uuid: 'enc-1',
        encounterDatetime: '2026-09-20T09:05:00.000Z',
        voided: false,
        encounterProviders: [
          {
            uuid: 'ep-1',
            provider: { uuid: 'prov-1', display: 'Nurse Sarah' },
          },
        ],
        obs: [
          {
            uuid: 'obs-1',
            concept: { uuid: MAR_CONCEPTS.status },
            value: { uuid: MAR_CONCEPTS.completed },
            order: { uuid: 'bid-order-1' },
          },
          {
            uuid: 'obs-2',
            concept: { uuid: MAR_CONCEPTS.doseAdministered },
            value: 500,
            order: { uuid: 'bid-order-1' },
          },
        ],
      };

      const dateAt12 = new Date(2026, 8, 20, 12, 0, 0);
      const result = calculateOrderRounds(bidOrder as Order, [completedEncounter], dateAt12, dateAt12);
      expect(result.rounds[0].status).toBe('COMPLETED');
      expect(result.rounds[0].doseAdministered).toBe(500);
      expect(result.rounds[0].administeringClinician).toBe('Nurse Sarah');
      expect(result.overdueCount).toBe(0);
      expect(result.dueCount).toBe(0);
    });

    it('excludes future rounds if the order was discontinued', () => {
      // Discontinued at 12:00 PM
      const discontinuedOrder: Partial<Order> = {
        uuid: 'stopped-order-1',
        asNeeded: false,
        dateActivated: todayStr,
        dateStopped: '2026-09-20T12:00:00.000Z',
        frequency: { uuid: 'freq-bid', display: 'Twice daily' },
      };

      const dateAt10 = new Date(2026, 8, 20, 10, 0, 0);
      const result = calculateOrderRounds(discontinuedOrder as Order, [], dateAt10, dateAt10);
      // Only 09:00 round should exist; 21:00 round is after dateStopped and excluded!
      expect(result.rounds).toHaveLength(1);
      expect(result.rounds[0].timeLabel).toBe('09:00');
    });
  });

  describe('calculatePatientMedsDue', () => {
    it('aggregates due and overdue counts accurately across active orders', () => {
      const now = new Date(2026, 8, 20, 12, 0, 0); // 12:00 PM

      const orders: Partial<Order>[] = [
        // Order 1: Twice daily (09:00 is overdue at 12:00)
        {
          uuid: 'ord-1',
          asNeeded: false,
          dateActivated: '2026-09-20T00:00:00.000Z',
          frequency: { uuid: 'f-1', display: 'Twice daily' },
        },
        // Order 2: PRN (no due, no overdue)
        {
          uuid: 'ord-2',
          asNeeded: true,
          dateActivated: '2026-09-20T00:00:00.000Z',
          frequency: { uuid: 'f-2', display: 'Every 4 hours' },
        },
        // Order 3: Four times daily (06:00 overdue, 12:00 due now)
        {
          uuid: 'ord-3',
          asNeeded: false,
          dateActivated: '2026-09-20T00:00:00.000Z',
          frequency: { uuid: 'f-3', display: 'Four times daily' },
        },
      ];

      const { dueCount, overdueCount, totalCalculableActive } = calculatePatientMedsDue(
        orders as Order[],
        [],
        now,
      );

      expect(totalCalculableActive).toBe(2);
      expect(dueCount).toBe(1); // 12:00 dose from ord-3
      expect(overdueCount).toBe(2); // 09:00 from ord-1 and 06:00 from ord-3
    });
  });
});
