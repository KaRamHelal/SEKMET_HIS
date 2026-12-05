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
import { type Bed } from '../types';
import { deleteBed } from '../summary/summary.resource';

interface DeleteBedModalProps {
  closeModal: () => void;
  onDeleted: () => void;
  bed: Bed;
}

const DeleteBedModal: React.FC<DeleteBedModalProps> = ({ closeModal, onDeleted, bed }) => {
  const { t } = useTranslation();
  const [reason, setReason] = useState('');
  const [isDeleting, setIsDeleting] = useState(false);
  const [hasError, setHasError] = useState(false);

  const handleDelete = async () => {
    setIsDeleting(true);
    setHasError(false);
    try {
      await deleteBed({ bedUuid: bed.uuid, reason: reason.trim() });
      showSnackbar({ kind: 'success', title: t('bedDeleted', 'Bed deleted'), subtitle: bed.bedNumber });
      onDeleted();
      closeModal();
    } catch {
      setHasError(true);
      setIsDeleting(false);
    }
  };

  return (
    <>
      <ModalHeader closeModal={closeModal} title={t('deleteBedConfirmation', 'Delete the bed {{bed}}?', { bed: bed.bedNumber })} />
      <ModalBody>
        <p>{t('deleteBedExplanation', 'The bed leaves its ward layout and is no longer offered for admissions.')}</p>
        <TextInput
          id="deleteBedReason"
          labelText={t('reasonForDeletingBed', 'Reason for deleting the bed')}
          value={reason}
          onChange={(event) => setReason(event.target.value)}
        />
        {hasError && (
          <InlineNotification
            kind="error"
            lowContrast
            hideCloseButton
            title={t('error', 'Error')}
            subtitle={t('bedDeleteFailed', 'The bed could not be deleted. An occupied bed must be vacated first.')}
          />
        )}
      </ModalBody>
      <ModalFooter>
        <Button kind="secondary" onClick={closeModal}>
          {getCoreTranslation('cancel', 'Cancel')}
        </Button>
        <Button kind="danger" disabled={!reason.trim() || isDeleting} onClick={handleDelete}>
          {isDeleting ? <InlineLoading description={t('deleting', 'Deleting...')} /> : t('deleteBed', 'Delete bed')}
        </Button>
      </ModalFooter>
    </>
  );
};

export default DeleteBedModal;
