import React, { useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  Button,
  DataTable,
  DataTableSkeleton,
  Dropdown,
  IconButton,
  Tab,
  TabList,
  TabPanel,
  TabPanels,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableHeader,
  TableRow,
  Tabs,
  Tag,
} from '@carbon/react';
import { Add, Edit, Renew, TrashCan, UserMultiple } from '@carbon/react/icons';
import { ErrorState, ExtensionSlot, showModal, showSnackbar, useSession, userHasAccess } from '@openmrs/esm-framework';
import { carbonTagColors, type CarbonTagColor } from '../config-schema';
import {
  reevaluateFlag,
  SAVED_QUERY_EVALUATOR,
  SQL_LEVEL_ACCESS,
  useFlagDefinitions,
  useFlagPriorities,
  useFlagTags,
  type FlagDefinition,
  type FlagPriority,
  type FlagTag,
} from './flags-admin.resource';
import styles from './flags-admin.scss';

interface AdminTableProps {
  headers: Array<{ key: string; header: string }>;
  rows: Array<Record<string, React.ReactNode> & { id: string }>;
  emptyText: string;
}

const AdminTable: React.FC<AdminTableProps> = ({ headers, rows, emptyText }) => (
  <DataTable rows={rows} headers={headers} size="md" useZebraStyles>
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
        {tableRows.length === 0 ? <p className={styles.emptyState}>{emptyText}</p> : null}
      </TableContainer>
    )}
  </DataTable>
);

export const PriorityTag: React.FC<{ priority: FlagPriority | null }> = ({ priority }) => {
  if (!priority) {
    return null;
  }
  const color = carbonTagColors.includes(priority.style as CarbonTagColor)
    ? (priority.style as CarbonTagColor)
    : 'gray';
  return <Tag type={color}>{priority.name}</Tag>;
};

function openDelete(resource: 'flag' | 'priority' | 'tag', uuid: string, itemName: string, onDeleted: () => void) {
  // "name" is reserved: single-spa passes the modal parcel's own name under it
  const dispose = showModal('delete-flag-item-modal', {
    closeModal: () => dispose(),
    onDeleted,
    resource,
    uuid,
    itemName,
  });
}

