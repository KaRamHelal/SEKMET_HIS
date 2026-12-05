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
import { saveTag, type FlagTag } from './flags-admin.resource';

interface TagFormModalProps {
  closeModal: () => void;
  onSaved: () => void;
  tag?: FlagTag;
}

const TagFormModal: React.FC<TagFormModalProps> = ({ closeModal, onSaved, tag }) => {
  const { t } = useTranslation();
  const [name, setName] = useState(tag?.name ?? '');
  const [isSaving, setIsSaving] = useState(false);
  const [hasError, setHasError] = useState(false);

  const handleSave = async () => {
    setIsSaving(true);
    setHasError(false);
    try {
      await saveTag(name.trim(), tag?.uuid);
      showSnackbar({
        kind: 'success',
        title: tag ? t('tagUpdated', 'Tag updated') : t('tagCreated', 'Tag created'),
        subtitle: name.trim(),
      });
      onSaved();
      closeModal();
    } catch {
      setHasError(true);
      setIsSaving(false);
    }
  };

  return (
    <>
      <ModalHeader closeModal={closeModal} title={tag ? t('editTag', 'Edit tag') : t('addTag', 'Add tag')} />
      <ModalBody>
        <TextInput
          id="flagTagName"
          labelText={t('tagName', 'Name')}
          helperText={t('tagNameHelper', 'Tags group flags, for example Allergy or Infection control')}
          value={name}
          onChange={(event) => setName(event.target.value)}
        />
        {hasError && (
          <InlineNotification
            kind="error"
            lowContrast
            hideCloseButton
            title={t('error', 'Error')}
            subtitle={t('tagSaveFailed', 'The tag could not be saved. Check that its name is not already used.')}
          />
        )}
      </ModalBody>
      <ModalFooter>
        <Button kind="secondary" onClick={closeModal}>
          {getCoreTranslation('cancel', 'Cancel')}
        </Button>
        <Button disabled={!name.trim() || isSaving} onClick={handleSave}>
          {isSaving ? <InlineLoading description={t('saving', 'Saving...')} /> : t('save', 'Save')}
        </Button>
      </ModalFooter>
    </>
  );
};

export default TagFormModal;
