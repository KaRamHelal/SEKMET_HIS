import React, { useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  Button,
  InlineLoading,
  InlineNotification,
  ModalBody,
  ModalFooter,
  ModalHeader,
  TextInput,
} from '@carbon/react';
import { getCoreTranslation, showSnackbar } from '@openmrs/esm-framework';
import { retireWard, type Ward } from './wards.resource';

interface RetireWardModalProps {
  closeModal: () => void;
  onRetired: () => void;
  ward: Ward;
}

const RetireWardModal: React.FC<RetireWardModalProps> = ({ closeModal, onRetired, ward }) => {
  const { t } = useTranslation();
  const [reason, setReason] = useState('');
  const [isRetiring, setIsRetiring] = useState(false);
  const [hasError, setHasError] = useState(false);

  const handleRetire = async () => {
    setIsRetiring(true);
    setHasError(false);
    try {
      await retireWard(ward.ward.uuid, reason.trim());
      showSnackbar({ kind: 'success', title: t('wardRetired', 'Ward retired'), subtitle: ward.ward.display });
      onRetired();
      closeModal();
    } catch {
      setHasError(true);
      setIsRetiring(false);
    }
  };

  return (
    <>
      <ModalHeader
        closeModal={closeModal}
        title={t('retireWardConfirmation', 'Retire the ward {{ward}}?', { ward: ward.ward.display })}
      />
      <ModalBody>
        <p>
          {t(
            'retireWardExplanation',
            'A retired ward is no longer offered for new admissions. Its history and beds are kept.',
          )}
        </p>
        <TextInput
          id="retireWardReason"
          labelText={t('reasonForRetiringWard', 'Reason for retiring the ward')}
          value={reason}
          onChange={(event) => setReason(event.target.value)}
        />
        {hasError && (
          <InlineNotification
            kind="error"
            lowContrast
            hideCloseButton
            title={t('error', 'Error')}
            subtitle={t('wardRetireFailed', 'The ward could not be retired. Try again.')}
          />
        )}
      </ModalBody>
      <ModalFooter>
        <Button kind="secondary" onClick={closeModal}>
          {getCoreTranslation('cancel', 'Cancel')}
        </Button>
        <Button kind="danger" disabled={!reason.trim() || isRetiring} onClick={handleRetire}>
          {isRetiring ? <InlineLoading description={t('retiring', 'Retiring...')} /> : t('retireWard', 'Retire ward')}
        </Button>
      </ModalFooter>
    </>
  );
};

export default RetireWardModal;