const FlagsTab: React.FC = () => {
  const { t } = useTranslation();
  const session = useSession();
  const canEditScripts = userHasAccess(SQL_LEVEL_ACCESS, session?.user);
  const { items: allFlags, error, isLoading, mutate } = useFlagDefinitions();
  const { items: tags } = useFlagTags();
  const [tagFilter, setTagFilter] = useState<string>(null);
  const [isReevaluatingAll, setIsReevaluatingAll] = useState(false);
  // a tag narrows the list to its flags, whose Flagged patients then show who carries that tag
  const flags = tagFilter ? allFlags.filter((flag) => flag.tags.some((tag) => tag.uuid === tagFilter)) : allFlags;
  const canChange = (flag: FlagDefinition) => flag.evaluator === SAVED_QUERY_EVALUATOR || canEditScripts;

  const openFlagForm = (flag?: FlagDefinition) => {
    const dispose = showModal('flag-form-modal', { closeModal: () => dispose(), onSaved: () => mutate(), flag });
  };

  const openFlaggedPatients = (flag: FlagDefinition) => {
    const dispose = showModal('flagged-patients-modal', { closeModal: () => dispose(), flag });
  };

  const handleReevaluate = async (flag: FlagDefinition) => {
    try {
      await reevaluateFlag(flag);
      showSnackbar({ kind: 'success', title: t('flagReevaluated', 'Flag re-evaluated'), subtitle: flag.name });
    } catch {
      showSnackbar({ kind: 'error', title: t('flagReevaluateFailed', 'The flag could not be re-evaluated') });
    }
  };

  const handleReevaluateAll = async () => {
    const changeable = flags.filter(canChange);
    setIsReevaluatingAll(true);
    const results = await Promise.allSettled(changeable.map((flag) => reevaluateFlag(flag)));
    setIsReevaluatingAll(false);
    const failed = results.filter((result) => result.status === 'rejected').length;
    showSnackbar(
      failed
        ? { kind: 'error', title: t('flagsReevaluateFailed', '{{count}} flags could not be re-evaluated', { count: failed }) }
        : { kind: 'success', title: t('flagsReevaluated', '{{count}} flags re-evaluated', { count: changeable.length }) },
    );
  };

  const headers = [
    { key: 'name', header: t('flagName', 'Flag') },
    { key: 'message', header: t('flagMessage', 'Message shown on the chart') },
    { key: 'priority', header: t('priority', 'Priority') },
    { key: 'status', header: t('status', 'Status') },
    { key: 'actions', header: t('actions', 'Actions') },
  ];

  const rows = flags.map((flag) => {
    // SQL and Groovy flags can only be changed by users allowed to run server code
    const canEdit = canChange(flag);
    return {
      id: flag.uuid,
      name: flag.name,
      message: flag.message,
      priority: <PriorityTag priority={flag.priority} />,
      status: flag.enabled ? t('enabled', 'On') : t('disabled', 'Off'),
      actions: (
        <>
          <IconButton
            kind="ghost"
            size="sm"
            label={t('flaggedPatients', 'Flagged patients')}
            onClick={() => openFlaggedPatients(flag)}>
            <UserMultiple />
          </IconButton>
          {canEdit && (
            <>
              <IconButton
                kind="ghost"
                size="sm"
                label={t('reevaluate', 'Re-evaluate')}
                onClick={() => handleReevaluate(flag)}>
                <Renew />
              </IconButton>
              <IconButton kind="ghost" size="sm" label={t('editFlag', 'Edit flag')} onClick={() => openFlagForm(flag)}>
                <Edit />
              </IconButton>
              <IconButton
                kind="ghost"
                size="sm"
                label={t('deleteFlag', 'Delete flag')}
                onClick={() => openDelete('flag', flag.uuid, flag.name, () => mutate())}>
                <TrashCan />
              </IconButton>
            </>
          )}
        </>
      ),
    };
  });

  if (isLoading) {
    return <DataTableSkeleton role="progressbar" />;
  }
  if (error) {
    return <ErrorState error={error} headerTitle={t('flags', 'Flags')} />;
  }
  return (
    <div className={styles.tabContent}>
      <div className={styles.toolbar}>
        <Dropdown
          id="flagTagFilter"
          className={styles.filter}
          titleText={t('filterByTag', 'Filter by tag')}
          label={t('allTags', 'All tags')}
          items={[{ uuid: null, name: t('allTags', 'All tags') }, ...tags]}
          itemToString={(item: { uuid: string; name: string }) => item?.name ?? ''}
          onChange={({ selectedItem }) => setTagFilter(selectedItem?.uuid ?? null)}
          type="inline"
        />
        <Button
          kind="secondary"
          renderIcon={Renew}
          disabled={isReevaluatingAll || !flags.some(canChange)}
          onClick={handleReevaluateAll}>
          {t('reevaluateAll', 'Re-evaluate all')}
        </Button>
        <Button renderIcon={Add} onClick={() => openFlagForm()}>
          {t('addFlag', 'Add flag')}
        </Button>
      </div>
      <AdminTable
        headers={headers}
        rows={rows}
        emptyText={tagFilter ? t('noFlagsWithTag', 'No flag has this tag') : t('noFlags', 'There are no flags yet')}
      />
    </div>
  );
};

