import { AppointmentKind, AppointmentStatus } from './types';

export const basePath = '/appointments';
export const spaHomePage = `${window.spaBase}/home`;
export const omrsDateFormat = 'YYYY-MM-DDTHH:mm:ss.SSSZZ';
export const appointmentLocationTagName = 'Appointment Location';

// SEKMET clinic metadata (HIS-0027). Specialty clinics are children of the one general Outpatient Clinic.
export const outpatientClinicLocationUuid = '44c3efb0-2583-4c80-a79e-1f756a03c0a1';
export const clinicLocationTagNames = ['Login Location', 'Queue Location', 'Appointment Location'];
// The required native Arabic-name attribute of every Location (decision 0016).
export const locationArabicNameAttributeTypeUuid = '1d61cab9-ebec-453f-b825-972098ab4272';
// The native Arabic-name attribute of an appointment service (HIS-0027 D7).
export const arabicServiceNameAttributeTypeUuid = 'ad3546ff-2f50-4e23-9c3e-9d15c13d592a';
// Outpatient Consultation Services: the billable consultation concepts a walk-in queue may serve (HIS-0020 D194).
export const consultationServicesConceptSetUuid = '2f4b9a7e-3c1d-4e58-9b6a-8d5c7e1a4f30';

export const moduleName = '@openmrs/esm-appointments-app';
export const appointmentsFormWorkspace = 'appointments-form-workspace';

export const dateFormat = 'DD/MM/YYYY';
export const weekDays = [
  {
    id: 'MONDAY',
    label: 'Monday',
    labelCode: 'monday',
    order: 0,
  },
  {
    id: 'TUESDAY',
    label: 'Tuesday',
    labelCode: 'tuesday',
    order: 1,
  },
  {
    id: 'WEDNESDAY',
    label: 'Wednesday',
    labelCode: 'wednesday',
    order: 2,
  },
  {
    id: 'THURSDAY',
    label: 'Thursday',
    labelCode: 'thursday',
    order: 3,
  },
  {
    id: 'FRIDAY',
    label: 'Friday',
    labelCode: 'friday',
    order: 4,
  },
  {
    id: 'SATURDAY',
    label: 'Saturday',
    labelCode: 'saturday',
    order: 5,
  },
  {
    id: 'SUNDAY',
    label: 'Sunday',
    labelCode: 'sunday',
    order: 6,
  },
];

// Appointment table column types and their translations
// These are used both in configuration and in the component for dynamic translation
export const appointmentColumnTypes = Object.freeze([
  // t('patientName', 'Patient name')
  'patientName',
  // t('identifier', 'Identifier')
  'identifier',
  // t('location', 'Location')
  'location',
  // t('serviceType', 'Service type')
  'serviceType',
  // t('status', 'Status')
  'status',
  // t('dateTime', 'Appointment time')
  'dateTime',
  // t('provider', 'Provider')
  'provider',
  // t('actions', 'Actions')
  'actions',
  // t('visitStartTime', 'Visit start time')
  'visitStartTime',
]);

// Appointment statuses and their translations
// This is an enum on the backend, so these values are not swappable
export const appointmentStatuses = Object.freeze([
  // t('Requested', 'Requested')
  AppointmentStatus.REQUESTED,
  // t('Scheduled', 'Scheduled')
  AppointmentStatus.SCHEDULED,
  // t('CheckedIn', 'Checked in')
  AppointmentStatus.CHECKEDIN,
  // t('Completed', 'Completed')
  AppointmentStatus.COMPLETED,
  // t('Cancelled', 'Cancelled')
  AppointmentStatus.CANCELLED,
  // t('Missed', 'Missed')
  AppointmentStatus.MISSED,
]);

// Appointment types and their translations
// This is an enum on the backend, so these values are not swappable
export const appointmentTypes = Object.freeze([
  // t('Scheduled', 'Scheduled')
  AppointmentKind.SCHEDULED,
  // t('WalkIn', 'Walk In')
  AppointmentKind.WALKIN,
  // t('Virtual', 'Virtual')
  AppointmentKind.VIRTUAL,
]);
