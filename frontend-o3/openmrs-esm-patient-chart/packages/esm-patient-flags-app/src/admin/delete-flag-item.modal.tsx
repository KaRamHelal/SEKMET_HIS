import React, { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Button, InlineLoading, InlineNotification, ModalBody, ModalFooter, ModalHeader } from '@carbon/react';
import { getCoreTranslation, showSnackbar } from '@openmrs/esm-framework';
import { deleteFlagItem } from './flags-admin.resource';

interface DeleteFlagItemModalProps {
  closeModal: () => void;
  onDeleted: () => void;
  resource: 'flag' | 'priority' | 'tag';
  uuid: string;
  itemName: string;
}

const DeleteFlagItemModal: React.FC<DeleteFlagItemModalProps> = ({
  closeModal,
  onDeleted,
  resource,
  uuid,
  itemName,
}) => {
  const { t } = useTranslation();
  const [isDeleting, setIsDeleting] = useState(false);
  const [hasError, setHasError] = useState(false);

  const handleDelete = async () => {
    setIsDeleting(true);
    setHasError(false);
    try {
      await deleteFlagItem(resource, uuid);
      showSnackbar({ kind: 'success', title: t('deleted', 'Deleted'), subtitle: itemName });
      onDeleted();
      closeModal();
    } catch {
      setHasError(true);
      setIsDeleting(false);
    }
  };

  const explanation = {
    flag: t('deleteFlagExplanation', 'The flag disappears from every patient chart.'),
    priority: t('deletePriorityExplanation', 'Flags that use this priority keep working without a priority.'),
    tag: t('deleteTagExplanation', 'Flags that use this tag keep working without it.'),
  }[resource];

  return (
    <>
      <ModalHeader
        closeModal={closeModal}
        title={t('deleteConfirmation', 'Delete {{name}}?', { name: itemName })}
      />
      <ModalBody>
        <p>{explanation}</p>
        {hasError && (
          <InlineNotification
            kind="error"
            lowContrast
            hideCloseButton
            title={t('error', 'Error')}
            subtitle={t('deleteFailed', 'It could not be deleted. It may still be in use.')}
          />
        )}
      </ModalBody>
      <ModalFooter>
        <Button kind="secondary" onClick={closeModal}>
          {getCoreTranslation('cancel', 'Cancel')}
        </Button>
        <Button kind="danger" disabled={isDeleting} onClick={handleDelete}>
          {isDeleting ? <InlineLoading description={t('deleting', 'Deleting')} /> : t('delete', 'Delete')}
        </Button>
      </ModalFooter>
    </>
  );
};

export default DeleteFlagItemModal;