const PrioritiesTab: React.FC = () => {
  const { t } = useTranslation();
  const { items: priorities, error, isLoading, mutate } = useFlagPriorities();

  const openPriorityForm = (priority?: FlagPriority) => {
    const dispose = showModal('flag-priority-form-modal', {
      closeModal: () => dispose(),
      onSaved: () => mutate(),
      priority,
    });
  };

  const headers = [
    { key: 'name', header: t('priority', 'Priority') },
    { key: 'rank', header: t('rank', 'Order (1 is shown first)') },
    { key: 'actions', header: t('actions', 'Actions') },
  ];

  const rows = [...priorities]
    .sort((a, b) => a.rank - b.rank)
    .map((priority) => ({
      id: priority.uuid,
      name: <PriorityTag priority={priority} />,
      rank: String(priority.rank),
      actions: (
        <>
          <IconButton
            kind="ghost"
            size="sm"
            label={t('editPriority', 'Edit priority')}
            onClick={() => openPriorityForm(priority)}>
            <Edit />
          </IconButton>
          <IconButton
            kind="ghost"
            size="sm"
            label={t('deletePriority', 'Delete priority')}
            onClick={() => openDelete('priority', priority.uuid, priority.name, () => mutate())}>
            <TrashCan />
          </IconButton>
        </>
      ),
    }));

  if (isLoading) {
    return <DataTableSkeleton role="progressbar" />;
  }
  if (error) {
    return <ErrorState error={error} headerTitle={t('priorities', 'Priorities')} />;
  }
  return (
    <div className={styles.tabContent}>
      <div className={styles.toolbar}>
        <Button renderIcon={Add} onClick={() => openPriorityForm()}>
          {t('addPriority', 'Add priority')}
        </Button>
      </div>
      <AdminTable headers={headers} rows={rows} emptyText={t('noPriorities', 'There are no priorities yet')} />
    </div>
  );
};

const TagsTab: React.FC = () => {
  const { t } = useTranslation();
  const { items: tags, error, isLoading, mutate } = useFlagTags();

  const openTagForm = (tag?: FlagTag) => {
    const dispose = showModal('flag-tag-form-modal', { closeModal: () => dispose(), onSaved: () => mutate(), tag });
  };

  const headers = [
    { key: 'name', header: t('tag', 'Tag') },
    { key: 'actions', header: t('actions', 'Actions') },
  ];

  const rows = tags.map((tag) => ({
    id: tag.uuid,
    name: tag.name,
    actions: (
      <>
        <IconButton kind="ghost" size="sm" label={t('editTag', 'Edit tag')} onClick={() => openTagForm(tag)}>
          <Edit />
        </IconButton>
        <IconButton
          kind="ghost"
          size="sm"
          label={t('deleteTag', 'Delete tag')}
          onClick={() => openDelete('tag', tag.uuid, tag.name, () => mutate())}>
          <TrashCan />
        </IconButton>
      </>
    ),
  }));

  if (isLoading) {
    return <DataTableSkeleton role="progressbar" />;
  }
  if (error) {
    return <ErrorState error={error} headerTitle={t('tags', 'Tags')} />;
  }
  return (
    <div className={styles.tabContent}>
      <div className={styles.toolbar}>
        <Button renderIcon={Add} onClick={() => openTagForm()}>
          {t('addTag', 'Add tag')}
        </Button>
      </div>
      <AdminTable headers={headers} rows={rows} emptyText={t('noTags', 'There are no tags yet')} />
    </div>
  );
};

const FlagsAdmin: React.FC = () => {
  const { t } = useTranslation();
  return (
    <div className={styles.page}>
      <ExtensionSlot name="breadcrumbs-slot" />
      <h1 className={styles.title}>{t('patientFlags', 'Patient flags')}</h1>
      <p className={styles.explanation}>
        {t(
          'patientFlagsExplanation',
          'A flag shows a short message on the chart of every patient who matches its rule. Build the rule as a saved query in the Cohort Builder, then choose it here.',
        )}
      </p>
      <Tabs>
        <TabList aria-label={t('patientFlags', 'Patient flags')}>
          <Tab>{t('flags', 'Flags')}</Tab>
          <Tab>{t('priorities', 'Priorities')}</Tab>
          <Tab>{t('tags', 'Tags')}</Tab>
        </TabList>
        <TabPanels>
          <TabPanel>
            <FlagsTab />
          </TabPanel>
          <TabPanel>
            <PrioritiesTab />
          </TabPanel>
          <TabPanel>
            <TagsTab />
          </TabPanel>
        </TabPanels>
      </Tabs>
    </div>
  );
};

export default FlagsAdmin;
