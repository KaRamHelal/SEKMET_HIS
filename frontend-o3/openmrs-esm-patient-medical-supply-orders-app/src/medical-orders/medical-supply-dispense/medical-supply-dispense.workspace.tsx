import React, { useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Controller, FormProvider, useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import {
  Button,
  ButtonSet,
  Dropdown,
  Form,
  InlineLoading,
  InlineNotification,
  NumberInput,
  Stack,
  Tile,
} from '@carbon/react';
import {
  formatDatetime,
  parseDate,
  ResponsiveWrapper,
  showSnackbar,
  useSession,
  Workspace2,
} from '@openmrs/esm-framework';
import type { PatientWorkspace2DefinitionProps } from '@openmrs/esm-patient-common-lib';
import {
  createMedicalSupplyDispensePayload,
  desiredMedicalSupplyQuantity,
  hasValidMedicalSupplyDispenseLineage,
  maximumMedicalSupplyQuantity,
  saveMedicalSupplyDispense,
  useMedicalSupplyDispenses,
} from '../resources';
import {
  medicalSupplyDispenseStatuses,
  type MedicalSupplyDispense,
  type MedicalSupplyDispenseStatus,
  type MedicalSupplyDispenseWorkspaceProps,
} from '../types';
import styles from './medical-supply-dispense.scss';

const createSchema = (
  t: (key: string, fallback: string, options?: Record<string, unknown>) => string,
  maximumQuantity: number,
  isCorrection: boolean,
) =>
  z.object({
    quantity: z
      .number({
        required_error: t('fulfilledQuantityRequired', 'Fulfilled quantity is required'),
        invalid_type_error: t('fulfilledQuantityInvalid', 'Fulfilled quantity must be a number'),
      })
      .finite(t('fulfilledQuantityInvalid', 'Fulfilled quantity must be a number'))
      .min(
        isCorrection ? 0 : Number.MIN_VALUE,
        isCorrection
          ? t('fulfilledQuantityNonNegative', 'Fulfilled quantity cannot be negative')
          : t('fulfilledQuantityPositive', 'A new fulfillment must have a quantity greater than zero'),
      )
      .max(
        maximumQuantity,
        t('fulfilledQuantityMaximum', 'Fulfilled quantity cannot exceed {{maximum}}', {
          maximum: maximumQuantity,
        }),
      ),
    status: z.enum(medicalSupplyDispenseStatuses),
  });

type MedicalSupplyDispenseForm = z.infer<ReturnType<typeof createSchema>>;

const MedicalSupplyDispenseWorkspace: React.FC<
  PatientWorkspace2DefinitionProps<MedicalSupplyDispenseWorkspaceProps, object>
> = ({ closeWorkspace, groupProps: { patientUuid }, workspaceProps: { orderItem } }) => {
  const { t } = useTranslation();
  const session = useSession();
  const sessionLocationUuid = session?.sessionLocation?.uuid;
  const userUuid = session?.user?.uuid;
  const { dispenses, error, isLoading, mutate } = useMedicalSupplyDispenses(orderItem.uuid);
  const [selectedDispense, setSelectedDispense] = useState<MedicalSupplyDispense>();

  const statusLabels = useMemo<Record<MedicalSupplyDispenseStatus, string>>(
    () => ({
      PREPARATION: t('fulfillmentStatusPreparation', 'Preparation'),
      IN_PROGRESS: t('fulfillmentStatusInProgress', 'In progress'),
      DECLINED: t('fulfillmentStatusDeclined', 'Declined'),
      ON_HOLD: t('fulfillmentStatusOnHold', 'On hold'),
      STOPPED: t('fulfillmentStatusStopped', 'Stopped'),
      COMPLETED: t('fulfillmentStatusCompleted', 'Completed'),
    }),
    [t],
  );

  const hasCompleteOrderContext = Boolean(
    patientUuid &&
      orderItem.uuid &&
      orderItem.encounter?.uuid &&
      orderItem.concept?.uuid &&
      orderItem.quantityUnits?.uuid &&
      typeof orderItem.quantity === 'number' &&
      Number.isFinite(orderItem.quantity) &&
      orderItem.quantity >= 0 &&
      sessionLocationUuid &&
      userUuid,
  );
  const hasValidLineage = useMemo(
    () => hasValidMedicalSupplyDispenseLineage(orderItem, patientUuid, dispenses),
    [dispenses, orderItem, patientUuid],
  );
  const maximumQuantity = useMemo(() => {
    try {
      return maximumMedicalSupplyQuantity(orderItem.quantity, dispenses, selectedDispense?.uuid);
    } catch {
      return 0;
    }
  }, [dispenses, orderItem.quantity, selectedDispense?.uuid]);
  const totalFulfilled = useMemo(() => {
    try {
      return dispenses.reduce((total, dispense) => total + desiredMedicalSupplyQuantity(dispense), 0);
    } catch {
      return 0;
    }
  }, [dispenses]);
  const schema = useMemo(
    () => createSchema(t, maximumQuantity, Boolean(selectedDispense)),
    [maximumQuantity, selectedDispense, t],
  );
  const form = useForm<MedicalSupplyDispenseForm>({
    mode: 'all',
    resolver: zodResolver(schema),
    defaultValues: {
      quantity: maximumQuantity,
      status: 'COMPLETED',
    },
  });
  const {
    control,
    handleSubmit,
    reset,
    formState: { errors, isDirty, isSubmitting },
  } = form;

  useEffect(() => {
    reset({
      quantity: selectedDispense?.quantity ?? maximumQuantity,
      status: selectedDispense?.status ?? 'COMPLETED',
    });
  }, [maximumQuantity, reset, selectedDispense]);

  const startNewPartial = () => setSelectedDispense(undefined);

  const onSubmit = async ({ quantity, status }: MedicalSupplyDispenseForm) => {
    if (!hasCompleteOrderContext || !hasValidLineage || !sessionLocationUuid || !userUuid) {
      return;
    }
    try {
      if (selectedDispense) {
        await saveMedicalSupplyDispense({ quantity, status }, selectedDispense.uuid);
      } else {
        await saveMedicalSupplyDispense(
          createMedicalSupplyDispensePayload({
            order: orderItem,
            patientUuid,
            locationUuid: sessionLocationUuid,
            dispenserUuid: userUuid,
            quantity,
            status,
            dateDispensed: new Date(),
          }),
        );
      }
      await mutate();
      showSnackbar({
        kind: 'success',
        title: selectedDispense
          ? t('medicalSupplyFulfillmentCorrected', 'Medical supply fulfillment corrected')
          : t('medicalSupplyFulfillmentRecorded', 'Medical supply fulfillment recorded'),
        subtitle: t(
          'medicalSupplyFulfillmentPropagation',
          'The clinical fact was saved. The existing integration applies its inventory effect asynchronously.',
        ),
      });
      closeWorkspace({ discardUnsavedChanges: true });
    } catch (saveError) {
      showSnackbar({
        kind: 'error',
        title: t('medicalSupplyFulfillmentSaveError', 'Unable to save medical supply fulfillment'),
        subtitle: saveError instanceof Error ? saveError.message : undefined,
      });
    }
  };

  const blocked = !hasCompleteOrderContext || !hasValidLineage;

  return (
    <Workspace2
      title={
        selectedDispense
          ? t('correctMedicalSupplyFulfillment', 'Correct medical supply fulfillment')
          : t('recordMedicalSupplyFulfillment', 'Record medical supply fulfillment')
      }
      hasUnsavedChanges={isDirty}
    >
      <FormProvider {...form}>
        <Form className={styles.form} onSubmit={handleSubmit(onSubmit)}>
          <Stack gap={5} className={styles.content}>
            <InlineNotification
              hideCloseButton
              kind="info"
              lowContrast
              title={t('clinicalFulfillmentOwner', 'Clinical fulfillment fact')}
              subtitle={t(
                'clinicalFulfillmentOwnerDescription',
                'Record only the cumulative patient-consumption fact here. The authoritative inventory system owns stock, lots, FEFO selection, moves and returns.',
              )}
            />

            {isLoading && <InlineLoading description={t('loadingFulfillmentFacts', 'Loading fulfillment facts')} />}
            {error && (
              <InlineNotification
                hideCloseButton
                kind="error"
                lowContrast
                title={t('fulfillmentFactsUnavailable', 'Fulfillment facts are unavailable')}
                subtitle={t(
                  'fulfillmentFactsUnavailableDescription',
                  'No fulfillment can be recorded until the order-scoped clinical facts load successfully.',
                )}
              />
            )}
            {!error && !isLoading && blocked && (
              <InlineNotification
                hideCloseButton
                kind="error"
                lowContrast
                title={t('fulfillmentIntegrityError', 'Fulfillment context is invalid')}
                subtitle={t(
                  'fulfillmentIntegrityErrorDescription',
                  'The order, patient, encounter, unit, location or existing fulfillment lineage is incomplete or inconsistent.',
                )}
              />
            )}

            <Tile>
              <Stack gap={3}>
                <div>
                  <strong>{t('orderedQuantity', 'Ordered quantity')}</strong>: {orderItem.quantity ?? '—'}{' '}
                  {orderItem.quantityUnits?.display}
                </div>
                <div>
                  <strong>{t('effectiveFulfilledQuantity', 'Effective fulfilled quantity')}</strong>:{' '}
                  {totalFulfilled} {orderItem.quantityUnits?.display}
                </div>
                <div>
                  <strong>{t('maximumForThisFact', 'Maximum for this fact')}</strong>: {maximumQuantity}{' '}
                  {orderItem.quantityUnits?.display}
                </div>
              </Stack>
            </Tile>

            {!selectedDispense && maximumQuantity === 0 && !blocked && (
              <InlineNotification
                hideCloseButton
                kind="warning"
                lowContrast
                title={t('noRemainingSupplyQuantity', 'No quantity remains for another partial fulfillment')}
                subtitle={t(
                  'correctExistingFulfillmentInstead',
                  'Correct an existing fact if patient consumption or a return needs to be recorded.',
                )}
              />
            )}

            <ResponsiveWrapper>
              <Controller
                name="quantity"
                control={control}
                render={({ field }) => (
                  <NumberInput
                    allowEmpty
                    disableWheel
                    hideSteppers
                    id="medical-supply-fulfilled-quantity"
                    invalid={Boolean(errors.quantity)}
                    invalidText={errors.quantity?.message}
                    label={t('cumulativeFulfilledQuantity', 'Cumulative fulfilled quantity')}
                    max={maximumQuantity}
                    min={selectedDispense ? 0 : Number.MIN_VALUE}
                    onBlur={field.onBlur}
                    onChange={(_event, { value }) => field.onChange(value === '' ? undefined : Number(value))}
                    ref={field.ref}
                    step={0.01}
                    value={field.value ?? ''}
                  />
                )}
              />
            </ResponsiveWrapper>

            <ResponsiveWrapper>
              <Controller
                name="status"
                control={control}
                render={({ field }) => (
                  <Dropdown
                    id="medical-supply-fulfillment-status"
                    invalid={Boolean(errors.status)}
                    invalidText={errors.status?.message}
                    items={[...medicalSupplyDispenseStatuses]}
                    itemToString={(status) => (status ? statusLabels[status] : '')}
                    label={t('selectFulfillmentStatus', 'Select fulfillment status')}
                    onChange={({ selectedItem }) => field.onChange(selectedItem)}
                    selectedItem={field.value}
                    titleText={t('fulfillmentStatus', 'Fulfillment status')}
                  />
                )}
              />
            </ResponsiveWrapper>

            <p className={styles.helpText}>
              {t(
                'fulfillmentCorrectionHelp',
                'Reducing an existing cumulative quantity records a versioned clinical correction that becomes a linked stock return through the existing integration. Do not delete a fulfillment fact.',
              )}
            </p>

            <section aria-labelledby="medical-supply-fulfillment-history">
              <div className={styles.historyHeader}>
                <h3 id="medical-supply-fulfillment-history">
                  {t('fulfillmentFacts', 'Fulfillment facts')} ({dispenses.length})
                </h3>
                {selectedDispense && (
                  <Button kind="ghost" size="sm" type="button" onClick={startNewPartial}>
                    {t('recordAnotherPartial', 'Record another partial')}
                  </Button>
                )}
              </div>
              <Stack gap={3}>
                {dispenses.length === 0 && <p>{t('noFulfillmentFacts', 'No fulfillment facts recorded')}</p>}
                {dispenses.map((dispense) => (
                  <Tile key={dispense.uuid} className={styles.historyItem}>
                    <div>
                      <strong>{statusLabels[dispense.status]}</strong> · {dispense.quantity}{' '}
                      {dispense.quantityUnits.display}
                    </div>
                    <div className={styles.historyMeta}>
                      {formatDatetime(parseDate(dispense.dateDispensed), { mode: 'standard' })} ·{' '}
                      {t('revisionNumber', 'revision {{revision}}', { revision: dispense.revision })}
                    </div>
                    <Button
                      kind="ghost"
                      size="sm"
                      type="button"
                      onClick={() => setSelectedDispense(dispense)}
                    >
                      {t('correctFulfillment', 'Correct fulfillment')}
                    </Button>
                  </Tile>
                ))}
              </Stack>
            </section>
          </Stack>

          <ButtonSet className={styles.buttonSet}>
            <Button
              kind="secondary"
              type="button"
              onClick={() => closeWorkspace({ discardUnsavedChanges: true })}
            >
              {t('discard', 'Discard')}
            </Button>
            <Button
              disabled={
                blocked || Boolean(error) || isLoading || isSubmitting || (!selectedDispense && maximumQuantity === 0)
              }
              kind="primary"
              type="submit"
            >
              {isSubmitting
                ? t('savingFulfillment', 'Saving fulfillment')
                : selectedDispense
                  ? t('saveFulfillmentCorrection', 'Save correction')
                  : t('recordFulfillment', 'Record fulfillment')}
            </Button>
          </ButtonSet>
        </Form>
      </FormProvider>
    </Workspace2>
  );
};

export default MedicalSupplyDispenseWorkspace;
