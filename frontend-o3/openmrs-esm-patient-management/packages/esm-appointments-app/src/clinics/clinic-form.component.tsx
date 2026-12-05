import React, { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Button, ButtonSet, Checkbox, Dropdown, InlineLoading, Stack, TextInput, Tile } from '@carbon/react';
import { showSnackbar } from '@openmrs/esm-framework';
import {
  createClinic,
  createClinicQueue,
  renameClinic,
  retireClinic,
  useClinicDetails,
  useConsultationServices,
  type ConsultationService,
} from './clinics.resource';
import styles from './clinics.scss';

interface ClinicFormProps {
  /** The clinic to rename or retire; absent when adding a clinic. */
  clinicUuid?: string;
  onDone: (clinicUuid?: string) => void;
  onCancel: () => void;
}

const errorMessage = (error) => error?.responseBody?.error?.message ?? error?.message ?? '';

/** Adds, renames or retires a bedless clinic under the general Outpatient Clinic. */
const ClinicForm: React.FC<ClinicFormProps> = ({ clinicUuid, onDone, onCancel }) => {
  const { t } = useTranslation();
  const { clinic, arabicName: arabicAttribute, isLoading } = useClinicDetails(clinicUuid);
  const { consultations } = useConsultationServices();
  const [name, setName] = useState('');
  const [arabicName, setArabicName] = useState('');
  const [addQueue, setAddQueue] = useState(true);
  const [consultation, setConsultation] = useState<ConsultationService | null>(null);
  const [isSaving, setIsSaving] = useState(false);

  useEffect(() => {
    setName(clinic?.name ?? '');
    setArabicName(arabicAttribute?.value ?? '');
  }, [clinic, arabicAttribute]);

  const isNew = !clinicUuid;
  const missingQueueService = isNew && addQueue && !consultation;
  const canSave = name.trim() && arabicName.trim() && !missingQueueService && !isSaving;

  const handleSave = async () => {
    setIsSaving(true);
    try {
      if (isNew) {
        const createdUuid = await createClinic(name.trim(), arabicName.trim());
        if (addQueue && consultation) {
          await createClinicQueue(createdUuid, consultation);
        }
        showSnackbar({ kind: 'success', title: t('clinicAdded', 'Clinic added'), subtitle: name.trim() });
        onDone(createdUuid);
      } else {
        await renameClinic(clinicUuid, name.trim(), arabicName.trim(), arabicAttribute?.uuid);
        showSnackbar({ kind: 'success', title: t('clinicSaved', 'Clinic saved'), subtitle: name.trim() });
        onDone(clinicUuid);
      }
    } catch (error) {
      showSnackbar({ kind: 'error', title: t('clinicSaveFailed', 'The clinic could not be saved'), subtitle: errorMessage(error) });
    } finally {
      setIsSaving(false);
    }
  };

  const handleRetire = async () => {
    setIsSaving(true);
    try {
      await retireClinic(clinicUuid, t('clinicRetiredReason', 'Clinic closed'));
      showSnackbar({ kind: 'success', title: t('clinicRetired', 'Clinic retired'), subtitle: clinic?.name });
      onDone(undefined);
    } catch (error) {
      showSnackbar({ kind: 'error', title: t('clinicRetireFailed', 'The clinic could not be retired'), subtitle: errorMessage(error) });
    } finally {
      setIsSaving(false);
    }
  };

  if (!isNew && isLoading) {
    return <InlineLoading description={t('loading', 'Loading') + '...'} />;
  }

  return (
    <Tile className={styles.panel}>
      <Stack gap={5}>
        <h4 className={styles.panelTitle}>{isNew ? t('addClinic', 'Add clinic') : t('editClinic', 'Edit clinic')}</h4>
        <TextInput
          id="clinicName"
          labelText={t('clinicNameEnglish', 'Clinic name (English)')}
          value={name}
          onChange={(event) => setName(event.target.value)}
        />
        <TextInput
          id="clinicNameArabic"
          dir="rtl"
          labelText={t('clinicNameArabic', 'Clinic name (Arabic)')}
          value={arabicName}
          onChange={(event) => setArabicName(event.target.value)}
        />
        {isNew && (
          <>
            <Checkbox
              id="clinicAddQueue"
              labelText={t('clinicAddQueue', 'Create a walk-in queue for this clinic')}
              checked={addQueue}
              onChange={(_, { checked }) => setAddQueue(checked)}
            />
            {addQueue && (
              <Dropdown
                id="clinicQueueService"
                titleText={t('clinicQueueService', 'Consultation charged at check-in')}
                label={t('selectConsultation', 'Select a consultation')}
                items={consultations}
                itemToString={(item: ConsultationService) => item?.display ?? ''}
                selectedItem={consultation}
                onChange={({ selectedItem }) => setConsultation(selectedItem)}
                helperText={t(
                  'clinicQueueServiceHelp',
                  'A new specialty needs its consultation and price set up first; ask the system administrator.',
                )}
              />
            )}
          </>
        )}
        <ButtonSet className={styles.panelButtons}>
          {!isNew && (
            <Button kind="danger--ghost" size="sm" disabled={isSaving} onClick={handleRetire}>
              {t('retireClinic', 'Retire clinic')}
            </Button>
          )}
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

export default ClinicForm;
