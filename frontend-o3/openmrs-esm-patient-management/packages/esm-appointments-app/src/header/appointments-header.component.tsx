import React, { useCallback, useEffect, useMemo, useRef } from 'react';
import dayjs from 'dayjs';
import { useTranslation } from 'react-i18next';
import { useLocation, useNavigate } from 'react-router-dom';
import { Dropdown, MultiSelect } from '@carbon/react';
import {
  PageHeader,
  PageHeaderContent,
  AppointmentsPictogram,
  OpenmrsDatePicker,
  useSession,
} from '@openmrs/esm-framework';
import { servicesAtClinic, useClinics, type Clinic } from '../clinics/clinics.resource';
import { outpatientClinicLocationUuid } from '../constants';
import { useAppointmentServices, useServiceDisplayName } from '../hooks/useAppointmentService';
import { useSelectedDate } from '../hooks/useSelectedDate';
import { useAppointmentsStore } from '../store';
import styles from './appointments-header.scss';

interface AppointmentHeaderProps {
  title: string;
  showServiceTypeFilter?: boolean;
}

const AppointmentsHeader: React.FC<AppointmentHeaderProps> = ({ title, showServiceTypeFilter }) => {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const location = useLocation();
  const { appointmentServiceTypes, setAppointmentServiceTypes } = useAppointmentsStore();
  const { serviceTypes } = useAppointmentServices();
  const serviceName = useServiceDisplayName();
  const { clinics } = useClinics();
  const session = useSession();
  const selectedDate = useSelectedDate();

  // A clinic filter is the existing service filter set to the clinic's services, so every list honours it unchanged.
  const clinicOptions = useMemo(
    () => clinics.filter((clinic) => serviceTypes.some((service) => service.location?.uuid === clinic.uuid)),
    [clinics, serviceTypes],
  );
  const clinicServiceUuids = useCallback(
    (clinicUuid: string) => servicesAtClinic(serviceTypes, clinicUuid).map((service) => service.uuid),
    [serviceTypes],
  );
  const selectedClinic = useMemo(
    () =>
      clinicOptions.find((clinic) => {
        const uuids = clinicServiceUuids(clinic.uuid);
        return (
          uuids.length === appointmentServiceTypes.length && uuids.every((uuid) => appointmentServiceTypes.includes(uuid))
        );
      }) ?? null,
    [clinicOptions, clinicServiceUuids, appointmentServiceTypes],
  );

  // Staff signed in at a specialty clinic start on that clinic's appointments.
  const appliedSessionClinic = useRef(false);
  const sessionLocationUuid = session?.sessionLocation?.uuid;
  useEffect(() => {
    if (appliedSessionClinic.current || !showServiceTypeFilter || !clinicOptions.length) {
      return;
    }
    appliedSessionClinic.current = true;
    if (
      appointmentServiceTypes.length === 0 &&
      sessionLocationUuid !== outpatientClinicLocationUuid &&
      clinicOptions.some((clinic) => clinic.uuid === sessionLocationUuid)
    ) {
      setAppointmentServiceTypes(clinicServiceUuids(sessionLocationUuid));
    }
  }, [
    showServiceTypeFilter,
    clinicOptions,
    sessionLocationUuid,
    appointmentServiceTypes.length,
    clinicServiceUuids,
    setAppointmentServiceTypes,
  ]);

  const selectedDateValue = useMemo(() => dayjs(selectedDate).toDate(), [selectedDate]);

  const handleChangeServiceTypeFilter = useCallback(
    ({ selectedItems }) => {
      const selectedUuids = selectedItems.map((item) => item.id);
      setAppointmentServiceTypes(selectedUuids);
    },
    [setAppointmentServiceTypes],
  );

  const serviceTypeOptions = useMemo(
    () => serviceTypes?.map((item) => ({ id: item.uuid, label: serviceName(item) })) ?? [],
    [serviceTypes, serviceName],
  );
  const allClinics: Clinic = useMemo(() => ({ uuid: '', name: t('allClinics', 'All clinics') }), [t]);

  return (
    <PageHeader className={styles.header} data-testid="appointments-header">
      <PageHeaderContent illustration={<AppointmentsPictogram />} title={title} />
      <div className={styles.rightJustifiedItems}>
        <OpenmrsDatePicker
          data-testid="appointment-date-picker"
          id="appointment-date-picker"
          aria-label={t('appointmentDate', 'Appointment date')}
          onChange={(date) => {
            if (!date) {
              return;
            }

            const target = `/${dayjs(date).format('YYYY-MM-DD')}`;
            if (!location.pathname.endsWith(target)) {
              navigate(target);
            }
          }}
          value={selectedDateValue}
        />
        {showServiceTypeFilter && clinicOptions.length > 0 && (
          <Dropdown
            id="clinicFilter"
            type="inline"
            titleText={t('clinic', 'Clinic')}
            label={t('allClinics', 'All clinics')}
            items={[allClinics, ...clinicOptions]}
            itemToString={(item: Clinic) => item?.name ?? ''}
            selectedItem={selectedClinic ?? allClinics}
            onChange={({ selectedItem }) =>
              setAppointmentServiceTypes(selectedItem?.uuid ? clinicServiceUuids(selectedItem.uuid) : [])
            }
          />
        )}
        {showServiceTypeFilter && (
          <MultiSelect
            id="serviceTypeMultiSelect"
            items={serviceTypeOptions}
            itemToString={(item) => (item ? item.label : '')}
            label={t('filterAppointmentsByServiceType', 'Filter appointments by service type')}
            onChange={handleChangeServiceTypeFilter}
            type="inline"
            selectedItems={serviceTypeOptions.filter((item) => appointmentServiceTypes.includes(item.id))}
          />
        )}
      </div>
    </PageHeader>
  );
};

export default AppointmentsHeader;
