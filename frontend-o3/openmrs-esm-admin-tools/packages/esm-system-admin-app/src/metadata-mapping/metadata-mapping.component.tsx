import React, { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  Button,
  DataTable,
  DataTableSkeleton,
  Dropdown,
  IconButton,
  InlineLoading,
  Search,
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
  Toggle,
} from '@carbon/react';
import { Add, Edit, TrashCan } from '@carbon/react/icons';
import { ErrorState, ExtensionSlot, showModal } from '@openmrs/esm-framework';
import {
  useMetadataDisplay,
  useMetadataSources,
  useTermMappings,
  type MetadataSource,
  type TermMapping,
} from './metadata-mapping.resource';
import { useMetadataClassLabel } from './metadata-class-label.hook';
import styles from './metadata-mapping.scss';

const MappingTarget: React.FC<{ mapping: TermMapping }> = ({ mapping }) => {
  const { t } = useTranslation();
  const { display, isLoading, error } = useMetadataDisplay(mapping.metadataClass, mapping.metadataUuid);
  if (!mapping.metadataUuid) {
    return <Tag type="red">{t('notMapped', 'Not mapped')}</Tag>;
  }
  if (isLoading) {
    return <InlineLoading />;
  }
  return <span>{error ? t('targetNotFound', 'Not found') : display}</span>;
};

const TermMappingsTab: React.FC<{ sources: Array<MetadataSource> }> = ({ sources }) => {
  const { t } = useTranslation();
  const classLabel = useMetadataClassLabel();
  const [sourceUuid, setSourceUuid] = useState('');
  const [onlyUnmapped, setOnlyUnmapped] = useState(false);
  const [searchTerm, setSearchTerm] = useState('');
  const { mappings, error, isLoading, mutate } = useTermMappings(sourceUuid, onlyUnmapped);

  const openMappingForm = (mapping?: TermMapping) => {
    const dispose = showModal('term-mapping-form-modal', {
      closeModal: () => dispose(),
      onSaved: () => mutate(),
      mapping,
      sources,
    });
  };

  const openRetire = (mapping: TermMapping) => {
    const dispose = showModal('retire-metadata-item-modal', {
      closeModal: () => dispose(),
      onRetired: () => mutate(),
      kind: 'termmapping',
      uuid: mapping.uuid,
      display: mapping.code,
    });
  };

  const filtered = useMemo(() => {
    const query = searchTerm.trim().toLowerCase();
    return query
      ? mappings.filter(
          (mapping) =>
            mapping.code?.toLowerCase().includes(query) || (mapping.name ?? '').toLowerCase().includes(query),
        )
      : mappings;
  }, [mappings, searchTerm]);

  const headers = [
    { key: 'code', header: t('mappingCode', 'Code') },
    { key: 'source', header: t('mappingSource', 'Source') },
    { key: 'type', header: t('metadataType', 'Type') },
    { key: 'target', header: t('mappedTo', 'Mapped to') },
    { key: 'actions', header: t('actions', 'Actions') },
  ];

  const rows = filtered.map((mapping) => ({
    id: mapping.uuid,
    code: mapping.name ? `${mapping.code} — ${mapping.name}` : mapping.code,
    source: mapping.metadataSource?.display,
    type: classLabel(mapping.metadataClass),
    target: <MappingTarget mapping={mapping} />,
    actions: (
      <>
        <IconButton
          kind="ghost"
          size="sm"
          label={t('editMapping', 'Edit mapping')}
          onClick={() => openMappingForm(mapping)}>
          <Edit />
        </IconButton>
        <IconButton
          kind="ghost"
          size="sm"
          label={t('retireMapping', 'Retire mapping')}
          onClick={() => openRetire(mapping)}>
          <TrashCan />
        </IconButton>
      </>
    ),
  }));

  const sourceItems = [{ uuid: '', display: t('allSources', 'All sources') }, ...sources];

  return (
    <div className={styles.tabContent}>
      <div className={styles.toolbar}>
        <Dropdown
          id="mappingSourceFilter"
          titleText={t('mappingSource', 'Source')}
          label=""
          items={sourceItems}
          itemToString={(item: { uuid: string; display: string }) => item?.display ?? ''}
          selectedItem={sourceItems.find((item) => item.uuid === sourceUuid)}
          onChange={({ selectedItem }) => setSourceUuid(selectedItem?.uuid ?? '')}
        />
        <Toggle
          id="onlyUnmapped"
          labelText={t('show', 'Show')}
          labelA={t('allMappings', 'All mappings')}
          labelB={t('onlyUnmapped', 'Only unmapped')}
          toggled={onlyUnmapped}
          onToggle={(checked: boolean) => setOnlyUnmapped(checked)}
        />
        <Search
          size="md"
          labelText={t('searchMappings', 'Search by code or name')}
          placeholder={t('searchMappings', 'Search by code or name')}
          value={searchTerm}
          onChange={(event) => setSearchTerm(event.target.value)}
        />
        <Button renderIcon={Add} onClick={() => openMappingForm()}>
          {t('addMapping', 'Add mapping')}
        </Button>
      </div>
      {isLoading ? (
        <DataTableSkeleton role="progressbar" />
      ) : error ? (
        <ErrorState error={error} headerTitle={t('mappings', 'Mappings')} />
      ) : (
        <MetadataTable headers={headers} rows={rows} emptyText={t('noMappings', 'No mappings match')} />
      )}
    </div>
  );
};

