import React, { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  Button,
  Checkbox,
  ComboBox,
  Dropdown,
  InlineLoading,
  InlineNotification,
  ModalBody,
  ModalFooter,
  ModalHeader,
  Stack,
  TextInput,
} from '@carbon/react';
import { getCoreTranslation, showSnackbar } from '@openmrs/esm-framework';
import {
  isCoreMapping,
  metadataClasses,
  saveTermMapping,
  useMetadataDisplay,
  useMetadataOptions,
  type MetadataOption,
  type MetadataSource,
  type TermMapping,
} from './metadata-mapping.resource';
import { useMetadataClassLabel } from './metadata-class-label.hook';

interface TermMappingFormModalProps {
  closeModal: () => void;
  onSaved: () => void;
  sources: Array<MetadataSource>;
  mapping?: TermMapping;
}

const TermMappingFormModal: React.FC<TermMappingFormModalProps> = ({ closeModal, onSaved, sources, mapping }) => {
  const { t } = useTranslation();
  const classLabel = useMetadataClassLabel();
  const isEditing = Boolean(mapping);
  const [sourceUuid, setSourceUuid] = useState(mapping?.metadataSource?.uuid ?? '');
  const [code, setCode] = useState(mapping?.code ?? '');
  const [name, setName] = useState(mapping?.name ?? '');
  const [metadataClass, setMetadataClass] = useState(mapping?.metadataClass ?? metadataClasses[0].className);
  const [target, setTarget] = useState<MetadataOption>(null);
  const [removeTarget, setRemoveTarget] = useState(false);
  const [targetSearch, setTargetSearch] = useState('');
  const [confirmedCoreChange, setConfirmedCoreChange] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [hasError, setHasError] = useState(false);

  const { display: currentTargetDisplay } = useMetadataDisplay(mapping?.metadataClass, mapping?.metadataUuid);
  const { options, isLoading: isLoadingOptions } = useMetadataOptions(metadataClass, targetSearch);

  const classItems = useMemo(() => {
    const items = metadataClasses.map((metadataClass) => metadataClass.className);
    return mapping?.metadataClass && !items.includes(mapping.metadataClass) ? [mapping.metadataClass, ...items] : items;
  }, [mapping]);

  const selectedSource = sources.find((source) => source.uuid === sourceUuid);
  const isCore = isCoreMapping({
    code,
    metadataSource: selectedSource
      ? { uuid: selectedSource.uuid, display: selectedSource.name }
      : mapping?.metadataSource,
  });
  const targetUuid = removeTarget
    ? null
    : (target?.uuid ?? (metadataClass === mapping?.metadataClass ? mapping?.metadataUuid : null) ?? null);
  const targetChanged = isEditing && targetUuid !== mapping.metadataUuid;
  const needsConfirmation = isEditing && isCore && targetChanged && !confirmedCoreChange;
  const hasChanges =
    !isEditing ||
    targetChanged ||
    code.trim() !== mapping.code ||
    name.trim() !== (mapping.name ?? '') ||
    metadataClass !== mapping.metadataClass;
  const canSave =
    Boolean(sourceUuid && code.trim() && metadataClass) && hasChanges && !needsConfirmation && !isSaving;

  const handleSave = async () => {
    setIsSaving(true);
    setHasError(false);
    try {
      await saveTermMapping(
        {
          code: code.trim(),
          name: name.trim(),
          metadataClass,
          metadataUuid: targetUuid,
          ...(isEditing ? {} : { metadataSource: sourceUuid }),
        },
        mapping?.uuid,
      );
      showSnackbar({
        kind: 'success',
        title: isEditing ? t('mappingUpdated', 'Mapping updated') : t('mappingCreated', 'Mapping created'),
        subtitle: code.trim(),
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
        title={isEditing ? t('editMapping', 'Edit mapping') : t('addMapping', 'Add mapping')}
      />
      <ModalBody hasScrollingContent>
        <Stack gap={5}>
          <Dropdown
            id="mappingSource"
            titleText={t('mappingSource', 'Source')}
            label={t('chooseSource', 'Choose a source')}
            disabled={isEditing}
            items={sources}
            itemToString={(source: MetadataSource) => source?.name ?? ''}
            selectedItem={selectedSource ?? null}
            onChange={({ selectedItem }) => setSourceUuid(selectedItem?.uuid ?? '')}
          />
          <TextInput
            id="mappingCode"
            labelText={t('mappingCode', 'Code')}
            helperText={t(
              'mappingCodeHelper',
              'The name the system uses to look this mapping up, for example emr.primaryIdentifierType',
            )}
            value={code}
            onChange={(event) => setCode(event.target.value)}
          />
          <TextInput
            id="mappingName"
            labelText={t('mappingName', 'Name (optional)')}
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
          <Dropdown
            id="mappingClass"
            titleText={t('metadataType', 'Type')}
            label=""
            items={classItems}
            itemToString={(className: string) => (className ? classLabel(className) : '')}
            selectedItem={metadataClass}
            onChange={({ selectedItem }) => {
              setMetadataClass(selectedItem);
              setTarget(null);
            }}
          />
          <ComboBox
            id="mappingTarget"
            titleText={t('mappedTo', 'Mapped to')}
            placeholder={
              isEditing && currentTargetDisplay && metadataClass === mapping.metadataClass
                ? currentTargetDisplay
                : t('searchByName', 'Search by name')
            }
            items={options}
            itemToString={(option: MetadataOption) => option?.display ?? ''}
            selectedItem={target}
            onInputChange={(text) => setTargetSearch(text ?? '')}
            onChange={({ selectedItem }) => setTarget(selectedItem ?? null)}
            helperText={isLoadingOptions ? t('searching', 'Searching...') : undefined}
            disabled={removeTarget}
          />
          {isEditing && mapping.metadataUuid && (
            <Checkbox
              id="removeMappingTarget"
              labelText={t('removeMappedItem', 'Remove the mapped item')}
              checked={removeTarget}
              onChange={(_, { checked }) => setRemoveTarget(checked)}
            />
          )}
          {isEditing && isCore && targetChanged && (
            <InlineNotification
              kind="warning"
              lowContrast
              hideCloseButton
              title={t('coreMappingTitle', 'This mapping is used by core workflows')}
              subtitle={t(
                'coreMappingWarning',
                'Registration, visits and other everyday workflows read this mapping. Changing it changes what they use immediately.',
              )}
            />
          )}
          {isEditing && isCore && targetChanged && (
            <Checkbox
              id="confirmCoreMappingChange"
              labelText={t('confirmCoreMappingChange', 'I understand and want to change it')}
              checked={confirmedCoreChange}
              onChange={(_event, { checked }) => setConfirmedCoreChange(checked)}
            />
          )}
          {hasError && (
            <InlineNotification
              kind="error"
              lowContrast
              hideCloseButton
              title={t('error', 'Error')}
              subtitle={t(
                'mappingSaveFailed',
                'The mapping could not be saved. Check that the code is not already used in this source.',
              )}
            />
          )}
        </Stack>
      </ModalBody>
      <ModalFooter>
        <Button kind="secondary" onClick={closeModal}>
          {getCoreTranslation('cancel', 'Cancel')}
        </Button>
        <Button disabled={!canSave} onClick={handleSave}>
          {isSaving ? <InlineLoading description={t('saving', 'Saving...')} /> : t('save', 'Save')}
        </Button>
      </ModalFooter>
    </>
  );
};

export default TermMappingFormModal;
