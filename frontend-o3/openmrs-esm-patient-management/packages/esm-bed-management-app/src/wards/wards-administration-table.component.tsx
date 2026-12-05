import React, { useCallback, useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import {
  Button,
  DataTable,
  DataTableSkeleton,
  IconButton,
  InlineLoading,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableHeader,
  TableRow,
  Tile,
} from '@carbon/react';
import { Add, Edit, TrashCan } from '@carbon/react/icons';
import { ErrorState, isDesktop as desktopLayout, showModal, useLayoutType } from '@openmrs/esm-framework';
import CardHeader from '../card-header/card-header.component';
import Header from '../header/header.component';
import { getBedLayoutSize, useWards, type Ward } from './wards.resource';
import styles from '../bed-administration/bed-administration-table.scss';

const WardsAdministrationTable: React.FC = () => {
  const { t } = useTranslation();
  const title = t('wards', 'Wards');
  const layout = useLayoutType();
  const isTablet = layout === 'tablet';
  const { wards, errorLoadingWards, isLoadingWards, isValidatingWards, mutateWards } = useWards();

  const openWardForm = useCallback(
    (ward?: Ward) => {
      const dispose = showModal('ward-form-modal', {
        closeModal: () => dispose(),
        onSaved: () => mutateWards(),
        ward,
      });
    },
    [mutateWards],
  );

  const openRetireWard = useCallback(
    (ward: Ward) => {
      const dispose = showModal('retire-ward-modal', {
        closeModal: () => dispose(),
        onRetired: () => mutateWards(),
        ward,
      });
    },
    [mutateWards],
  );

  const headers = [
    { key: 'name', header: t('wardName', 'Ward name') },
    { key: 'parent', header: t('partOf', 'Part of') },
    { key: 'beds', header: t('bedsOccupiedOfTotal', 'Beds (occupied / total)') },
    { key: 'layout', header: t('bedLayout', 'Bed layout') },
    { key: 'actions', header: t('actions', 'Actions') },
  ];

  const rows = useMemo(
    () =>
      wards.map((ward) => {
        const size = getBedLayoutSize(ward);
        return {
          id: ward.ward.uuid,
          name: ward.ward.display,
          parent: ward.ward.parentLocation?.display ?? '—',
          beds: `${ward.occupiedBeds ?? 0} / ${ward.totalBeds ?? 0}`,
          layout:
            size.rows && size.columns
              ? t('layoutSize', '{{rows}} rows × {{columns}} columns', { rows: size.rows, columns: size.columns })
              : t('noLayout', 'Not set'),
          actions: (
            <>
              <IconButton
                align="top-start"
                kind="ghost"
                label={t('editWard', 'Edit ward')}
                onClick={() => openWardForm(ward)}
                size={isTablet ? 'lg' : 'sm'}>
                <Edit />
              </IconButton>
              <IconButton
                align="top-start"
                kind="ghost"
                label={t('retireWard', 'Retire ward')}
                onClick={() => openRetireWard(ward)}
                size={isTablet ? 'lg' : 'sm'}>
                <TrashCan />
              </IconButton>
            </>
          ),
        };
      }),
    [wards, t, openWardForm, openRetireWard, isTablet],
  );

  if (isLoadingWards) {
    return (
      <>
        <Header title={title} />
        <div className={styles.widgetCard}>
          <DataTableSkeleton role="progressbar" size={desktopLayout(layout) ? 'sm' : 'lg'} zebra />
        </div>
      </>
    );
  }

  if (errorLoadingWards) {
    return (
      <>
        <Header title={title} />
        <div className={styles.widgetCard}>
          <ErrorState error={errorLoadingWards} headerTitle={title} />
        </div>
      </>
    );
  }

  return (
    <>
      <Header title={title} />
      <div className={styles.widgetCard}>
        <CardHeader title={title}>
          <span className={styles.backgroundDataFetchingIndicator}>
            <span>{isValidatingWards ? <InlineLoading /> : null}</span>
          </span>
          <Button kind="ghost" renderIcon={(props) => <Add size={16} {...props} />} onClick={() => openWardForm()}>
            {t('addWard', 'Add ward')}
          </Button>
        </CardHeader>
        <DataTable rows={rows} headers={headers} isSortable size={isTablet ? 'lg' : 'sm'} useZebraStyles>
          {({ rows: tableRows, headers: tableHeaders, getTableProps }) => (
            <TableContainer>
              <Table {...getTableProps()}>
                <TableHead>
                  <TableRow>
                    {tableHeaders.map((header) => (
                      <TableHeader key={header.key}>{header.header as React.ReactNode}</TableHeader>
                    ))}
                  </TableRow>
                </TableHead>
                <TableBody>
                  {tableRows.map((row) => (
                    <TableRow key={row.id}>
                      {row.cells.map((cell) => (
                        <TableCell key={cell.id}>{cell.value as React.ReactNode}</TableCell>
                      ))}
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
              {tableRows.length === 0 ? (
                <div className={styles.tileContainer}>
                  <Tile className={styles.tile}>
                    <div className={styles.tileContent}>
                      <p className={styles.content}>{t('noWards', 'There are no wards yet')}</p>
                    </div>
                    <Button
                      kind="ghost"
                      size="sm"
                      renderIcon={(props) => <Add size={16} {...props} />}
                      onClick={() => openWardForm()}>
                      {t('addWard', 'Add ward')}
                    </Button>
                  </Tile>
                </div>
              ) : null}
            </TableContainer>
          )}
        </DataTable>
      </div>
    </>
  );
};

export default WardsAdministrationTable;
