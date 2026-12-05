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
import { retireMetadataItem } from './metadata-mapping.resource';

interface RetireMetadataItemModalProps {
  closeModal: () => void;
  onRetired: () => void;
  kind: 'source' | 'termmapping';
  uuid: string;
  display: string;
}

const RetireMetadataItemModal: React.FC<RetireMetadataItemModalProps> = ({
  closeModal,
  onRetired,
  kind,
  uuid,
  display,
}) => {
  const { t } = useTranslation();
  const [reason, setReason] = useState('');
  const [isRetiring, setIsRetiring] = useState(false);
  const [hasError, setHasError] = useState(false);

  const handleRetire = async () => {
    setIsRetiring(true);
    setHasError(false);
    try {
      await retireMetadataItem(kind, uuid, reason.trim());
      showSnackbar({ kind: 'success', title: t('retired', 'Retired'), subtitle: display });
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
        title={
          kind === 'source'
            ? t('retireSourceConfirmation', 'Retire the source {{name}}?', { name: display })
            : t('retireMappingConfirmation', 'Retire the mapping {{name}}?', { name: display })
        }
      />
      <ModalBody>
        <TextInput
          id="retireReason"
          labelText={t('reasonForRetiring', 'Reason for retiring')}
          value={reason}
          onChange={(event) => setReason(event.target.value)}
        />
        {hasError && (
          <InlineNotification
            kind="error"
            lowContrast
            hideCloseButton
            title={t('error', 'Error')}
            subtitle={t('retireFailed', 'It could not be retired. Try again.')}
          />
        )}
      </ModalBody>
      <ModalFooter>
        <Button kind="secondary" onClick={closeModal}>
          {getCoreTranslation('cancel', 'Cancel')}
        </Button>
        <Button kind="danger" disabled={!reason.trim() || isRetiring} onClick={handleRetire}>
          {isRetiring ? <InlineLoading description={t('retiring', 'Retiring...')} /> : t('retire', 'Retire')}
        </Button>
      </ModalFooter>
    </>
  );
};

export default RetireMetadataItemModal;
