import type { OpenmrsResource } from '@openmrs/esm-framework';
import type { Order, OrderBasketItem } from '@openmrs/esm-patient-common-lib';

export interface MedicalSupplyOrderBasketItem extends OrderBasketItem {
  quantity?: number;
  quantityUnits?: OpenmrsResource;
}

export const medicalSupplyDispenseStatuses = [
  'PREPARATION',
  'IN_PROGRESS',
  'DECLINED',
  'ON_HOLD',
  'STOPPED',
  'COMPLETED',
] as const;

export type MedicalSupplyDispenseStatus = (typeof medicalSupplyDispenseStatuses)[number];

export interface MedicalSupplyDispense extends OpenmrsResource {
  revision: number;
  patient: OpenmrsResource;
  encounter: OpenmrsResource;
  medicalSupplyOrder: OpenmrsResource;
  concept: OpenmrsResource;
  quantity: number;
  quantityUnits: OpenmrsResource;
  dateDispensed: string;
  status: MedicalSupplyDispenseStatus;
  location: OpenmrsResource;
  dispenser: OpenmrsResource;
}

export interface MedicalSupplyDispenseSearchResponse {
  results: Array<MedicalSupplyDispense>;
}

export interface MedicalSupplyDispenseWorkspaceProps {
  orderItem: Order;
}

export interface CreateMedicalSupplyDispensePayload {
  patient: string;
  encounter: string;
  medicalSupplyOrder: string;
  concept: string;
  quantity: number;
  quantityUnits: string;
  dateDispensed: string;
  status: MedicalSupplyDispenseStatus;
  location: string;
  dispenser: string;
}

export interface UpdateMedicalSupplyDispensePayload {
  quantity: number;
  status: MedicalSupplyDispenseStatus;
}
