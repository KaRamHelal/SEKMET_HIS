import React, { useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  Button,
  InlineLoading,
  InlineNotification,
  ModalBody,
  ModalFooter,
  ModalHeader,
  Stack,
  TextArea,
  TextInput,
} from '@carbon/react';
import { getCoreTranslation, showSnackbar } from '@openmrs/esm-framework';
import { saveMetadataSource, type MetadataSource } from './metadata-mapping.resource';

interface MetadataSourceFormModalProps {
  closeModal: () => void;
  onSaved: () => void;
  source?: MetadataSource;
}

const MetadataSourceFormModal: React.FC<MetadataSourceFormModalProps> = ({ closeModal, onSaved, source }) => {
  const { t } = useTranslation();
  const [name, setName] = useState(source?.name ?? '');
  const [description, setDescription] = useState(source?.description ?? '');
  const [isSaving, setIsSaving] = useState(false);
  const [hasError, setHasError] = useState(false);

  const handleSave = async () => {
    setIsSaving(true);
    setHasError(false);
    try {
      await saveMetadataSource({ name: name.trim(), description }, source?.uuid);
      showSnackbar({
        kind: 'success',
        title: source ? t('sourceUpdated', 'Source updated') : t('sourceCreated', 'Source created'),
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
      <ModalHeader
        closeModal={closeModal}
        title={source ? t('editSource', 'Edit source') : t('addSource', 'Add source')}
      />
      <ModalBody>
        <Stack gap={5}>
          <TextInput
            id="sourceName"
            labelText={t('sourceName', 'Name')}
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
          <TextArea
            id="sourceDescription"
            rows={2}
            labelText={t('description', 'Description')}
            value={description}
            onChange={(event) => setDescription(event.target.value)}
          />
          {hasError && (
            <InlineNotification
              kind="error"
              lowContrast
              hideCloseButton
              title={t('error', 'Error')}
              subtitle={t('sourceSaveFailed', 'The source could not be saved. Check that the name is not already used.')}
            />
          )}
        </Stack>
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

export default MetadataSourceFormModal;