const SourcesTab: React.FC<{ sources: Array<MetadataSource>; onChanged: () => void }> = ({ sources, onChanged }) => {
  const { t } = useTranslation();

  const openSourceForm = (source?: MetadataSource) => {
    const dispose = showModal('metadata-source-form-modal', {
      closeModal: () => dispose(),
      onSaved: onChanged,
      source,
    });
  };

  const openRetire = (source: MetadataSource) => {
    const dispose = showModal('retire-metadata-item-modal', {
      closeModal: () => dispose(),
      onRetired: onChanged,
      kind: 'source',
      uuid: source.uuid,
      display: source.name,
    });
  };

  const headers = [
    { key: 'name', header: t('sourceName', 'Name') },
    { key: 'description', header: t('description', 'Description') },
    { key: 'actions', header: t('actions', 'Actions') },
  ];

  const rows = sources.map((source) => ({
    id: source.uuid,
    name: source.name,
    description: source.description ?? '',
    actions: (
      <>
        <IconButton
          kind="ghost"
          size="sm"
          label={t('editSource', 'Edit source')}
          onClick={() => openSourceForm(source)}>
          <Edit />
        </IconButton>
        <IconButton
          kind="ghost"
          size="sm"
          label={t('retireSource', 'Retire source')}
          onClick={() => openRetire(source)}>
          <TrashCan />
        </IconButton>
      </>
    ),
  }));

  return (
    <div className={styles.tabContent}>
      <div className={styles.toolbar}>
        <Button renderIcon={Add} onClick={() => openSourceForm()}>
          {t('addSource', 'Add source')}
        </Button>
      </div>
      <MetadataTable headers={headers} rows={rows} emptyText={t('noSources', 'There are no sources yet')} />
    </div>
  );
};

interface MetadataTableProps {
  headers: Array<{ key: string; header: string }>;
  rows: Array<Record<string, React.ReactNode> & { id: string }>;
  emptyText: string;
}

const MetadataTable: React.FC<MetadataTableProps> = ({ headers, rows, emptyText }) => (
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

const MetadataMappingPage: React.FC = () => {
  const { t } = useTranslation();
  const { sources, error, isLoading, mutate } = useMetadataSources();

  return (
    <div className={styles.page}>
      <ExtensionSlot name="breadcrumbs-slot" />
      <h1 className={styles.title}>{t('metadataMapping', 'Metadata mapping')}</h1>
      <p className={styles.explanation}>
        {t(
          'metadataMappingExplanation',
          'Mappings tell the system which record to use for a named purpose, for example which identifier type registration uses as the primary identifier.',
        )}
      </p>
      {isLoading ? (
        <DataTableSkeleton role="progressbar" />
      ) : error ? (
        <ErrorState error={error} headerTitle={t('metadataMapping', 'Metadata mapping')} />
      ) : (
        <Tabs>
          <TabList aria-label={t('metadataMapping', 'Metadata mapping')}>
            <Tab>{t('mappings', 'Mappings')}</Tab>
            <Tab>{t('sources', 'Sources')}</Tab>
          </TabList>
          <TabPanels>
            <TabPanel>
              <TermMappingsTab sources={sources} />
            </TabPanel>
            <TabPanel>
              <SourcesTab sources={sources} onChanged={() => mutate()} />
            </TabPanel>
          </TabPanels>
        </Tabs>
      )}
    </div>
  );
};

export default MetadataMappingPage;
