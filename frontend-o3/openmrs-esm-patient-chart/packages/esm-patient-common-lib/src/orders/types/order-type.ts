export type OrderTypeJavaClassName =
  | 'org.openmrs.Order'
  | 'org.openmrs.TestOrder'
  | 'org.openmrs.DrugOrder'
  | 'org.openmrs.ReferralOrder'
  | 'org.openmrs.module.orderexpansion.api.model.ProcedureOrder';

export interface OrderTypeResponse {
  uuid: string;
  display: string;
  name: string;
  javaClassName: OrderTypeJavaClassName;
  retired: false;
  description: string;
  conceptClasses: Array<{
    uuid: string;
    display: string;
  }>;
}
