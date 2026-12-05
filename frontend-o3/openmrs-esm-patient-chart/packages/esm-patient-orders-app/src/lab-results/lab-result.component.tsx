import React, { useMemo, useState } from 'react';
import { Button, InlineLoading, InlineNotification, Link, Tag } from '@carbon/react';
import { useTranslation } from 'react-i18next';
import {
  attachmentUrl,
  formatDate,
  parseDate,
  showSnackbar,
  useAttachments,
  useSession,
  type AttachmentResponse,
} from '@openmrs/esm-framework';
import {
  createClinicalResultAcknowledgement,
  type Order,
  useClinicalResultAcknowledgement,
} from '@openmrs/esm-patient-common-lib';
import {
  imagingOrderTypeUuid,
  imagingReportMatchesOrder,
  orthancStudyViewerPath,
  radiologyAttachmentFilename,
  useClinicalResultReport,
  useImagingNarrative,
} from './lab-results.resource';
import TestOrder from '../components/test-order.component';
import styles from './lab-result.scss';

type LabResultsProps = {
  order: Order;
  patientUuid?: string;
};
interface OrderLinkedAttachment extends AttachmentResponse {
  order?: { uuid: string; display?: string };
}
const testOrderTypeUuid = '52a447d3-a64a-11e3-9aeb-50e549534c5e';

