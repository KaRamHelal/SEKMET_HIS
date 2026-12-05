import React from 'react';
import { useActiveConsultations, usePaymentStatuses } from '../resources/billing-status.resource';
import ConsultationCashCollection from './consultation-cash-collection.component';
import { useSession, userHasAccess } from '@openmrs/esm-framework';

interface QueueRowCashCollectionProps {
  queueEntry?: { uuid: string; patient?: { uuid: string } };
}

/**
 * Cash collection for one Service Queues row. It is attached to the queue table extension column
 * `cash` (slot `queue-table-cash-slot`) and only offers collection for the consultation created by
 * this row's own queue entry.
 */
const QueueRowCashCollection: React.FC<QueueRowCashCollectionProps> = ({ queueEntry }) => {
  const { user } = useSession();
  if (!userHasAccess('View Patient Financial Status', user)) {
    return null;
  }
  return <AuthorizedQueueRowCashCollection queueEntry={queueEntry} />;
};

const AuthorizedQueueRowCashCollection: React.FC<QueueRowCashCollectionProps> = ({ queueEntry }) => {
  const { consultations, isLoading } = useActiveConsultations(queueEntry?.patient?.uuid);
  const { statuses, mutate: mutateStatuses } = usePaymentStatuses(queueEntry?.patient?.uuid);
  const consultation = consultations.find((candidate) => candidate.queueEntryUuid === queueEntry?.uuid);

  if (isLoading || !consultation) {
    return null;
  }

  return (
    <ConsultationCashCollection
      consultation={consultation}
      paymentStatus={statuses[consultation.serviceRequestUuid]}
      onCollected={async () => {
        await mutateStatuses();
      }}
      compact
    />
  );
};

export default QueueRowCashCollection;
