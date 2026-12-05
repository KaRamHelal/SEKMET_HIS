import React, { useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import {
  CheckmarkOutlineIcon,
  CloseOutlineIcon,
  ErrorState,
  useLayoutType,
  usePagination,
  useSession,
  userHasAccess,
} from '@openmrs/esm-framework';
import { CardHeader, EmptyState, PatientChartPagination } from '@openmrs/esm-patient-common-lib';
import styles from './billing-status-summary.scss';
import {
  DataTable,
  DataTableSkeleton,
  InlineLoading,
  InlineNotification,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableExpandedRow,
  TableExpandHeader,
  TableExpandRow,
  TableHead,
  TableHeader,
  TableRow,
} from '@carbon/react';
import { useActiveConsultations, useBillingStatus, usePaymentStatuses } from '../resources/billing-status.resource';
import ConsultationCashCollection from './consultation-cash-collection.component';
import PatientCashierActions from './cashier/patient-cashier-actions.component';
import classNames from 'classnames';
import { type BillingLine, type BillingLineGroup } from '../types';

interface PatientBillingStatusSummaryProps {
  patient: fhir.Patient;
}

const PatientBillingStatusSummary: React.FC<PatientBillingStatusSummaryProps> = ({ patient }) => {
  const defaultPageSize = 10;
  const { t } = useTranslation();
  const headerTitle = t('billingStatus', 'Billing Status');
  const displayText = t('billingDetails', 'Billing Details');
  const approvedLabel = t('approved', 'Approved');
  const notApprovedLabel = t('notApproved', 'Not approved');
  const layout = useLayoutType();
  const isTablet = layout === 'tablet';
  const isDesktop = !isTablet;
  const { user } = useSession();
  const canViewFinancialStatus = userHasAccess('View Patient Financial Status', user);

  const { groupedLines, isLoading, isValidating, error, mutate } = useBillingStatus(patient.id);

  const tableRows = useMemo<BillingLineGroup[]>(() => {
    if (!groupedLines) return [];
    return Object.entries(groupedLines).map(([_, group]) => {
      return group;
    });
  }, [groupedLines]);

  const { results: paginatedRows, goTo, currentPage } = usePagination(tableRows, defaultPageSize);

  const headers = [
    { key: 'date', header: t('date', 'Date') },
    { key: 'status', header: t('status', 'Status') },
  ];

  if (isLoading) return <DataTableSkeleton role="progressbar" size={isDesktop ? 'sm' : 'lg'} zebra />;
  if (error) return <ErrorState error={error} headerTitle={headerTitle} />;
  if (tableRows.length === 0)
    return (
      <div className={styles.widgetCard}>
        <CardHeader title={headerTitle}>{null}</CardHeader>
        {canViewFinancialStatus && <CashCollection patientUuid={patient.id} onCollected={mutate} />}
        {canViewFinancialStatus && <PatientCashierActions patientUuid={patient.id} />}
        <EmptyState displayText={displayText} headerTitle={headerTitle} />
      </div>
    );

  return (
    <div className={styles.widgetCard}>
      <CardHeader title={headerTitle}>
        <span>{isValidating ? <InlineLoading /> : null}</span>
      </CardHeader>
      {canViewFinancialStatus && <CashCollection patientUuid={patient.id} onCollected={mutate} />}
      {canViewFinancialStatus && <PatientCashierActions patientUuid={patient.id} />}
      <DataTable
        aria-label={t('orderBillingStatuses', 'Order Billing Statuses')}
        data-floating-menu-container
        size={isTablet ? 'lg' : 'sm'}
        overflowMenuOnHover={!isTablet}
        isSortable
        rows={paginatedRows}
        headers={headers}
        useZebraStyles
      >
        {({
          rows,
          headers,
          getHeaderProps,
          getRowProps,
          getTableProps,
          getTableContainerProps,
          getExpandHeaderProps,
        }) => (
          <TableContainer {...getTableContainerProps()}>
            <Table {...getTableProps()} className={styles.table}>
              <TableHead className={classNames(styles.productiveHeading01, styles.text02)}>
                <TableRow>
                  <TableExpandHeader enableToggle {...getExpandHeaderProps()} />
                  {headers.map((header) => (
                    <TableHeader {...getHeaderProps({ header })}>{header.header}</TableHeader>
                  ))}
                </TableRow>
              </TableHead>
              <TableBody>
                {rows.map((row, index) => (
                  <React.Fragment key={row.id}>
                    <TableExpandRow className={styles.row} {...getRowProps({ row })}>
                      <TableCell>{row.cells[0].value}</TableCell>
                      <TableCell>
                        {row.cells[1].value ? (
                          <span aria-label={approvedLabel} role="img">
                            <CheckmarkOutlineIcon className={styles.approvedIcon} />
                          </span>
                        ) : (
                          <span aria-label={notApprovedLabel} role="img">
                            <CloseOutlineIcon className={styles.warningIcon} />
                          </span>
                        )}
                      </TableCell>
                    </TableExpandRow>
                    {row.isExpanded ? (
                      <TableExpandedRow colSpan={headers.length + 2}>
                        <ExpandedRowContent rowId={row.id} rowIndex={index} parentTableRows={tableRows} />
                      </TableExpandedRow>
                    ) : (
                      <TableExpandedRow className={styles.hiddenRow} colSpan={headers.length + 2} />
                    )}
                  </React.Fragment>
                ))}
              </TableBody>
            </Table>
          </TableContainer>
        )}
      </DataTable>
      <div className={styles.paginationContainer}>
        <PatientChartPagination
          pageNumber={currentPage}
          totalItems={tableRows.length}
          currentItems={paginatedRows.length}
          pageSize={defaultPageSize}
          onPageNumberChange={({ page }) => goTo(page)}
        />
      </div>
    </div>
  );
};

function CashCollection({ patientUuid, onCollected }: { patientUuid: string; onCollected: () => Promise<void> }) {
  const { t } = useTranslation();
  const { consultations, error: consultationError, isLoading } = useActiveConsultations(patientUuid);
  const { statuses, mutate: mutateStatuses } = usePaymentStatuses(patientUuid);

  if (isLoading) {
    return <InlineLoading description={t('loadingCashCollection', 'Loading cash collection')} />;
  }
  if (consultationError) {
    return (
      <InlineNotification
        kind="error"
        lowContrast
        hideCloseButton
        title={t('cashCollectionUnavailable', 'Cash collection unavailable')}
        subtitle={consultationError.message}
      />
    );
  }
  if (consultations.length === 0) {
    return null;
  }

  return (
    <Stack gap={5}>
      {consultations.map((consultation) => (
        <ConsultationCashCollection
          key={consultation.serviceRequestUuid}
          consultation={consultation}
          showService={consultations.length > 1}
          paymentStatus={statuses[consultation.serviceRequestUuid]}
          onCollected={async () => {
            await mutateStatuses();
            await onCollected();
          }}
        />
      ))}
    </Stack>
  );
}

interface ExpandedRowContentProps {
  rowId: string;
  rowIndex: number;
  parentTableRows: BillingLineGroup[];
}

const ExpandedRowContent: React.FC<ExpandedRowContentProps> = ({ rowId, rowIndex, parentTableRows }) => {
  const { t } = useTranslation();
  const orders = useMemo(() => {
    const row = parentTableRows.find((row: BillingLineGroup) => row.id === rowId);
    if (row && row.lines) {
      return row.lines;
    }
    return [];
  }, [rowId, parentTableRows]);

  return (
    <div>
      {orders.map((order: BillingLine, index: number) => (
        <div
          key={order.id}
          className={classNames(styles.expandedTile, {
            [styles.expandedWhiteBgTile]: index % 2 === (rowIndex % 2 === 0 ? 0 : 1),
          })}
        >
          <div className={styles.statusIcon}>
            {order.approved ? (
              <span aria-label={t('approved', 'Approved')} role="img">
                <CheckmarkOutlineIcon className={styles.approvedIcon} />
              </span>
            ) : (
              <span aria-label={t('notApproved', 'Not approved')} role="img">
                <CloseOutlineIcon className={styles.warningIcon} />
              </span>
            )}
          </div>
          <div className={styles.nameSection}>{order.displayName}</div>
          <div className={styles.documentSection}>{order.document}</div>
        </div>
      ))}
    </div>
  );
};
export default PatientBillingStatusSummary;
