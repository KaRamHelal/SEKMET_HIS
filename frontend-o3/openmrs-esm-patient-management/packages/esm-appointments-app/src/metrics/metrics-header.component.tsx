import React from 'react';
import dayjs from 'dayjs';
import isToday from 'dayjs/plugin/isToday';
import { useTranslation } from 'react-i18next';
import { Calendar, Hospital, Time } from '@carbon/react/icons';
import { Button } from '@carbon/react';
import { isDesktop, launchWorkspace2, navigate, UserHasAccess, useLayoutType } from '@openmrs/esm-framework';
import { spaHomePage } from '../constants';
import styles from './metrics-header.scss';
import { launchCreateAppointmentForm } from '../helpers';
import { useSelectedDate } from '../hooks/useSelectedDate';

dayjs.extend(isToday);

const MetricsHeader: React.FC = () => {
  const { t } = useTranslation();
  const selectedDate = useSelectedDate();
  const layout = useLayoutType();
  const responsiveSize = isDesktop(layout) ? 'sm' : 'md';

  return (
    <div className={styles.metricsContainer}>
      <div className={styles.metricsContent}>
        <Button
          kind="tertiary"
          renderIcon={Calendar}
          size={responsiveSize}
          onClick={() =>
            navigate({ to: `${spaHomePage}/appointments/calendar/${dayjs(selectedDate).format('YYYY-MM-DD')}` })
          }>
          {t('appointmentsCalendar', 'Appointments calendar')}
        </Button>
        <UserHasAccess privilege="Manage Appointment Services">
          <Button
            kind="tertiary"
            renderIcon={Time}
            size={responsiveSize}
            onClick={() => launchWorkspace2('appointment-service-hours-workspace')}>
            {t('clinicsAndSchedules', 'Clinics & schedules')}
          </Button>
        </UserHasAccess>
        <UserHasAccess privilege="Manage Appointments">
          <Button
            kind="primary"
            renderIcon={(props) => <Hospital size={32} {...props} />}
            size={responsiveSize}
            onClick={() => launchCreateAppointmentForm(t)}>
            {t('createNewAppointment', 'Create new appointment')}
          </Button>
        </UserHasAccess>
      </div>
    </div>
  );
};

export default MetricsHeader;
