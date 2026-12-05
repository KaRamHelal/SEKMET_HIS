import React, { useMemo } from 'react';
import useSWR from 'swr';
import { Tag } from '@carbon/react';
import { Warning, Time } from '@carbon/react/icons';
import { useTranslation } from 'react-i18next';
import { navigate, openmrsFetch, restBaseUrl, type FetchResponse } from '@openmrs/esm-framework';
import { type WardPatient } from '../../types';
import styles from '../ward-patient-card.scss';

const MED_ADMIN_ENCOUNTER_TYPE_UUID = '2fae9b3a-5f34-4b57-a3f8-6e5971a81201';
const DRUG_ORDER_TYPE_UUID = '131168f4-15f5-102d-96e4-000c29c2a5d7';
const CARE_SETTING_INPATIENT = 'c365e128-5f20-4e62-a601-cf2199515ee8';

interface DrugOrderResult {
  uuid: string;
  dateActivated: string;
  scheduledDate?: string;
  dateStopped?: string;
  autoExpireDate?: string;
  asNeeded?: boolean;
  urgency?: string;
  frequency?: {
    uuid: string;
    display: string;
  };
}

interface MedAdminEncounterResult {
  uuid: string;
  encounterDatetime: string;
  voided: boolean;
  obs?: Array<{
    uuid: string;
    concept?: { uuid: string };
    value?: any;
    order?: { uuid: string };
  }>;
}

function getStandardHours(freq?: string): number[] | null {
  if (!freq) return null;
  const f = freq.trim().toLowerCase();
  if (f === 'od' || f === 'daily' || f.includes('once daily') || f.includes('every day')) return [9];
  if (f.includes('stat') || f.includes('once')) return [];
  if (f === 'bd' || f === 'bid' || f.includes('twice daily') || f.includes('twice a day')) return [9, 21];
  if (f === 'tds' || f === 'tid' || f.includes('three times daily') || f.includes('thrice daily')) return [9, 14, 21];
  if (f === 'qds' || f === 'qid' || f.includes('four times daily')) return [6, 12, 18, 24];
  if (f.includes('every 8 hours') || f === 'q8h') return [6, 14, 22];
  if (f.includes('every 12 hours') || f === 'q12h') return [8, 20];
  if (f.includes('every 6 hours') || f === 'q6h') return [0, 6, 12, 18];
  if (f.includes('every 4 hours') || f === 'q4h') return [0, 4, 8, 12, 16, 20];
  if (f.includes('bedtime') || f === 'qhs') return [21];
  if (f.includes('morning') || f === 'qam') return [8];
  return null;
}

export interface WardPatientMedsDueBadgeProps {
  wardPatient: WardPatient;
}

