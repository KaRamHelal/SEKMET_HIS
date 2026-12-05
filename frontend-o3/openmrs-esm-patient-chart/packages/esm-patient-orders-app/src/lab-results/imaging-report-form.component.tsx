import React, { useMemo, useState } from 'react';
import { Button, ButtonSet, InlineLoading, InlineNotification, Stack, TextArea } from '@carbon/react';
import { useTranslation } from 'react-i18next';
import {
  launchWorkspace2,
  showSnackbar,
  useAttachments,
  useSession,
  type AttachmentResponse,
} from '@openmrs/esm-framework';
import type { Order } from '@openmrs/esm-patient-common-lib';
import {
  imagingOrderTypeUuid,
  imagingReportMatchesOrder,
  orthancStudyViewerPath,
  radiologyAttachmentFilename,
  saveImagingClinicalReport,
  useClinicalResultReport,
  useImagingNarrative,
} from './lab-results.resource';

type Props = { order: Order; patientUuid: string; closeWorkspace: () => void };
type OrderLinkedAttachment = AttachmentResponse & { order?: { uuid: string } };

const ImagingReportForm: React.FC<Props> = ({ order, patientUuid, closeWorkspace }) => {
  const { t } = useTranslation();
  const session = useSession();
  const report = useClinicalResultReport(order.uuid);
  const narrative = useImagingNarrative(order, patientUuid);
  const attachments = useAttachments(patientUuid, true);
  const [text, setText] = useState<string>();
  const [saving, setSaving] = useState(false);

  const acquired = useMemo(
    () =>
      (attachments.data as Array<OrderLinkedAttachment>).filter(
        (attachment) =>
          attachment.order?.uuid === order.uuid &&
          attachment.filename === radiologyAttachmentFilename &&
          Boolean(
            attachment.comment?.includes(orthancStudyViewerPath) &&
              attachment.comment.split(orthancStudyViewerPath)[1]?.trim(),
          ),
      ),
    [attachments.data, order.uuid],
  );
  const existingReport = report.resolution.kind === 'ready' ? report.resolution.report : undefined;
  const existingNarrative = narrative.resolution.kind === 'ready' ? narrative.resolution.observation : undefined;
  const reportMatchesOrder = existingReport
    ? acquired.length === 1 && imagingReportMatchesOrder(existingReport, order, patientUuid, acquired[0].uuid)
    : true;
  const narrativeFinal = existingNarrative?.status === 'final';
  const final = existingReport?.status === 'final' && narrativeFinal;
  const recoverableFinalization = existingReport?.status === 'preliminary' && narrativeFinal;
  const poison =
    report.resolution.kind === 'ambiguous' ||
    report.resolution.kind === 'invalid' ||
    narrative.resolution.kind === 'ambiguous' ||
    narrative.resolution.kind === 'invalid' ||
    acquired.length > 1 ||
    !reportMatchesOrder ||
    Boolean(existingReport && !existingNarrative) ||
    Boolean(existingNarrative?.status === 'final' && !existingReport) ||
    Boolean(
      existingReport &&
        existingNarrative &&
        existingReport.status !== existingNarrative.status &&
        !recoverableFinalization,
    );
  const value = text ?? existingNarrative?.valueString ?? '';
  const hasProviderContext = Boolean(
    session?.currentProvider?.uuid && order.patient?.uuid === patientUuid && order.encounter?.uuid && patientUuid,
  );
  const hasFinalizationContext = Boolean(hasProviderContext && session?.sessionLocation?.uuid);

  const save = async (status: 'preliminary' | 'final') => {
    setSaving(true);
    try {
      await saveImagingClinicalReport({
        order,
        patientUuid,
        providerUuid: session.currentProvider!.uuid,
        attachmentUuid: acquired[0]!.uuid,
        narrative: value,
        status,
        existingNarrative,
        existingReport,
      });
      await Promise.all([report.mutate(), narrative.mutate()]);
      showSnackbar({
        kind: 'success',
        title: status === 'final' ? t('imagingReportFinalized', 'Imaging report finalized') : t('draftSaved', 'Draft saved'),
      });
    } catch (error) {
      showSnackbar({
        kind: 'error',
        title: t('imagingReportSaveFailed', 'Could not save imaging report'),
        subtitle: error instanceof Error ? error.message : undefined,
      });
    } finally {
      setSaving(false);
    }
  };

  if (order.orderType?.uuid !== imagingOrderTypeUuid) return null;
  if (report.isLoading || narrative.isLoading || attachments.isLoading) return <InlineLoading />;
  if (report.error || narrative.error || attachments.error || poison)
    return <InlineNotification kind="error" title={t('imagingReconciliationRequired', 'Imaging result needs reconciliation')} />;
  if (acquired.length !== 1)
    return <InlineNotification kind="info" title={t('acquiredStudyPending', 'Acquired imaging study is pending')} />;

  return (
    <Stack gap={5}>
      <TextArea
        disabled={narrativeFinal}
        id="imaging-report-narrative"
        labelText={t('imagingReportNarrative', 'Imaging report')}
        onChange={(event) => setText(event.target.value)}
        value={value}
      />
      {final ? (
        <Button
          onClick={() => launchWorkspace2('procedures-form-workspace', { formContext: 'creating', imagingOrder: order })}
        >
          {t('recordPerformedProcedure', 'Record performed procedure')}
        </Button>
      ) : (
        <ButtonSet>
          <Button kind="secondary" onClick={closeWorkspace}>
            {t('cancel', 'Cancel')}
          </Button>
          <Button
            disabled={saving || narrativeFinal || !hasProviderContext || !value.trim()}
            onClick={() => save('preliminary')}
          >
            {t('saveDraft', 'Save draft')}
          </Button>
          <Button
            disabled={
              saving ||
              !hasFinalizationContext ||
              !value.trim() ||
              existingReport?.status !== 'preliminary' ||
              !['preliminary', 'final'].includes(existingNarrative?.status ?? '')
            }
            onClick={() => save('final')}
          >
            {t('finalizeReport', 'Finalize report')}
          </Button>
        </ButtonSet>
      )}
    </Stack>
  );
};

export default ImagingReportForm;
