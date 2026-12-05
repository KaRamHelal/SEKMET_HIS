import React, { useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  Modal,
  Form,
  TextInput,
  InlineNotification,
  InlineLoading,
} from '@carbon/react';
import { showSnackbar } from '@openmrs/esm-framework';
import { type MarRound } from './mar.types';
import { voidAdministration } from './mar.resource';
import styles from './mar-timeline.scss';

interface VoidAdministrationModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSuccess: () => void;
  round: MarRound;
  drugName: string;
}

export const VoidAdministrationModal: React.FC<VoidAdministrationModalProps> = ({
  isOpen,
  onClose,
  onSuccess,
  round,
  drugName,
}) => {
  const { t } = useTranslation();
  const [reason, setReason] = useState<string>('');
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const encounterUuid = round.administrationEncounter?.uuid;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!encounterUuid) return;
    if (!reason.trim()) {
      setErrorMessage(t('voidReasonRequired', 'A clinical reason is required to void this record'));
      return;
    }

    setIsSubmitting(true);
    setErrorMessage(null);

    try {
      await voidAdministration(encounterUuid, reason.trim());

      showSnackbar({
        isLowContrast: true,
        kind: 'warning',
        title: t('administrationVoided', 'Administration Voided'),
        subtitle: t('administrationVoidedSuccess', 'Documentation for {{drugName}} was voided', {
          drugName,
        }),
      });

      onSuccess();
      onClose();
    } catch (err: any) {
      setErrorMessage(
        err?.message || t('errorVoidingAdministration', 'Failed to void medication administration'),
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <Modal
      open={isOpen}
      onRequestClose={onClose}
      modalHeading={t('voidAdministrationModalHeading', 'Void Medication Administration')}
      modalLabel={t('clinicalAuditCorrection', 'Clinical Correction')}
      primaryButtonText={t('confirmVoid', 'Confirm Void')}
      secondaryButtonText={t('cancel', 'Cancel')}
      onRequestSubmit={handleSubmit}
      primaryButtonDisabled={isSubmitting || !reason.trim()}
      danger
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

        <p className={styles.voidWarningText}>
          {t(
            'voidExplanation',
            'Voiding removes this administration from active clinical calculations. The historical record and reason will be retained in native audit logs.',
          )}
        </p>

        <div className={styles.omissionSummaryCard}>
          <p>
            <strong>{t('medication', 'Medication')}:</strong> {drugName}
          </p>
          <p>
            <strong>{t('documentedAt', 'Documented At')}:</strong>{' '}
            {round.administeredTime ? new Date(round.administeredTime).toLocaleString() : round.timeLabel}
          </p>
          {round.administeringClinician && (
            <p>
              <strong>{t('clinician', 'Clinician')}:</strong> {round.administeringClinician}
            </p>
          )}
        </div>

        <TextInput
          id="void-reason-input"
          labelText={t('reasonForVoiding', 'Reason for Voiding (Mandatory)')}
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          placeholder={t('voidReasonPlaceholder', 'e.g. Documented on wrong patient chart, dose error')}
          required
        />

        {isSubmitting && <InlineLoading description={t('voidingRecord', 'Voiding record...')} />}
      </Form>
    </Modal>
  );
};
