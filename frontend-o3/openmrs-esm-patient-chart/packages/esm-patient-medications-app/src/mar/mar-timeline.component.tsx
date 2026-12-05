import React, { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  Button,
  DataTableSkeleton,
  InlineNotification,
  Tag,
  Tooltip,
} from '@carbon/react';
import { Checkmark, Warning, Time, Close, Add } from '@carbon/react/icons';
import { type Order } from '@openmrs/esm-patient-common-lib';
import { useMedicationOrders } from '../api';
import { useMedicationAdministrations, calculateOrderRounds } from './mar.resource';
import { type MarOrderSchedule, type MarRound } from './mar.types';
import { AdministerDoseModal } from './administer-dose.modal';
import { NotDoneDoseModal } from './not-done-dose.modal';
import { VoidAdministrationModal } from './void-administration.modal';
import styles from './mar-timeline.scss';

export interface MarTimelineProps {
  patient: fhir.Patient;
}

export const MarTimeline: React.FC<MarTimelineProps> = ({ patient }) => {
  const { t } = useTranslation();
  const patientUuid = patient?.id;

  const { activeOrders, isLoading: ordersLoading, error: ordersError, mutate: mutateOrders } =
    useMedicationOrders(patientUuid);

  const {
    administrations,
    isLoading: adminsLoading,
    error: adminsError,
    mutate: mutateAdmins,
  } = useMedicationAdministrations(patientUuid);

  const [activeModal, setActiveModal] = useState<{
    type: 'administer' | 'notDone' | 'void' | null;
    order?: Order;
    round?: MarRound;
  }>({ type: null });

  const now = useMemo(() => new Date(), []);

  // Compute schedules for each active order
  const { scheduledOrders, prnOrders, unscheduledOrders, stats } = useMemo(() => {
    const scheduled: MarOrderSchedule[] = [];
    const prn: MarOrderSchedule[] = [];
    const unscheduled: MarOrderSchedule[] = [];

    let totalDue = 0;
    let totalOverdue = 0;
    let totalCompleted = 0;

    (activeOrders || []).forEach((order) => {
      const schedule = calculateOrderRounds(order, administrations, now, now);
      if (schedule.isPrn) {
        prn.push(schedule);
      } else if (schedule.isScheduled) {
        scheduled.push(schedule);
        totalDue += schedule.dueCount;
        totalOverdue += schedule.overdueCount;
      } else {
        unscheduled.push(schedule);
      }

      totalCompleted += schedule.recentAdministrations.filter((a) => a.status === 'COMPLETED').length;
    });

    return {
      scheduledOrders: scheduled,
      prnOrders: prn,
      unscheduledOrders: unscheduled,
      stats: {
        activeCount: (activeOrders || []).length,
        dueCount: totalDue,
        overdueCount: totalOverdue,
        completedCount: totalCompleted,
      },
    };
  }, [activeOrders, administrations, now]);

  const handleRefresh = () => {
    mutateAdmins();
    mutateOrders();
  };

  if (ordersLoading || adminsLoading) {
    return <DataTableSkeleton role="progressbar" />;
  }

  if (ordersError || adminsError) {
    return (
      <InlineNotification
        kind="error"
        title={t('errorLoadingMar', 'Error loading Medication Administration Record')}
        subtitle={(ordersError || adminsError)?.message}
        lowContrast
      />
    );
  }

  return (
    <div className={styles.marContainer}>
      {/* Header Banner with Statistics */}
      <div className={styles.marHeaderBanner}>
        <div className={styles.marTitleSection}>
          <h3>{t('bedsideMarTitle', 'Bedside Medication Administration Record (MAR)')}</h3>
          <p>{t('marSubtitle', '24-Hour Visual Inpatient Administration Schedule & Tracking')}</p>
        </div>
        <div className={styles.marStatsRow}>
          <div className={styles.marStatCard}>
            <span className={styles.statNumber}>{stats.activeCount}</span>
            <span className={styles.statLabel}>{t('activeMedications', 'Active Orders')}</span>
          </div>
          <div className={`${styles.marStatCard} ${stats.dueCount > 0 ? styles.statDue : ''}`}>
            <span className={styles.statNumber}>{stats.dueCount}</span>
            <span className={styles.statLabel}>{t('dueSoon', 'Doses Due')}</span>
          </div>
          <div
            className={`${styles.marStatCard} ${stats.overdueCount > 0 ? styles.statOverdue : ''}`}
          >
            <span className={styles.statNumber}>{stats.overdueCount}</span>
            <span className={styles.statLabel}>{t('overdue', 'Overdue')}</span>
          </div>
          <div
            className={`${styles.marStatCard} ${stats.completedCount > 0 ? styles.statCompleted : ''}`}
          >
            <span className={styles.statNumber}>{stats.completedCount}</span>
            <span className={styles.statLabel}>{t('completedToday', 'Completed (24h)')}</span>
          </div>
        </div>
      </div>

      {/* Scheduled Medications Section */}
      <div className={styles.marSection}>
        <div className={styles.marSectionHeader}>
          <h4>{t('scheduledMedications', 'Scheduled Medications')}</h4>
          <Tag type="blue">{t('scheduledCount', '{{count}} Orders', { count: scheduledOrders.length })}</Tag>
        </div>

        {scheduledOrders.length === 0 ? (
          <div className={styles.emptyStateContainer}>
            <p>{t('noScheduledMedications', 'No scheduled medications currently active for this patient.')}</p>
          </div>
        ) : (
          <table className={styles.marTable}>
            <thead>
              <tr>
                <th>{t('medicationDetails', 'Medication Details')}</th>
                <th>{t('administrationTimeline', '24-Hour Administration Timeline')}</th>
                <th>{t('actions', 'Actions')}</th>
              </tr>
            </thead>
            <tbody>
              {scheduledOrders.map(({ order, rounds }) => {
                const drugName =
                  order.drug?.display || order.concept?.display || t('medication', 'Medication');
                const doseText =
                  order.dose != null
                    ? `${order.dose} ${order.doseUnits?.display || ''}`
                    : '';
                const routeText = order.route?.display || '';
                const freqText = order.frequency?.display || '';

                return (
                  <tr key={order.uuid}>
                    <td className={styles.medicationCell}>
                      <span className={styles.drugTitle}>{drugName}</span>
                      <div className={styles.dosageInstructions}>
                        <strong>{doseText}</strong> &bull; {routeText} &bull; {freqText}
                      </div>
                      {order.dosingInstructions && (
                        <div className={styles.orderMeta}>{order.dosingInstructions}</div>
                      )}
                    </td>
                    <td>
                      <div className={styles.roundsCell}>
                        {rounds.length === 0 ? (
                          <span className={styles.orderMeta}>{t('noRoundsInWindow', 'No scheduled rounds today')}</span>
                        ) : (
                          rounds.map((round, idx) => {
                            let tileClass = styles.roundTile;
                            let statusText = t('scheduled', 'Scheduled');
                            let icon = <Time size="16" />;

                            if (round.status === 'COMPLETED') {
                              tileClass += ` ${styles.roundTileCompleted}`;
                              statusText = t('completed', 'Given');
                              icon = <Checkmark size="16" />;
                            } else if (round.status === 'NOT_DONE') {
                              tileClass += ` ${styles.roundTileNotDone}`;
                              statusText = t('notDone', 'Held / Not Done');
                              icon = <Close size="16" />;
                            } else if (round.status === 'DUE') {
                              tileClass += ` ${styles.roundTileDue}`;
                              statusText = t('due', 'Due Now');
                              icon = <Time size="16" />;
                            } else if (round.status === 'OVERDUE') {
                              tileClass += ` ${styles.roundTileOverdue}`;
                              statusText = t('overdue', 'Overdue');
                              icon = <Warning size="16" />;
                            } else {
                              tileClass += ` ${styles.roundTileScheduled}`;
                            }

                            return (
                              <Tooltip
                                key={idx}
                                align="top"
                                label={
                                  round.status === 'COMPLETED'
                                    ? `${t('givenBy', 'Given by')}: ${round.administeringClinician || t('nurse', 'Nurse')} at ${round.timeLabel}`
                                    : round.status === 'NOT_DONE'
                                      ? `${t('reason', 'Reason')}: ${round.reasonNotDone || t('omitted', 'Omitted')}`
                                      : `${t('round', 'Round')}: ${round.timeLabel} (${statusText})`
                                }
                              >
                                <div
                                  className={tileClass}
                                  onClick={() => {
                                    if (round.status === 'COMPLETED' || round.status === 'NOT_DONE') {
                                      setActiveModal({
                                        type: 'void',
                                        order,
                                        round,
                                      });
                                    } else {
                                      setActiveModal({
                                        type: 'administer',
                                        order,
                                        round,
                                      });
                                    }
                                  }}
                                  role="button"
                                  tabIndex={0}
                                >
                                  <span className={styles.roundTime}>{round.timeLabel}</span>
                                  <span className={styles.roundStatusLabel}>{statusText}</span>
                                  {round.status === 'COMPLETED' && round.doseAdministered != null && (
                                    <span className={styles.roundSubtext}>
                                      {round.doseAdministered} {round.doseUnit || ''}
                                    </span>
                                  )}
                                </div>
                              </Tooltip>
                            );
                          })
                        )}
                      </div>
                    </td>
                    <td className={styles.actionsCell}>
                      <Button
                        size="sm"
                        kind="primary"
                        renderIcon={Checkmark}
                        onClick={() => setActiveModal({ type: 'administer', order })}
                      >
                        {t('administer', 'Administer')}
                      </Button>
                      <Button
                        size="sm"
                        kind="danger--ghost"
                        renderIcon={Close}
                        onClick={() => setActiveModal({ type: 'notDone', order })}
                      >
                        {t('omitHold', 'Hold / Omit')}
                      </Button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>

      {/* PRN (As Needed) Medications Section */}
      {prnOrders.length > 0 && (
        <div className={`${styles.marSection} ${styles.prnSection}`}>
          <div className={styles.marSectionHeader}>
            <h4>{t('prnMedications', 'PRN (As Needed) Medications')}</h4>
            <Tag type="purple">{t('prnCount', '{{count}} PRN Orders', { count: prnOrders.length })}</Tag>
          </div>
          <table className={styles.marTable}>
            <thead>
              <tr>
                <th>{t('medicationDetails', 'Medication Details')}</th>
                <th>{t('prnAdministrationsToday', 'Documented Administrations (Past 24h)')}</th>
                <th>{t('actions', 'Actions')}</th>
              </tr>
            </thead>
            <tbody>
              {prnOrders.map(({ order, recentAdministrations }) => {
                const drugName =
                  order.drug?.display || order.concept?.display || t('medication', 'Medication');
                const doseText =
                  order.dose != null
                    ? `${order.dose} ${order.doseUnits?.display || ''}`
                    : '';
                const routeText = order.route?.display || '';

                return (
                  <tr key={order.uuid}>
                    <td className={styles.medicationCell}>
                      <span className={styles.drugTitle}>{drugName}</span>
                      <div className={styles.dosageInstructions}>
                        <strong>{doseText}</strong> &bull; {routeText}
                      </div>
                      {order.asNeededCondition && (
                        <div className={styles.orderMeta}>
                          <strong>{t('prnCondition', 'Condition')}:</strong> {order.asNeededCondition}
                        </div>
                      )}
                    </td>
                    <td>
                      <div className={styles.roundsCell}>
                        {recentAdministrations.length === 0 ? (
                          <span className={styles.orderMeta}>{t('noPrnDosesGiven', 'No PRN doses documented today')}</span>
                        ) : (
                          recentAdministrations.map((admin, idx) => (
                            <div
                              key={idx}
                              className={`${styles.roundTile} ${styles.roundTileCompleted}`}
                              onClick={() =>
                                setActiveModal({
                                  type: 'void',
                                  order,
                                  round: admin,
                                })
                              }
                              role="button"
                              tabIndex={0}
                            >
                              <span className={styles.roundTime}>{admin.timeLabel}</span>
                              <span className={styles.roundStatusLabel}>{t('given', 'Given')}</span>
                              {admin.doseAdministered != null && (
                                <span className={styles.roundSubtext}>
                                  {admin.doseAdministered} {admin.doseUnit || ''}
                                </span>
                              )}
                            </div>
                          ))
                        )}
                      </div>
                    </td>
                    <td className={styles.actionsCell}>
                      <Button
                        size="sm"
                        kind="primary"
                        renderIcon={Add}
                        onClick={() => setActiveModal({ type: 'administer', order })}
                      >
                        {t('administerPrn', 'Administer PRN')}
                      </Button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {/* Unscheduled / Ambiguous Orders Section */}
      {unscheduledOrders.length > 0 && (
        <div className={`${styles.marSection} ${styles.prnSection}`}>
          <div className={styles.marSectionHeader}>
            <h4>{t('unscheduledOrders', 'Other Active Orders (Unscheduled / Continuous)')}</h4>
            <Tag type="warm-gray">{t('unscheduledCount', '{{count}} Orders', { count: unscheduledOrders.length })}</Tag>
          </div>
          <table className={styles.marTable}>
            <thead>
              <tr>
                <th>{t('medicationDetails', 'Medication Details')}</th>
                <th>{t('instructions', 'Instructions')}</th>
                <th>{t('actions', 'Actions')}</th>
              </tr>
            </thead>
            <tbody>
              {unscheduledOrders.map(({ order }) => {
                const drugName =
                  order.drug?.display || order.concept?.display || t('medication', 'Medication');
                return (
                  <tr key={order.uuid}>
                    <td className={styles.medicationCell}>
                      <span className={styles.drugTitle}>{drugName}</span>
                      <div className={styles.dosageInstructions}>
                        {order.dose != null ? `${order.dose} ${order.doseUnits?.display || ''}` : ''} &bull;{' '}
                        {order.frequency?.display || t('customFrequency', 'Custom frequency')}
                      </div>
                    </td>
                    <td>{order.dosingInstructions || order.instructions || t('noSpecialInstructions', 'None')}</td>
                    <td className={styles.actionsCell}>
                      <Button
                        size="sm"
                        kind="primary"
                        renderIcon={Checkmark}
                        onClick={() => setActiveModal({ type: 'administer', order })}
                      >
                        {t('administer', 'Administer')}
                      </Button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {/* Active Modals */}
      {activeModal.type === 'administer' && activeModal.order && (
        <AdministerDoseModal
          isOpen
          onClose={() => setActiveModal({ type: null })}
          onSuccess={handleRefresh}
          patient={patient}
          order={activeModal.order}
          round={activeModal.round}
        />
      )}

      {activeModal.type === 'notDone' && activeModal.order && (
        <NotDoneDoseModal
          isOpen
          onClose={() => setActiveModal({ type: null })}
          onSuccess={handleRefresh}
          patient={patient}
          order={activeModal.order}
          round={activeModal.round}
        />
      )}

      {activeModal.type === 'void' && activeModal.round && (
        <VoidAdministrationModal
          isOpen
          onClose={() => setActiveModal({ type: null })}
          onSuccess={handleRefresh}
          round={activeModal.round}
          drugName={
            activeModal.order?.drug?.display ||
            activeModal.order?.concept?.display ||
            t('medication', 'Medication')
          }
        />
      )}
    </div>
  );
};
