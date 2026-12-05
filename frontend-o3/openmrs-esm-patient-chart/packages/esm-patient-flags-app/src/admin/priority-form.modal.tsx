import React, { useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  Button,
  Dropdown,
  InlineLoading,
  InlineNotification,
  ModalBody,
  ModalFooter,
  ModalHeader,
  NumberInput,
  Stack,
  Tag,
  TextInput,
} from '@carbon/react';
import { getCoreTranslation, showSnackbar } from '@openmrs/esm-framework';
import { carbonTagColors, type CarbonTagColor } from '../config-schema';
import { savePriority, type FlagPriority } from './flags-admin.resource';

interface PriorityFormModalProps {
  closeModal: () => void;
  onSaved: () => void;
  priority?: FlagPriority;
}

const colorChoices = carbonTagColors.filter((color) => color !== 'outline');

const PriorityFormModal: React.FC<PriorityFormModalProps> = ({ closeModal, onSaved, priority }) => {
  const { t } = useTranslation();
  const [name, setName] = useState(priority?.name ?? '');
  const [rank, setRank] = useState<number>(priority?.rank ?? 1);
  const [color, setColor] = useState<CarbonTagColor>(
    carbonTagColors.includes(priority?.style as CarbonTagColor) ? (priority.style as CarbonTagColor) : 'red',
  );
  const [isSaving, setIsSaving] = useState(false);
  const [hasError, setHasError] = useState(false);

  const colorLabels: Partial<Record<CarbonTagColor, string>> = {
    red: t('colorRed', 'Red'),
    magenta: t('colorMagenta', 'Magenta'),
    purple: t('colorPurple', 'Purple'),
    blue: t('colorBlue', 'Blue'),
    cyan: t('colorCyan', 'Cyan'),
    teal: t('colorTeal', 'Teal'),
    green: t('colorGreen', 'Green'),
    gray: t('colorGray', 'Gray'),
    'cool-gray': t('colorCoolGray', 'Cool gray'),
    'warm-gray': t('colorWarmGray', 'Warm gray'),
    'high-contrast': t('colorHighContrast', 'Black'),
  };
  const colorLabel = (value: CarbonTagColor) => colorLabels[value] ?? value;

  const handleSave = async () => {
    setIsSaving(true);
    setHasError(false);
    try {
      await savePriority({ name: name.trim(), rank, style: color }, priority?.uuid);
      showSnackbar({
        kind: 'success',
        title: priority ? t('priorityUpdated', 'Priority updated') : t('priorityCreated', 'Priority created'),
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
        title={priority ? t('editPriority', 'Edit priority') : t('addPriority', 'Add priority')}
      />
      <ModalBody>
        <Stack gap={5}>
          <TextInput
            id="priorityName"
            labelText={t('priorityName', 'Name')}
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
          <NumberInput
            id="priorityRank"
            label={t('rank', 'Order (1 is shown first)')}
            min={1}
            value={rank}
            onChange={(_event, { value }) => setRank(Number(value))}
          />
          <Dropdown
            id="priorityColor"
            titleText={t('color', 'Colour')}
            label=""
            items={colorChoices}
            itemToString={(value: CarbonTagColor) => (value ? colorLabel(value) : '')}
            selectedItem={color}
            onChange={({ selectedItem }) => setColor(selectedItem)}
          />
          <div>
            <Tag type={color}>{name || t('preview', 'Preview')}</Tag>
          </div>
          {hasError && (
            <InlineNotification
              kind="error"
              lowContrast
              hideCloseButton
              title={t('error', 'Error')}
              subtitle={t(
                'prioritySaveFailed',
                'The priority could not be saved. Check that its name is not already used.',
              )}
            />
          )}
        </Stack>
      </ModalBody>
      <ModalFooter>
        <Button kind="secondary" onClick={closeModal}>
          {getCoreTranslation('cancel', 'Cancel')}
        </Button>
        <Button disabled={!name.trim() || !(rank > 0) || isSaving} onClick={handleSave}>
          {isSaving ? <InlineLoading description={t('saving', 'Saving...')} /> : t('save', 'Save')}
        </Button>
      </ModalFooter>
    </>
  );
};

export default PriorityFormModal;