const LabResults: React.FC<LabResultsProps> = ({ order, patientUuid: patientUuidProp }) => {
  const { t } = useTranslation();
  const session = useSession();
  const patientUuid = patientUuidProp ?? order.patient?.uuid ?? '';
  const isImaging = order.orderType?.uuid === imagingOrderTypeUuid;
  const { resolution, error: reportError, isLoading: isLoadingReport } = useClinicalResultReport(order.uuid);
  const imagingNarrative = useImagingNarrative(isImaging ? order : undefined, patientUuid);
  const {
    data: attachmentData,
    error: attachmentError,
    isLoading: isLoadingAttachments,
  } = useAttachments(patientUuid, true);
  const linkedAttachments = useMemo(() => {
    const resultUuids = resolution.kind === 'ready' ? new Set(resolution.resultUuids) : new Set<string>();
    return (attachmentData as Array<OrderLinkedAttachment>)
      .filter((attachment) => {
        const belongsToOrder = isImaging
          ? attachment.order?.uuid === order.uuid
          : attachment.order?.uuid === order.uuid || resultUuids.has(attachment.uuid);
        const hasExactStudy =
          attachment.filename === radiologyAttachmentFilename &&
          attachment.comment?.includes(orthancStudyViewerPath) &&
          attachment.comment.split(orthancStudyViewerPath)[1]?.trim();
        return belongsToOrder && (!isImaging || hasExactStudy);
      })
      .sort((left, right) => Date.parse(right.dateTime) - Date.parse(left.dateTime));
  }, [attachmentData, isImaging, order.uuid, resolution]);
  const imagingReportValid =
    isImaging &&
    resolution.kind === 'ready' &&
    linkedAttachments.length === 1 &&
    imagingReportMatchesOrder(resolution.report, order, patientUuid, linkedAttachments[0].uuid);
  const imagingComplete =
    imagingReportValid &&
    resolution.kind === 'ready' &&
    resolution.report.status === 'final' &&
    imagingNarrative.resolution.kind === 'ready' &&
    imagingNarrative.resolution.observation.status === 'final';
  const reportWithoutNarrative = resolution.kind === 'ready' && imagingNarrative.resolution.kind !== 'ready';
  const finalizedNarrativeWithoutReport =
    resolution.kind !== 'ready' &&
    imagingNarrative.resolution.kind === 'ready' &&
    imagingNarrative.resolution.observation.status === 'final';
  const lifecycleMismatch =
    resolution.kind === 'ready' &&
    imagingNarrative.resolution.kind === 'ready' &&
    resolution.report.status !== imagingNarrative.resolution.observation.status;
  const imagingPoison =
    isImaging &&
    (imagingNarrative.resolution.kind === 'ambiguous' ||
      imagingNarrative.resolution.kind === 'invalid' ||
      linkedAttachments.length > 1 ||
      (resolution.kind === 'ready' && !imagingReportValid) ||
      reportWithoutNarrative ||
      finalizedNarrativeWithoutReport ||
      lifecycleMismatch);
  const sourceVersion = isImaging
    ? imagingComplete && resolution.kind === 'ready'
      ? resolution.report.meta?.lastUpdated
      : undefined
    : resolution.kind === 'ready'
      ? resolution.report.meta?.lastUpdated
      : linkedAttachments[0]?.dateTime;
  const acknowledgement = useClinicalResultAcknowledgement(patientUuid, order.uuid, sourceVersion);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const acknowledge = async () => {
    setIsSubmitting(true);
    try {
      await createClinicalResultAcknowledgement({
        patientUuid,
        orderUuid: order.uuid,
        providerUuid: session?.currentProvider?.uuid,
        locationUuid: session?.sessionLocation?.uuid,
      });
      await acknowledgement.mutate();
      showSnackbar({
        kind: 'success',
        title: t('resultAcknowledged', 'Clinical result acknowledged'),
      });
    } catch (error) {
      showSnackbar({
        kind: 'error',
        title: t('resultAcknowledgementFailed', 'Could not acknowledge clinical result'),
        subtitle: error instanceof Error ? error.message : undefined,
      });
    } finally {
      setIsSubmitting(false);
    }
  };

  if (
    isLoadingReport ||
    isLoadingAttachments ||
    acknowledgement.isLoading ||
    (isImaging && imagingNarrative.isLoading)
  )
    return (
      <InlineLoading
        status="active"
        iconDescription="Loading"
        description={t('loadinglabresults', 'Loading lab results') + '...'}
      />
    );

  if (reportError || attachmentError || acknowledgement.error || (isImaging && imagingNarrative.error))
    return (
      <InlineNotification
        kind="error"
        title={t('labResultError', 'Error loading lab results')}
        subtitle={
          reportError?.message ??
          attachmentError?.message ??
          acknowledgement.error?.message ??
          imagingNarrative.error?.message
        }
      />
    );

  if (resolution.kind === 'ambiguous') {
    return (
      <InlineNotification
        kind="error"
        title={t('ambiguousClinicalResult', 'Clinical result needs reconciliation')}
        subtitle={t(
          'ambiguousClinicalResultDetail',
          'More than one report exists for this exact order. It cannot be acknowledged.',
        )}
      />
    );
  }

  if (resolution.kind === 'invalid') {
    return (
      <InlineNotification
        kind="error"
        title={t('invalidClinicalResult', 'Clinical result is incomplete')}
        subtitle={t(
          'invalidClinicalResultDetail',
          'The report does not identify its result encounter or update time.',
        )}
      />
    );
  }

  if (imagingPoison) {
    return (
      <InlineNotification
        kind="error"
        title={t('imagingReconciliationRequired', 'Imaging result needs reconciliation')}
      />
    );
  }

  const hasClinicalResult = isImaging ? imagingComplete : resolution.kind === 'ready' || linkedAttachments.length > 0;
  const hasClinicalContext = Boolean(session?.currentProvider?.uuid && session?.sessionLocation?.uuid);
  const performer =
    resolution.kind === 'ready'
      ? resolution.report.performer?.filter((reference) => reference.reference?.startsWith('Practitioner/'))
      : [];

  return (
    <div className={styles.detailsContainer}>
      {resolution.kind === 'ready' ? (
        <div className={styles.resultMetadata}>
          <span>
            {t('status', 'Status')}: <Tag type="blue">{resolution.report.status}</Tag>
          </span>
          <span>
            {t('issued', 'Issued')}:{' '}
            {resolution.report.issued ? formatDate(parseDate(resolution.report.issued)) : '--'}
          </span>
          <span>
            {t('performedBy', 'Performed by')}: {performer?.length === 1 ? performer[0].display || '--' : '--'}
          </span>
        </div>
      ) : (
        <InlineNotification
          hideCloseButton
          kind="info"
          lowContrast
          title={t('reportPending', 'Structured report pending')}
          subtitle={
            linkedAttachments.length
              ? t('returnedDocumentAvailable', 'A returned clinical document is available below.')
              : t('clinicalResultPending', 'No clinical result has returned for this order yet.')
          }
        />
      )}

      {isImaging && imagingNarrative.resolution.kind === 'ready' && (
        <p>{imagingNarrative.resolution.observation.valueString}</p>
      )}

      {resolution.kind === 'ready' &&
        (order.type === 'testorder' || order.orderType?.uuid === testOrderTypeUuid) && (
        <TestOrder
          patientUuid={patientUuid}
          resultEncounterUuid={resolution.resultEncounterUuid}
          testOrder={order}
        />
      )}

      {linkedAttachments.length > 0 && (
        <div className={styles.documents}>
          <h5>{t('returnedDocuments', 'Returned documents')}</h5>
          {linkedAttachments.map((attachment) => (
            <Link
              href={`${window.openmrsBase}${attachmentUrl}/${attachment.uuid}/bytes`}
              key={attachment.uuid}
              rel="noopener noreferrer"
              target="_blank"
            >
              {attachment.filename || t('clinicalResultDocument', 'Clinical result document')}
            </Link>
          ))}
        </div>
      )}

      {acknowledgement.isStale && (
        <InlineNotification
          hideCloseButton
          kind="warning"
          lowContrast
          title={t('acknowledgementStale', 'Clinical result changed after acknowledgement')}
          subtitle={t('acknowledgementStaleDetail', 'Review the latest result and acknowledge it again.')}
        />
      )}
      {acknowledgement.isAcknowledged && (
        <Tag type="green">
          {t('acknowledgedAt', 'Acknowledged {{time}}', {
            time: formatDate(parseDate(acknowledgement.acknowledgedAt!)),
          })}
        </Tag>
      )}
      {hasClinicalResult && !acknowledgement.isAcknowledged && (
        <>
          {!hasClinicalContext && (
            <InlineNotification
              hideCloseButton
              kind="error"
              lowContrast
              title={t('acknowledgementContextMissing', 'A current provider and location are required')}
            />
          )}
          <Button disabled={!hasClinicalContext || !sourceVersion || isSubmitting} onClick={acknowledge} size="sm">
            {isSubmitting
              ? t('acknowledgingResult', 'Acknowledging result')
              : t('acknowledgeResult', 'Acknowledge clinical result')}
          </Button>
        </>
      )}
    </div>
  );
};

export default LabResults;
