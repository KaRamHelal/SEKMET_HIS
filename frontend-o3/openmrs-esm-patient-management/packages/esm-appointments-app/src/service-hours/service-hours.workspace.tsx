import React, { useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  Button,
  ButtonSet,
  ComboBox,
  Dropdown,
  Form,
  FormGroup,
  InlineLoading,
  InlineNotification,
  Stack,
  TextInput,
} from '@carbon/react';
import { Add, Edit, TrashCan } from '@carbon/react/icons';
import { showSnackbar, UserHasAccess, Workspace2, type Workspace2DefinitionProps } from '@openmrs/esm-framework';
import ClinicForm from '../clinics/clinic-form.component';
import ServiceForm from '../clinics/service-form.component';
import { servicesAtClinic, useClinics, type Clinic } from '../clinics/clinics.resource';
import { outpatientClinicLocationUuid } from '../constants';
import { useAppointmentServices, useServiceDisplayName } from '../hooks/useAppointmentService';
import { useProviders } from '../hooks/useProviders';
import { type AppointmentService, type Provider } from '../types';
import {
  daysOfWeek,
  saveServiceHours,
  toInputTime,
  useAppointmentServiceDefinition,
  type DayOfWeek,
  type WeeklyAvailability,
} from './service-hours.resource';
import styles from './service-hours.scss';

interface Row extends WeeklyAvailability {
  key: string;
}

let nextKey = 0;
const newKey = () => `row-${nextKey++}`;
const providerLabel = (provider: Provider) => provider.display ?? provider.name ?? provider.uuid;

type Panel = 'none' | 'addClinic' | 'editClinic' | 'addService' | 'editService';

/**
 * Clinics & schedules: staff pick a clinic, then one of its services, and set the service's hours and weekly schedule,
 * overall or per provider. They can also add or edit a clinic's services and, with Manage Locations, the clinics.
 */