export const WardPatientMedsDueBadge: React.FC<WardPatientMedsDueBadgeProps> = ({ wardPatient }) => {
  const { t } = useTranslation();
  const patientUuid = wardPatient?.patient?.uuid;

  const ordersUrl = useMemo(
    () =>
      patientUuid
        ? `${restBaseUrl}/order?patient=${patientUuid}&orderTypes=${DRUG_ORDER_TYPE_UUID}&excludeDiscontinueOrders=true&excludeCanceledAndExpired=true&v=custom:(uuid,dateActivated,scheduledDate,dateStopped,autoExpireDate,asNeeded,urgency,frequency:(uuid,display))`
        : null,
    [patientUuid],
  );

  const encUrl = useMemo(
    () =>
      patientUuid
        ? `${restBaseUrl}/encounter?patient=${patientUuid}&encounterType=${MED_ADMIN_ENCOUNTER_TYPE_UUID}&v=custom:(uuid,encounterDatetime,voided,obs:(uuid,concept:(uuid),value,order:(uuid)))`
        : null,
    [patientUuid],
  );

  const { data: ordersData } = useSWR<FetchResponse<{ results: DrugOrderResult[] }>>(
    ordersUrl,
    openmrsFetch,
  );

  const { data: encData } = useSWR<FetchResponse<{ results: MedAdminEncounterResult[] }>>(
    encUrl,
    openmrsFetch,
  );

  const { dueCount, overdueCount } = useMemo(() => {
    const orders = ordersData?.data?.results ?? [];
    const rawAdmins = encData?.data?.results ?? [];
    const admins = rawAdmins.filter((e) => !e.voided);

    const now = new Date();
    const today = new Date(now);
    today.setHours(0, 0, 0, 0);

    let due = 0;
    let overdue = 0;

    orders.forEach((order) => {
      // PRN orders are on demand only: never due, never overdue
      if (order.asNeeded) return;

      const orderStartDate = new Date(order.scheduledDate || order.dateActivated);
      const orderStopDate = order.dateStopped
        ? new Date(order.dateStopped)
        : order.autoExpireDate
          ? new Date(order.autoExpireDate)
          : null;

      if (orderStopDate && orderStopDate <= now) return;

      const urgency = (order.urgency ?? '').toUpperCase();
      const isStat = urgency === 'STAT' || (order.frequency?.display || '').toLowerCase().includes('stat');
      const standardHours = getStandardHours(order.frequency?.display);

      if (!isStat && standardHours === null) {
        // Ambiguous frequency: no invented schedule rounds
        return;
      }

      const scheduledTimes: Date[] = [];
      if (isStat) {
        scheduledTimes.push(orderStartDate);
      } else if (standardHours) {
        standardHours.forEach((hour) => {
          const st = new Date(today);
          if (hour === 24) {
            st.setDate(st.getDate() + 1);
            st.setHours(0, 0, 0, 0);
          } else {
            st.setHours(hour, 0, 0, 0);
          }
          scheduledTimes.push(st);
        });
      }

      scheduledTimes.forEach((st) => {
        if (st.getTime() < orderStartDate.getTime() - 60 * 60 * 1000) return;
        if (orderStopDate && st.getTime() > orderStopDate.getTime()) return;

        // Check if an administration exists for this order within +/- 90 min of st
        const hasAdmin = admins.some((admin) => {
          const matchOrder = admin.obs?.some((o) => o.order?.uuid === order.uuid);
          if (!matchOrder) return false;
          const admTime = new Date(admin.encounterDatetime).getTime();
          return Math.abs(admTime - st.getTime()) <= 90 * 60 * 1000;
        });

        if (!hasAdmin) {
          const diffMs = now.getTime() - st.getTime();
          if (diffMs > 60 * 60 * 1000) {
            overdue += 1;
          } else if (Math.abs(diffMs) <= 60 * 60 * 1000) {
            due += 1;
          }
        }
      });
    });

    return { dueCount: due, overdueCount: overdue };
  }, [ordersData, encData]);

  if (dueCount === 0 && overdueCount === 0) {
    return null;
  }

  const handleClick = (e: React.MouseEvent) => {
    e.stopPropagation();
    e.preventDefault();
    if (patientUuid) {
      navigate({
        to: `\${window.spaBase || '/openmrs/spa'}/patient/\${patientUuid}/chart/medications`,
      });
    }
  };

  return (
    <div
      style={{ display: 'inline-flex', zIndex: 2, position: 'relative', marginInlineStart: '0.5rem' }}
      onClick={handleClick}
      role="button"
      tabIndex={0}
      title={t('viewBedsideMar', 'View Bedside MAR')}
    >
      {overdueCount > 0 ? (
        <Tag type="red" size="sm" style={{ cursor: 'pointer' }}>
          <Warning size="12" style={{ marginInlineEnd: '4px' }} />
          {t('medsOverdueBadge', 'Meds Overdue: {{count}}', { count: overdueCount })}
        </Tag>
      ) : (
        <Tag type="blue" size="sm" style={{ cursor: 'pointer' }}>
          <Time size="12" style={{ marginInlineEnd: '4px' }} />
          {t('medsDueBadge', 'Meds Due: {{count}}', { count: dueCount })}
        </Tag>
      )}
    </div>
  );
};
