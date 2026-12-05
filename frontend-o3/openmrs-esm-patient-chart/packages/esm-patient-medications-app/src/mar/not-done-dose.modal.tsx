import React, { useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  Modal,
  Form,
  FormGroup,
  Select,
  SelectItem,
  TextArea,
  InlineNotification,
  InlineLoading,
} from '@carbon/react';
import { showSnackbar, useSession } from '@openmrs/esm-framework';
import { type Order } from '@openmrs/esm-patient-common-lib';
import { MAR_NOT_DONE_REASONS, type MarRound } from './mar.types';
import { recordNotDone } from './mar.resource';
import styles from './mar-timeline.scss';

interface NotDoneDoseModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSuccess: () => void;
  patient: fhir.Patient;
  order: Order;
  round?: MarRound;
}

export const NotDoneDoseModal: React.FC<NotDoneDoseModalProps> = ({
  isOpen,
  onClose,
  onSuccess,
  patient,
  order,
  round,
}) => {
  const { t } = useTranslation();
  const session = useSession();

  const drugName = order.drug?.display || order.concept?.display || t('medication', 'Medication');
  const roundTimeLabel = round?.timeLabel || t('now', 'Now');

  const [reasonUuid, setReasonUuid] = useState<string>(MAR_NOT_DONE_REASONS[0].uuid);
  const [comment, setComment] = useState<string>('');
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

      await recordNotDone({
        patientUuid: patient.id,
        order,
        reasonUuid,
        comment: comment.trim() || undefined,
        providerUuid,
        locationUuid,
        encounterDatetime: round?.scheduledTime ? round.scheduledTime : new Date(),
      });

      showSnackbar({
        isLowContrast: true,
        kind: 'info',
        title: t('doseOmittedTitle', 'Dose Documented as Not Done'),
        subtitle: t('doseOmittedSubtitle', '{{drugName}} marked Not Done ({{roundTimeLabel}})', {
          drugName,
          roundTimeLabel,
        }),
      });

      onSuccess();
      onClose();
    } catch (err: any) {
      setErrorMessage(
        err?.message || t('errorRecordingNotDone', 'Failed to record non-administration encounter'),
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <Modal
      open={isOpen}
      onRequestClose={onClose}
      modalHeading={t('recordNotDoneModalHeading', 'Document Non-Administration (Not Done / Hold)')}
      modalLabel={t('clinicalOmissionNotice', 'Clinical Documentation')}
      primaryButtonText={t('recordNotDoneAction', 'Save Not Done')}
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

        <div className={styles.omissionSummaryCard}>
          <p>
            <strong>{t('medication', 'Medication')}:</strong> {drugName}
          </p>
          <p>
            <strong>{t('scheduledRound', 'Scheduled Round')}:</strong> {roundTimeLabel}
          </p>
        </div>

        <FormGroup legendText={t('nonAdministrationDetails', 'Reason for Holding or Not Administering')}>
          <Select
            id="not-done-reason-select"
            labelText={t('codedReason', 'Coded Clinical Reason')}
            value={reasonUuid}
            onChange={(e) => setReasonUuid(e.target.value)}
            className={styles.reasonSelect}
          >
            {MAR_NOT_DONE_REASONS.map((r) => (
              <SelectItem key={r.uuid} value={r.uuid} text={t(r.key, r.label)} />
            ))}
          </Select>

          <TextArea
            id="not-done-comment-input"
            labelText={t('narrativeCommentOptional', 'Clinical Narrative / Remarks (Optional)')}
            value={comment}
            onChange={(e) => setComment(e.target.value)}
            placeholder={t(
              'enterClinicalDetailsPlaceholder',
              'Enter additional clinical details (e.g. physician notified, vitals out of range, etc.)',
            )}
            rows={3}
            className={styles.commentTextArea}
          />
        </FormGroup>

        {isSubmitting && <InlineLoading description={t('savingRecord', 'Saving record...')} />}
      </Form>
    </Modal>
  );
};
