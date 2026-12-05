import React, { useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  Modal,
  Form,
  FormGroup,
  TextInput,
  Select,
  SelectItem,
  InlineNotification,
  InlineLoading,
} from '@carbon/react';
import { showNotification, showSnackbar, useSession } from '@openmrs/esm-framework';
import { type Order } from '@openmrs/esm-patient-common-lib';
import { MAR_DOSE_UNITS, type MarRound } from './mar.types';
import { administerDose } from './mar.resource';
import styles from './mar-timeline.scss';

interface AdministerDoseModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSuccess: () => void;
  patient: fhir.Patient;
  order: Order;
  round?: MarRound;
}

export const AdministerDoseModal: React.FC<AdministerDoseModalProps> = ({
  isOpen,
  onClose,
  onSuccess,
  patient,
  order,
  round,
}) => {
  const { t } = useTranslation();
  const session = useSession();

  const patientName = patient?.name?.[0]
    ? `${patient.name[0].given?.join(' ') ?? ''} ${patient.name[0].family ?? ''}`.trim()
    : t('patient', 'Patient');

  const drugName = order.drug?.display || order.concept?.display || t('medication', 'Medication');
  const prescribedDose = order.dose != null ? String(order.dose) : '';
  const prescribedRoute = order.route?.display || t('asDirected', 'As directed');
  const scheduledTimeLabel = round?.timeLabel || t('now', 'Now (On-demand / PRN)');

  const [dose, setDose] = useState<string>(prescribedDose);
  const [doseUnitUuid, setDoseUnitUuid] = useState<string>(
    order.doseUnits?.uuid || MAR_DOSE_UNITS[0].uuid,
  );
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSubmitting(true);
    setErrorMessage(null);

    try {
      const providerUuid =
        session?.currentProvider?.uuid ||
        session?.user?.person?.uuid;

      const locationUuid = session?.sessionLocation?.uuid;

      await administerDose({
        patientUuid: patient.id,
        order,
        dose: dose ? parseFloat(dose) : undefined,
        doseUnitUuid: doseUnitUuid || undefined,
        providerUuid,
        locationUuid,
        encounterDatetime: round?.scheduledTime ? round.scheduledTime : new Date(),
      });

      showSnackbar({
        isLowContrast: true,
        kind: 'success',
        title: t('administrationRecorded', 'Administration Recorded'),
        subtitle: t(
          'doseAdministeredSuccessfully',
          '{{drugName}} documented as completed for {{patientName}}',
          { drugName, patientName },
        ),
      });

      onSuccess();
      onClose();
    } catch (err: any) {
      setErrorMessage(
        err?.message ||
          t('errorAdministeringDose', 'Failed to record medication administration encounter'),
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <Modal
      open={isOpen}
      onRequestClose={onClose}
      modalHeading={t('administerMedicationModalTitle', 'Bedside Medication Administration')}
      modalLabel={t('fiveRightsVerification', '5 Rights Safety Check')}
      primaryButtonText={t('confirmAndAdminister', 'Confirm & Administer')}
      secondaryButtonText={t('cancel', 'Cancel')}
      onRequestSubmit={handleSubmit}
      primaryButtonDisabled={isSubmitting}
      className={styles.marModal}
    >
      <Form onSubmit={handleSubmit}>
        {errorMessage && (
          <InlineNotification
            kind="error"
            title={t('error', 'Error')}
            subtitle={errorMessage}
            lowContrast
            className={styles.formNotification}
          />
        )}

        <div className={styles.fiveRightsCard}>
          <h5 className={styles.fiveRightsTitle}>
            {t('verifyFiveRights', 'Verify 5 Rights Before Administration')}
          </h5>
          <div className={styles.rightsGrid}>
            <div className={styles.rightItem}>
              <span className={styles.rightLabel}>{t('rightPatient', '1. Right Patient:')}</span>
              <strong className={styles.rightValue}>{patientName}</strong>
            </div>
            <div className={styles.rightItem}>
              <span className={styles.rightLabel}>{t('rightDrug', '2. Right Drug:')}</span>
              <strong className={styles.rightValue}>{drugName}</strong>
            </div>
            <div className={styles.rightItem}>
              <span className={styles.rightLabel}>{t('rightDose', '3. Prescribed Dose:')}</span>
              <strong className={styles.rightValue}>
                {order.dose != null ? `${order.dose} ${order.doseUnits?.display || ''}` : t('asDirected', 'As directed')}
              </strong>
            </div>
            <div className={styles.rightItem}>
              <span className={styles.rightLabel}>{t('rightRoute', '4. Right Route:')}</span>
              <strong className={styles.rightValue}>{prescribedRoute}</strong>
            </div>
            <div className={styles.rightItem}>
              <span className={styles.rightLabel}>{t('rightTime', '5. Scheduled Time:')}</span>
              <strong className={styles.rightValue}>{scheduledTimeLabel}</strong>
            </div>
          </div>
        </div>

        <FormGroup legendText={t('actualDoseAdministered', 'Actual Dose Administered')}>
          <div className={styles.doseInputRow}>
            <TextInput
              id="administer-dose-input"
              labelText={t('doseAmount', 'Dose Amount')}
              value={dose}
              onChange={(e) => setDose(e.target.value)}
              placeholder={t('dosePlaceholder', 'e.g. 500')}
              type="number"
              step="any"
              className={styles.doseField}
            />
            <Select
              id="administer-dose-unit-select"
              labelText={t('doseUnit', 'Unit')}
              value={doseUnitUuid}
              onChange={(e) => setDoseUnitUuid(e.target.value)}
              className={styles.unitField}
            >
              {MAR_DOSE_UNITS.map((u) => (
                <SelectItem key={u.uuid} value={u.uuid} text={t(u.name, u.label)} />
              ))}
            </Select>
          </div>
        </FormGroup>

        {isSubmitting && <InlineLoading description={t('savingAdministration', 'Recording administration...')} />}
      </Form>
    </Modal>
  );
};
