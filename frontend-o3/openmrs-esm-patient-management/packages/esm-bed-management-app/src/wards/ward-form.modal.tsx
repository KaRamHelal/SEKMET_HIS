import React, { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Controller, useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import {
  Button,
  ComboBox,
  Form,
  InlineLoading,
  InlineNotification,
  ModalBody,
  ModalFooter,
  ModalHeader,
  NumberInput,
  Stack,
  TextArea,
  TextInput,
} from '@carbon/react';
import { getCoreTranslation, showSnackbar, useConfig } from '@openmrs/esm-framework';
import { type BedManagementConfig } from '../config-schema';
import {
  createWard,
  getBedLayoutSize,
  saveWardAttribute,
  setWardBedLayout,
  updateWardDetails,
  useAdmissionLocationTag,
  useParentLocationOptions,
  useRequiredLocationAttributeTypes,
  useWardAttributes,
  type Ward,
  type WardLocationOption,
} from './wards.resource';

const MAX_LAYOUT_SIZE = 50;

interface WardFormModalProps {
  closeModal: () => void;
  onSaved: () => void;
  ward?: Ward;
}

interface WardFormData {
  name: string;
  description: string;
  parentLocationUuid: string;
  rows: number;
  columns: number;
}

const WardFormModal: React.FC<WardFormModalProps> = ({ closeModal, onSaved, ward }) => {
  const { t } = useTranslation();
  const { admissionLocationTagName } = useConfig<BedManagementConfig>();
  const { admissionLocationTagUuid } = useAdmissionLocationTag(admissionLocationTagName);
  const { locations, isLoadingLocations } = useParentLocationOptions();
  const { attributeTypes, isLoadingAttributeTypes } = useRequiredLocationAttributeTypes();
  const { attributes: currentAttributes, isLoadingAttributes } = useWardAttributes(ward?.ward.uuid);
  // values typed for the required location attributes, keyed by attribute type uuid
  const [attributeValues, setAttributeValues] = useState<Record<string, string>>({});
  const [saveError, setSaveError] = useState<string>(null);
  const currentLayout = ward ? getBedLayoutSize(ward) : { rows: 0, columns: 0 };
  const isEditing = Boolean(ward);

  const schema = useMemo(
    () =>
      z.object({
        name: z
          .string()
          .trim()
          .min(1, t('wardNameRequired', 'Enter the ward name'))
          .max(255, t('wardNameTooLong', 'The ward name can have at most 255 characters')),
        description: z
          .string()
          .max(255, t('wardDescriptionTooLong', 'The description can have at most 255 characters')),
        parentLocationUuid: z.string(),
        rows: z.number().int().min(0).max(MAX_LAYOUT_SIZE),
        columns: z.number().int().min(0).max(MAX_LAYOUT_SIZE),
      }),
    [t],
  );

  const {
    control,
    handleSubmit,
    formState: { isDirty, isSubmitting },
  } = useForm<WardFormData>({
    mode: 'all',
    resolver: zodResolver(schema),
    defaultValues: {
      name: ward?.ward.name ?? '',
      description: ward?.ward.description ?? '',
      parentLocationUuid: ward?.ward.parentLocation?.uuid ?? '',
      rows: currentLayout.rows,
      columns: currentLayout.columns,
    },
  });

  const currentAttributeValue = (attributeTypeUuid: string) =>
    currentAttributes.find((attribute) => attribute.attributeType?.uuid === attributeTypeUuid)?.value ?? '';
  const attributeValue = (attributeTypeUuid: string) =>
    attributeValues[attributeTypeUuid] ?? currentAttributeValue(attributeTypeUuid);
  const attributesComplete = attributeTypes.every((type) => attributeValue(type.uuid).trim());
  const attributesChanged = attributeTypes.some(
    (type) => attributeValue(type.uuid).trim() !== currentAttributeValue(type.uuid),
  );

  // a ward cannot be its own parent
  const parentOptions = useMemo(
    () => locations.filter((location) => location.uuid !== ward?.ward.uuid),
    [locations, ward],
  );

  const onSubmit = async (formData: WardFormData) => {
    setSaveError(null);
    const details = {
      name: formData.name.trim(),
      description: formData.description,
      ...(formData.parentLocationUuid ? { parentLocationUuid: formData.parentLocationUuid } : {}),
    };
    const layoutChanged = formData.rows !== currentLayout.rows || formData.columns !== currentLayout.columns;
    const bedLayout = layoutChanged ? { row: formData.rows, column: formData.columns } : undefined;

    try {
      if (isEditing) {
        // required attributes first: OpenMRS validates them on every location save
        for (const type of attributeTypes) {
          const value = attributeValue(type.uuid).trim();
          if (value !== currentAttributeValue(type.uuid)) {
            const existing = currentAttributes.find((attribute) => attribute.attributeType?.uuid === type.uuid);
            await saveWardAttribute(ward.ward.uuid, type.uuid, value, existing);
          }
        }
        await updateWardDetails(ward.ward.uuid, details);
        if (bedLayout) {
          await setWardBedLayout(ward.ward.uuid, bedLayout);
        }
      } else {
        const created = await createWard(
          details,
          admissionLocationTagUuid,
          attributeTypes.map((type) => ({ attributeType: type.uuid, value: attributeValue(type.uuid).trim() })),
        );
        if (bedLayout && created?.data?.uuid) {
          await setWardBedLayout(created.data.uuid, bedLayout);
        }
      }
      showSnackbar({
        kind: 'success',
        title: isEditing ? t('wardUpdated', 'Ward updated') : t('wardCreated', 'Ward created'),
        subtitle: details.name,
      });
      onSaved();
      closeModal();
    } catch (error) {
      const serverMessage: string = error?.responseBody?.error?.message ?? '';
      setSaveError(
        serverMessage.includes('downsize')
          ? t(
              'cannotShrinkBedLayout',
              'The layout cannot be made smaller while beds occupy the rows or columns being removed. Move those beds first.',
            )
          : t('wardSaveFailed', 'The ward could not be saved. Check the details and try again.'),
      );
    }
  };

  return (
    <>
      <ModalHeader
        closeModal={closeModal}
        title={isEditing ? t('editWard', 'Edit ward') : t('addWard', 'Add ward')}
      />
      <ModalBody hasScrollingContent>
        <Form>
          <Stack gap={5}>
            <Controller
              name="name"
              control={control}
              render={({ field, fieldState }) => (
                <TextInput
                  id="wardName"
                  labelText={t('wardName', 'Ward name')}
                  invalid={Boolean(fieldState.error)}
                  invalidText={fieldState.error?.message}
                  {...field}
                />
              )}
            />
            <Controller
              name="description"
              control={control}
              render={({ field, fieldState }) => (
                <TextArea
                  id="wardDescription"
                  rows={2}
                  labelText={t('description', 'Description')}
                  invalid={Boolean(fieldState.error)}
                  invalidText={fieldState.error?.message}
                  {...field}
                />
              )}
            />
            {isLoadingAttributeTypes || isLoadingAttributes ? (
              <InlineLoading description={t('loading', 'Loading')} />
            ) : (
              attributeTypes.map((type) => (
                <TextInput
                  key={type.uuid}
                  id={`wardAttribute-${type.uuid}`}
                  labelText={type.display}
                  helperText={t('requiredForEveryLocation', 'Required for every location')}
                  value={attributeValue(type.uuid)}
                  onChange={(event) =>
                    setAttributeValues((values) => ({ ...values, [type.uuid]: event.target.value }))
                  }
                />
              ))
            )}
            <Controller
              name="parentLocationUuid"
              control={control}
              render={({ field }) =>
                isLoadingLocations ? (
                  <InlineLoading description={t('loadingLocations', 'Loading locations...')} />
                ) : (
                  <ComboBox
                    id="wardParentLocation"
                    titleText={t('parentLocation', 'Part of (department or facility)')}
                    placeholder={t('chooseLocation', 'Choose a location')}
                    items={parentOptions}
                    itemToString={(item: WardLocationOption) => item?.display ?? ''}
                    selectedItem={parentOptions.find((location) => location.uuid === field.value) ?? null}
                    onChange={({ selectedItem }) => field.onChange(selectedItem?.uuid ?? '')}
                  />
                )
              }
            />
            <p>{t('bedLayoutHelper', 'Bed layout: the grid of places where beds can be put in this ward.')}</p>
            <Controller
              name="rows"
              control={control}
              render={({ field, fieldState }) => (
                <NumberInput
                  id="wardLayoutRows"
                  label={t('layoutRows', 'Rows')}
                  min={0}
                  max={MAX_LAYOUT_SIZE}
                  value={field.value}
                  invalid={Boolean(fieldState.error)}
                  invalidText={t('layoutSizeRange', 'Enter a number from 0 to {{max}}', { max: MAX_LAYOUT_SIZE })}
                  onChange={(_event, { value }) => field.onChange(Number(value))}
                />
              )}
            />
            <Controller
              name="columns"
              control={control}
              render={({ field, fieldState }) => (
                <NumberInput
                  id="wardLayoutColumns"
                  label={t('layoutColumns', 'Columns')}
                  min={0}
                  max={MAX_LAYOUT_SIZE}
                  value={field.value}
                  invalid={Boolean(fieldState.error)}
                  invalidText={t('layoutSizeRange', 'Enter a number from 0 to {{max}}', { max: MAX_LAYOUT_SIZE })}
                  onChange={(_event, { value }) => field.onChange(Number(value))}
                />
              )}
            />
            {saveError && (
              <InlineNotification
                kind="error"
                lowContrast
                hideCloseButton
                title={t('error', 'Error')}
                subtitle={saveError}
              />
            )}
          </Stack>
        </Form>
      </ModalBody>
      <ModalFooter>
        <Button kind="secondary" onClick={closeModal}>
          {getCoreTranslation('cancel', 'Cancel')}
        </Button>
        <Button
          disabled={
            !(isDirty || attributesChanged) ||
            !attributesComplete ||
            (!isEditing && !admissionLocationTagUuid) ||
            isSubmitting
          }
          onClick={handleSubmit(onSubmit)}>
          {isSubmitting ? <InlineLoading description={t('saving', 'Saving')} /> : t('save', 'Save')}
        </Button>
      </ModalFooter>
    </>
  );
};

export default WardFormModal;
