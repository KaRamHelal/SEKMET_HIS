import React, { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Button, ButtonSet, Dropdown, InlineLoading, NumberInput, Stack, TextInput, Tile } from '@carbon/react';
import { showSnackbar } from '@openmrs/esm-framework';
import { arabicServiceNameAttributeTypeUuid } from '../constants';
import { type AppointmentServiceDefinition } from '../service-hours/service-hours.resource';
import { saveServiceDetails, useSpecialities, type Clinic, type Speciality } from './clinics.resource';
import styles from './clinics.scss';

interface ServiceFormProps {
  clinics: Array<Clinic>;
  clinicUuid?: string;
  /** The full service definition to edit; absent when adding a service. */
  service?: AppointmentServiceDefinition;
  onDone: (serviceUuid?: string) => void;
  onCancel: () => void;
}

/** Adds or edits a clinic's appointment service: its names, specialty, duration and clinic. */
const ServiceForm: React.FC<ServiceFormProps> = ({ clinics, clinicUuid, service, onDone, onCancel }) => {
  const { t } = useTranslation();
  const specialities = useSpecialities();
  const [name, setName] = useState('');
  const [arabicName, setArabicName] = useState('');
  const [specialityUuid, setSpecialityUuid] = useState('');
  const [durationMins, setDurationMins] = useState<number | null>(30);
  const [serviceClinicUuid, setServiceClinicUuid] = useState(clinicUuid ?? '');
  const [isSaving, setIsSaving] = useState(false);

  useEffect(() => {
    if (!service) {
      return;
    }
    setName(service.name ?? '');
    const arabic = service.attributes?.find(
      (attribute) => attribute.attributeTypeUuid === arabicServiceNameAttributeTypeUuid && !attribute.voided,
    )?.value;
    setArabicName(typeof arabic === 'string' ? arabic : '');
    setSpecialityUuid(service.speciality?.uuid ?? '');
    setDurationMins(service.durationMins ?? null);
    setServiceClinicUuid(service.location?.uuid ?? clinicUuid ?? '');
  }, [service, clinicUuid]);

  const canSave = name.trim() && serviceClinicUuid && !isSaving;

  const handleSave = async () => {
    setIsSaving(true);
    try {
      const { data } = await saveServiceDetails(
        { name, arabicName, specialityUuid, durationMins, clinicUuid: serviceClinicUuid },
        service,
      );
      showSnackbar({
        kind: 'success',
        title: service ? t('serviceSaved', 'Service saved') : t('serviceAdded', 'Service added'),
        subtitle: name.trim(),
      });
      onDone(data?.uuid ?? service?.uuid);
    } catch (error) {
      showSnackbar({
        kind: 'error',
        title: t('serviceSaveFailed', 'The service could not be saved'),
        subtitle: error?.responseBody?.error?.message ?? error?.message ?? '',
      });
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <Tile className={styles.panel}>
      <Stack gap={5}>
        <h4 className={styles.panelTitle}>{service ? t('editService', 'Edit service') : t('addService', 'Add service')}</h4>
        <TextInput
          id="serviceNameEnglish"
          labelText={t('serviceNameEnglish', 'Service name (English)')}
          value={name}
          onChange={(event) => setName(event.target.value)}
        />
        <TextInput
          id="serviceNameArabic"
          dir="rtl"
          labelText={t('serviceNameArabic', 'Service name (Arabic)')}
          value={arabicName}
          onChange={(event) => setArabicName(event.target.value)}
        />
        <Dropdown
          id="serviceClinic"
          titleText={t('clinic', 'Clinic')}
          label={t('selectClinic', 'Select a clinic')}
          items={clinics}
          itemToString={(item: Clinic) => item?.name ?? ''}
          selectedItem={clinics.find((clinic) => clinic.uuid === serviceClinicUuid) ?? null}
          onChange={({ selectedItem }) => setServiceClinicUuid(selectedItem?.uuid ?? '')}
        />
        <Dropdown
          id="serviceSpeciality"
          titleText={t('speciality', 'Specialty')}
          label={t('selectSpeciality', 'Select a specialty')}
          items={specialities}
          itemToString={(item: Speciality) => item?.name ?? ''}
          selectedItem={specialities.find((speciality) => speciality.uuid === specialityUuid) ?? null}
          onChange={({ selectedItem }) => setSpecialityUuid(selectedItem?.uuid ?? '')}
        />
        <NumberInput
          id="serviceDuration"
          hideSteppers
          min={5}
          max={480}
          label={t('durationInMinutes', 'Duration (minutes)')}
          value={durationMins ?? ''}
          onChange={(_, state) => {
            const value = Number(state?.value);
            setDurationMins(Number.isFinite(value) && value > 0 ? value : null);
          }}
        />
        <ButtonSet className={styles.panelButtons}>
          <Button kind="secondary" size="sm" onClick={onCancel}>
            {t('cancel', 'Cancel')}
          </Button>
          <Button kind="primary" size="sm" disabled={!canSave} onClick={handleSave}>
            {isSaving ? <InlineLoading description={t('saving', 'Saving') + '...'} /> : t('save', 'Save')}
          </Button>
        </ButtonSet>
      </Stack>
    </Tile>
  );
};

export default ServiceForm;
