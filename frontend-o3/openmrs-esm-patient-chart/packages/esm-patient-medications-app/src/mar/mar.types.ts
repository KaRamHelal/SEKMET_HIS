import { type Order } from '@openmrs/esm-patient-common-lib';

export const MED_ADMIN_ENCOUNTER_TYPE_UUID = '2fae9b3a-5f34-4b57-a3f8-6e5971a81201';
export const ADMINISTERING_CLINICIAN_ROLE_UUID = 'd5c9e66e-90f1-4f5c-81e8-6f6da8b88901';

export const MAR_CONCEPTS = {
  status: 'e18e38d7-98c4-42b6-a28a-78b1d9bf5b01',
  completed: 'e18e38d7-98c4-42b6-a28a-78b1d9bf5b02',
  notDone: 'e18e38d7-98c4-42b6-a28a-78b1d9bf5b03',
  doseAdministered: 'e18e38d7-98c4-42b6-a28a-78b1d9bf5b04',
  doseUnit: 'e18e38d7-98c4-42b6-a28a-78b1d9bf5b05',
  nonAdminReason: 'e18e38d7-98c4-42b6-a28a-78b1d9bf5b12',
  comment: 'e18e38d7-98c4-42b6-a28a-78b1d9bf5b19',
} as const;

export const MAR_DOSE_UNITS = [
  { uuid: '161553AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA', name: 'mg', label: 'Milligram (mg)' },
  { uuid: '161554AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA', name: 'g', label: 'Gram (g)' },
  { uuid: '162263AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA', name: 'ml', label: 'Milliliter (ml)' },
  { uuid: '162264AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA', name: 'units', label: 'International Units' },
  { uuid: '1513AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA', name: 'tablets', label: 'Tablet(s)' },
  { uuid: '1608AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA', name: 'capsules', label: 'Capsule(s)' },
];

export const MAR_NOT_DONE_REASONS = [
  { uuid: 'e18e38d7-98c4-42b6-a28a-78b1d9bf5b13', key: 'heldByClinician', label: 'Held by Clinician' },
  { uuid: 'e18e38d7-98c4-42b6-a28a-78b1d9bf5b14', key: 'patientRefused', label: 'Patient Refused' },
  { uuid: 'e18e38d7-98c4-42b6-a28a-78b1d9bf5b15', key: 'npo', label: 'NPO for Surgery or Procedure' },
  { uuid: 'e18e38d7-98c4-42b6-a28a-78b1d9bf5b16', key: 'offWard', label: 'Patient Off Ward' },
  { uuid: 'e18e38d7-98c4-42b6-a28a-78b1d9bf5b17', key: 'parametersOutOfRange', label: 'Clinical Parameters Out of Range' },
  { uuid: 'e18e38d7-98c4-42b6-a28a-78b1d9bf5b18', key: 'adverseReaction', label: 'Adverse Reaction Observed' },
];

export type MarStatus =
  | 'COMPLETED'
  | 'NOT_DONE'
  | 'DUE'
  | 'OVERDUE'
  | 'SCHEDULED'
  | 'PRN'
  | 'UNSCHEDULED';

export interface MarEncounterObs {
  uuid: string;
  concept?: {
    uuid: string;
    display?: string;
  };
  value?: any;
  order?: {
    uuid: string;
  };
}

export interface MarEncounterProvider {
  uuid?: string;
  provider?: {
    uuid?: string;
    display?: string;
    person?: {
      display?: string;
    };
  };
  encounterRole?: {
    uuid?: string;
    display?: string;
  };
}

export interface MarEncounter {
  uuid: string;
  encounterDatetime: string;
  voided: boolean;
  voidReason?: string;
  encounterProviders?: MarEncounterProvider[];
  obs?: MarEncounterObs[];
}

export interface MarRound {
  timeLabel: string;
  scheduledTime: Date;
  status: MarStatus;
  orderUuid: string;
  administrationEncounter?: MarEncounter;
  doseAdministered?: number;
  doseUnit?: string;
  reasonNotDone?: string;
  comment?: string;
  administeringClinician?: string;
  administeredTime?: string;
}

export interface MarOrderSchedule {
  order: Order;
  isPrn: boolean;
  isStat: boolean;
  isScheduled: boolean;
  rounds: MarRound[];
  recentAdministrations: MarRound[];
  dueCount: number;
  overdueCount: number;
}
