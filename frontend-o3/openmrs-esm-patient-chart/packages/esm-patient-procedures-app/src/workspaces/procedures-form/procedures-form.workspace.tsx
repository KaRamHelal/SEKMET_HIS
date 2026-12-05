import React, { useCallback, useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import { useForm, FormProvider } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { Button, InlineLoading, InlineNotification } from '@carbon/react';
import { useSession, Workspace2 } from '@openmrs/esm-framework';
import type { Order, PatientWorkspace2DefinitionProps } from '@openmrs/esm-patient-common-lib';
import ProceduresForm from './procedures.form.component';
import type { Procedure } from '../../types';
import {
  completedConceptUuid,
  imagingProcedureTypeUuid,
  imagingProcedureMatchesOrder,
  useProcedures,
} from '../../procedures.resource';

export type ProceduresFormProps = {
  procedure?: Procedure;
  formContext: 'creating' | 'editing';
  imagingOrder?: Order;
};

const createSchema = (t: (key: string, fallback: string) => string, imaging: boolean) =>
  z
    .object({
      procedureCoded: z.string().min(1, t('procedureRequired', 'A procedure is required')),
      procedureType: z.string().min(1, t('procedureTypeRequired', 'Procedure type is required')),
      bodySite: z.string().min(1, t('bodySiteRequired', 'Body site is required')),
      startDateTime: z.date().optional().nullable(),
      endDateTime: z.date().optional().nullable(),
      status: z.string().min(1, t('statusRequired', 'Status is required')),
      notes: z.string().optional(),
      estimatedStartDate: z.string().optional(),
      duration: z
        .number()
        .int()
        .positive(t('durationPositive', 'Duration must be a positive number'))
        .nullable()
        .optional(),
      durationUnit: z.string().optional().nullable(),
      performer: z.string().optional(),
    })
    .refine((data) => Boolean(data.startDateTime) || Boolean(data.estimatedStartDate), {
      message: t('startDateRequired', 'Start date is required'),
      path: ['startDateTime'],
    })
    .refine(
      (data) => {
        if (!data.endDateTime) return true;
        if (data.startDateTime) {
          return data.endDateTime >= data.startDateTime;
        }
        if (data.estimatedStartDate) {
          const [year, month] = data.estimatedStartDate.split('-').map(Number);
          const start = new Date(year, Number.isFinite(month) ? month - 1 : 0, 1);
          return data.endDateTime >= start;
        }
        return true;
      },
      { message: t('endDateAfterStart', 'End date must be on or after start date'), path: ['endDateTime'] },
    )
    .refine(
      (data) => {
        const hasDuration = data.duration != null;
        return !hasDuration || Boolean(data.durationUnit);
      },
      {
        message: t('durationUnitRequired', 'Duration unit is required when a duration is provided'),
        path: ['durationUnit'],
      },
    )
    .superRefine((data, context) => {
      if (!imaging) return;
      if (!data.startDateTime)
        context.addIssue({
          code: 'custom',
          path: ['startDateTime'],
          message: t('actualStartRequired', 'Actual start is required'),
        });
      if (!data.endDateTime)
        context.addIssue({
          code: 'custom',
          path: ['endDateTime'],
          message: t('actualEndRequired', 'Actual end is required'),
        });
      if (!data.performer)
        context.addIssue({
          code: 'custom',
          path: ['performer'],
          message: t('performerRequired', 'Performer is required'),
        });
    });

export type ProceduresFormSchema = z.infer<ReturnType<typeof createSchema>>;

const ProceduresFormWorkspace: React.FC<PatientWorkspace2DefinitionProps<ProceduresFormProps, object>> = ({
  closeWorkspace,
  groupProps: { patientUuid },
  workspaceProps: { procedure, formContext, imagingOrder },
}) => {
  const { t } = useTranslation();
  const session = useSession();
  const schema = useMemo(() => createSchema(t, Boolean(imagingOrder)), [imagingOrder, t]);
  const retained = useProcedures(imagingOrder ? patientUuid : '', 0, 1000);
  const validImagingOrderContext =
    !imagingOrder ||
    Boolean(
      imagingOrder.uuid &&
        imagingOrder.patient?.uuid === patientUuid &&
        imagingOrder.encounter?.uuid &&
        imagingOrder.concept?.uuid,
    );
  const matching = imagingOrder
    ? retained.procedures?.filter(
        (item) => item.requestedOrder?.uuid === imagingOrder.uuid || item.uuid === imagingOrder.uuid,
      ) ?? []
    : [];

  const methods = useForm<ProceduresFormSchema>({
    mode: 'all',
    resolver: zodResolver(schema),
    defaultValues: {
      procedureCoded: imagingOrder?.concept?.uuid ?? procedure?.procedureCoded?.uuid ?? '',
      procedureType: imagingOrder ? imagingProcedureTypeUuid : procedure?.procedureType?.uuid ?? '',
      bodySite: procedure?.bodySite?.uuid ?? '',
      startDateTime: procedure?.startDateTime ? new Date(procedure.startDateTime) : null,
      endDateTime: procedure?.endDateTime ? new Date(procedure.endDateTime) : null,
      status: imagingOrder ? completedConceptUuid : procedure?.status?.uuid ?? '',
      notes: procedure?.notes ?? '',
      estimatedStartDate: procedure?.estimatedStartDate ?? '',
      duration: typeof procedure?.duration === 'number' ? procedure.duration : null,
      durationUnit: procedure?.durationUnit?.uuid ?? '',
      performer: procedure?.performer?.uuid ?? session?.currentProvider?.uuid ?? '',
    },
  });

  const closeWorkspaceHandler = useCallback(() => {
    closeWorkspace({ discardUnsavedChanges: true });
  }, [closeWorkspace]);

  if (imagingOrder && retained.isLoading) return <InlineLoading />;
  if (
    imagingOrder &&
    (!validImagingOrderContext ||
      retained.error ||
      retained.totalCount > 1000 ||
      formContext !== 'creating' ||
      Boolean(procedure) ||
      matching.length > 1 ||
      (matching[0] && !imagingProcedureMatchesOrder(matching[0], imagingOrder)))
  ) {
    return (
      <InlineNotification
        kind="error"
        title={t('imagingProcedureReconciliation', 'Imaging procedure needs reconciliation')}
      />
    );
  }
  if (imagingOrder && matching.length === 1) {
    return (
      <Workspace2 title={t('performedProcedure', 'Performed procedure')}>
        <InlineNotification
          kind="success"
          title={t('procedureAlreadyRecorded', 'Performed procedure already recorded')}
        />
        <Button onClick={closeWorkspaceHandler}>{t('close', 'Close')}</Button>
      </Workspace2>
    );
  }

  return (
    <Workspace2
      title={
        formContext === 'editing' ? t('editProcedure', 'Edit procedure') : t('recordProcedure', 'Record procedure')
      }
      hasUnsavedChanges={methods.formState.isDirty}
    >
      <FormProvider {...methods}>
        <ProceduresForm
          closeWorkspace={closeWorkspaceHandler}
          imagingOrder={imagingOrder}
          patientUuid={patientUuid}
          procedure={procedure}
        />
      </FormProvider>
    </Workspace2>
  );
};

export default ProceduresFormWorkspace;