const ServiceHoursWorkspace: React.FC<Workspace2DefinitionProps<{}>> = ({ closeWorkspace }) => {
  const { t } = useTranslation();
  const serviceName = useServiceDisplayName();
  const { clinics, mutate: mutateClinics } = useClinics();
  const { serviceTypes, isLoading: servicesLoading, mutate: mutateServices } = useAppointmentServices();
  const { providers } = useProviders();
  const [clinicUuid, setClinicUuid] = useState<string>();
  const [serviceUuid, setServiceUuid] = useState<string>();
  const [panel, setPanel] = useState<Panel>('none');
  const clinicServices = useMemo(() => servicesAtClinic(serviceTypes, clinicUuid), [serviceTypes, clinicUuid]);
  const { service, isLoading, mutate } = useAppointmentServiceDefinition(serviceUuid);
  const [startTime, setStartTime] = useState('');
  const [endTime, setEndTime] = useState('');
  const [rows, setRows] = useState<Array<Row>>([]);
  const [isDirty, setIsDirty] = useState(false);
  const [isSaving, setIsSaving] = useState(false);

  useEffect(() => {
    if (!service) {
      return;
    }
    setStartTime(toInputTime(service.startTime));
    setEndTime(toInputTime(service.endTime));
    setRows(
      (service.weeklyAvailability ?? [])
        .filter((row) => !row.voided)
        .map((row) => ({
          ...row,
          key: newKey(),
          startTime: toInputTime(row.startTime),
          endTime: toInputTime(row.endTime),
        })),
    );
    setIsDirty(false);
  }, [service]);

  const dayLabels: Record<DayOfWeek, string> = useMemo(
    () => ({
      SATURDAY: t('saturday', 'Saturday'),
      SUNDAY: t('sunday', 'Sunday'),
      MONDAY: t('monday', 'Monday'),
      TUESDAY: t('tuesday', 'Tuesday'),
      WEDNESDAY: t('wednesday', 'Wednesday'),
      THURSDAY: t('thursday', 'Thursday'),
      FRIDAY: t('friday', 'Friday'),
    }),
    [t],
  );
  const allProviders = { uuid: '', display: t('allProviders', 'All providers') } as Provider;
  const providerItems = [allProviders, ...(providers ?? [])];

  const updateRow = (key: string, change: Partial<Row>) => {
    setRows((current) => current.map((row) => (row.key === key ? { ...row, ...change } : row)));
    setIsDirty(true);
  };

  const incomplete = rows.some((row) => !row.dayOfWeek || !row.startTime || !row.endTime);
  const halfServiceHours = Boolean(startTime) !== Boolean(endTime);

  const handleSave = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!service || incomplete || halfServiceHours) {
      return;
    }
    setIsSaving(true);
    try {
      await saveServiceHours(
        service,
        startTime,
        endTime,
        rows.map(({ key, ...row }) => row),
      );
      await mutate();
      showSnackbar({
        kind: 'success',
        title: t('serviceHoursSaved', 'Service hours saved'),
        subtitle: serviceName(service),
      });
      closeWorkspace({ discardUnsavedChanges: true });
    } catch (error) {
      showSnackbar({
        kind: 'error',
        title: t('serviceHoursSaveFailed', 'Service hours could not be saved'),
        subtitle: error?.responseBody?.error?.message ?? error?.message ?? '',
      });
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <Workspace2 title={t('clinicsAndSchedules', 'Clinics & schedules')} hasUnsavedChanges={isDirty}>
      <Form className={styles.form} onSubmit={handleSave}>
        <Stack gap={6} className={styles.content}>
          <div className={styles.picker}>
            <ComboBox
              id="scheduleClinic"
              items={clinics}
              itemToString={(item: Clinic) => item?.name ?? ''}
              titleText={t('clinic', 'Clinic')}
              placeholder={t('allClinics', 'All clinics')}
              selectedItem={clinics.find((clinic) => clinic.uuid === clinicUuid) ?? null}
              onChange={({ selectedItem }) => {
                setClinicUuid(selectedItem?.uuid);
                setServiceUuid(undefined);
                setPanel('none');
              }}
            />
            <UserHasAccess privilege="Manage Locations">
              <div className={styles.pickerActions}>
                <Button kind="ghost" size="sm" renderIcon={Add} onClick={() => setPanel('addClinic')}>
                  {t('addClinic', 'Add clinic')}
                </Button>
                <Button
                  kind="ghost"
                  size="sm"
                  renderIcon={Edit}
                  disabled={!clinicUuid || clinicUuid === outpatientClinicLocationUuid}
                  onClick={() => setPanel('editClinic')}>
                  {t('editClinic', 'Edit clinic')}
                </Button>
              </div>
            </UserHasAccess>
          </div>
          {(panel === 'addClinic' || panel === 'editClinic') && (
            <ClinicForm
              clinicUuid={panel === 'editClinic' ? clinicUuid : undefined}
              onCancel={() => setPanel('none')}
              onDone={async (savedClinicUuid) => {
                await Promise.all([mutateClinics(), mutateServices()]);
                setClinicUuid(savedClinicUuid);
                setServiceUuid(undefined);
                setPanel('none');
              }}
            />
          )}
          <div className={styles.picker}>
            <ComboBox
              id="serviceHoursService"
              disabled={servicesLoading}
              items={clinicServices}
              itemToString={(item: AppointmentService) => serviceName(item)}
              titleText={t('service', 'Service')}
              placeholder={t('selectService', 'Select a service')}
              selectedItem={clinicServices.find((item) => item.uuid === serviceUuid) ?? null}
              onChange={({ selectedItem }) => {
                setServiceUuid(selectedItem?.uuid);
                setPanel('none');
              }}
            />
            <div className={styles.pickerActions}>
              <Button kind="ghost" size="sm" renderIcon={Add} onClick={() => setPanel('addService')}>
                {t('addService', 'Add service')}
              </Button>
              <Button
                kind="ghost"
                size="sm"
                renderIcon={Edit}
                disabled={!service}
                onClick={() => setPanel('editService')}>
                {t('editService', 'Edit service')}
              </Button>
            </div>
          </div>
          {clinicUuid && !servicesLoading && clinicServices.length === 0 && panel === 'none' && (
            <p className={styles.empty}>{t('clinicHasNoServices', 'This clinic has no services yet. Add one to take bookings.')}</p>
          )}
          {(panel === 'addService' || panel === 'editService') && (
            <ServiceForm
              clinics={clinics}
              clinicUuid={clinicUuid}
              service={panel === 'editService' ? service : undefined}
              onCancel={() => setPanel('none')}
              onDone={async (savedServiceUuid) => {
                await Promise.all([mutateServices(), mutate()]);
                setServiceUuid(savedServiceUuid);
                setPanel('none');
              }}
            />
          )}
          {isLoading && <InlineLoading description={t('loading', 'Loading') + '...'} />}
          {service && panel === 'none' && (
            <>
              <InlineNotification
                hideCloseButton
                kind="info"
                lowContrast
                subtitle={t(
                  'serviceHoursHelp',
                  'Leave these empty to accept bookings at any time. A provider without their own schedule works within the service hours.',
                )}
                title=""
              />
              <FormGroup legendText={t('serviceOpeningHours', 'Opening hours (every day)')}>
                <div className={styles.timeRow}>
                  <TextInput
                    id="serviceStartTime"
                    type="time"
                    labelText={t('from', 'From')}
                    value={startTime}
                    onChange={(event) => {
                      setStartTime(event.target.value);
                      setIsDirty(true);
                    }}
                  />
                  <TextInput
                    id="serviceEndTime"
                    type="time"
                    labelText={t('to', 'To')}
                    value={endTime}
                    invalid={halfServiceHours}
                    invalidText={t('setBothTimes', 'Set both times or neither')}
                    onChange={(event) => {
                      setEndTime(event.target.value);
                      setIsDirty(true);
                    }}
                  />
                </div>
              </FormGroup>
              <FormGroup legendText={t('weeklySchedule', 'Weekly schedule')}>
                <Stack gap={4}>
                  {rows.length === 0 && <p className={styles.empty}>{t('noWeeklySchedule', 'No weekly schedule')}</p>}
                  {rows.map((row, index) => (
                    <div className={styles.scheduleRow} key={row.key} data-testid="weekly-schedule-row">
                      <div className={styles.day}>
                        <Dropdown
                          id={`scheduleDay-${index}`}
                          items={[...daysOfWeek]}
                          itemToString={(day) => (day ? dayLabels[day] : '')}
                          label={t('day', 'Day')}
                          titleText={t('day', 'Day')}
                          selectedItem={row.dayOfWeek ?? null}
                          onChange={({ selectedItem }) => updateRow(row.key, { dayOfWeek: selectedItem })}
                        />
                      </div>
                      <div className={styles.from}>
                        <TextInput
                          id={`scheduleStart-${index}`}
                          type="time"
                          labelText={t('from', 'From')}
                          value={row.startTime}
                          onChange={(event) => updateRow(row.key, { startTime: event.target.value })}
                        />
                      </div>
                      <div className={styles.to}>
                        <TextInput
                          id={`scheduleEnd-${index}`}
                          type="time"
                          labelText={t('to', 'To')}
                          value={row.endTime}
                          onChange={(event) => updateRow(row.key, { endTime: event.target.value })}
                        />
                      </div>
                      <div className={styles.provider}>
                        <ComboBox
                          id={`scheduleProvider-${index}`}
                          items={providerItems}
                          itemToString={(provider) => (provider ? providerLabel(provider) : '')}
                          titleText={t('provider', 'Provider')}
                          selectedItem={providerItems.find((provider) => provider.uuid === (row.providerUuid ?? '')) ?? null}
                          onChange={({ selectedItem }) => updateRow(row.key, { providerUuid: selectedItem?.uuid || null })}
                        />
                      </div>
                      <Button
                        className={styles.removeButton}
                        hasIconOnly
                        iconDescription={t('remove', 'Remove')}
                        kind="ghost"
                        renderIcon={TrashCan}
                        onClick={() => {
                          setRows((current) => current.filter((value) => value.key !== row.key));
                          setIsDirty(true);
                        }}
                      />
                    </div>
                  ))}
                  <Button
                    kind="ghost"
                    renderIcon={Add}
                    onClick={() => {
                      setRows((current) => [
                        ...current,
                        { key: newKey(), dayOfWeek: undefined, startTime: '', endTime: '', providerUuid: null },
                      ]);
                      setIsDirty(true);
                    }}>
                    {t('addScheduleRow', 'Add day')}
                  </Button>
                </Stack>
              </FormGroup>
            </>
          )}
        </Stack>
        <ButtonSet className={styles.buttonSet}>
          <Button kind="secondary" onClick={() => closeWorkspace({ discardUnsavedChanges: true })}>
            {t('discard', 'Discard')}
          </Button>
          <Button kind="primary" type="submit" disabled={!service || !isDirty || incomplete || halfServiceHours || isSaving}>
            {isSaving ? <InlineLoading description={t('saving', 'Saving') + '...'} /> : t('saveAndClose', 'Save and close')}
          </Button>
        </ButtonSet>
      </Form>
    </Workspace2>
  );
};

export default ServiceHoursWorkspace;
