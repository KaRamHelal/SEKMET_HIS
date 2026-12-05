import React, { useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  Button,
  Dropdown,
  FilterableMultiSelect,
  InlineLoading,
  InlineNotification,
  Link,
  ModalBody,
  ModalFooter,
  ModalHeader,
  RadioButton,
  RadioButtonGroup,
  Stack,
  TextArea,
  TextInput,
  Toggle,
} from '@carbon/react';
import { getCoreTranslation, showSnackbar, useSession, userHasAccess } from '@openmrs/esm-framework';
import {
  GROOVY_EVALUATOR,
  SAVED_QUERY_EVALUATOR,
  saveFlag,
  SQL_EVALUATOR,
  SQL_LEVEL_ACCESS,
  useFlagPriorities,
  useFlagTags,
  useSavedQueries,
  type FlagDefinition,
  type FlagPriority,
  type FlagTag,
  type SavedQuery,
} from './flags-admin.resource';

interface FlagFormModalProps {
  closeModal: () => void;
  onSaved: () => void;
  flag?: FlagDefinition;
}

const FlagFormModal: React.FC<FlagFormModalProps> = ({ closeModal, onSaved, flag }) => {
  const { t } = useTranslation();
  const session = useSession();
  const canUseScripts = userHasAccess(SQL_LEVEL_ACCESS, session?.user);
  const { queries, isLoading: isLoadingQueries } = useSavedQueries();
  const { items: priorities } = useFlagPriorities();
  const { items: tags } = useFlagTags();

  const [name, setName] = useState(flag?.name ?? '');
  const [message, setMessage] = useState(flag?.message ?? '');
  const [enabled, setEnabled] = useState(flag?.enabled ?? true);
  const [evaluator, setEvaluator] = useState(flag?.evaluator ?? SAVED_QUERY_EVALUATOR);
  const [criteria, setCriteria] = useState(flag?.criteria ?? '');
  const [priorityUuid, setPriorityUuid] = useState(flag?.priority?.uuid ?? '');
  const [tagUuids, setTagUuids] = useState<Array<string>>(flag?.tags?.map((tag) => tag.uuid) ?? []);
  const [isSaving, setIsSaving] = useState(false);
  const [hasError, setHasError] = useState(false);

  const isSavedQuery = evaluator === SAVED_QUERY_EVALUATOR;
  const canSave = Boolean(name.trim() && message.trim() && criteria.trim()) && !isSaving;

  const handleSave = async () => {
    setIsSaving(true);
    setHasError(false);
    try {
      await saveFlag(
        {
          name: name.trim(),
          message: message.trim(),
          evaluator,
          criteria: criteria.trim(),
          enabled,
          priority: priorityUuid || null,
          tags: tagUuids,
        },
        flag?.uuid,
      );
      showSnackbar({
        kind: 'success',
        title: flag ? t('flagUpdated', 'Flag updated') : t('flagCreated', 'Flag created'),
        subtitle: t('flagAppliedToPatients', 'Matching patients are being flagged now.'),
      });
      onSaved();
      closeModal();
    } catch {
      setHasError(true);
      setIsSaving(false);
    }
  };

  return (
    <>
      <ModalHeader closeModal={closeModal} title={flag ? t('editFlag', 'Edit flag') : t('addFlag', 'Add flag')} />
      <ModalBody hasScrollingContent>
        <Stack gap={5}>
          <TextInput
            id="flagName"
            labelText={t('flagName', 'Flag')}
            helperText={t('flagNameHelper', 'A name for staff who manage flags, for example Penicillin allergy')}
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
          <TextInput
            id="flagMessage"
            labelText={t('flagMessage', 'Message shown on the chart')}
            value={message}
            onChange={(event) => setMessage(event.target.value)}
          />
          {canUseScripts && (
            <RadioButtonGroup
              legendText={t('ruleType', 'Rule type')}
              name="flagRuleType"
              valueSelected={evaluator}
              onChange={(value) => {
                setEvaluator(String(value));
                setCriteria('');
              }}>
              <RadioButton
                id="ruleSavedQuery"
                labelText={t('ruleSavedQuery', 'Saved query')}
                value={SAVED_QUERY_EVALUATOR}
              />
              <RadioButton id="ruleSql" labelText={t('ruleSql', 'SQL')} value={SQL_EVALUATOR} />
              <RadioButton id="ruleGroovy" labelText={t('ruleGroovy', 'Groovy')} value={GROOVY_EVALUATOR} />
            </RadioButtonGroup>
          )}
          {isSavedQuery ? (
            <>
              <Dropdown
                id="flagSavedQuery"
                titleText={t('whichPatients', 'Which patients get this flag')}
                label={isLoadingQueries ? t('loading', 'Loading') : t('chooseSavedQuery', 'Choose a saved query')}
                items={queries}
                itemToString={(query: SavedQuery) => query?.name ?? ''}
                selectedItem={queries.find((query) => query.uuid === criteria) ?? null}
                onChange={({ selectedItem }) => setCriteria(selectedItem?.uuid ?? '')}
              />
              <Link href={`${window.getOpenmrsSpaBase()}cohort-builder`} target="_blank">
                {t('buildQueryInCohortBuilder', 'Build a new query in the Cohort Builder')}
              </Link>
            </>
          ) : (
            <TextArea
              id="flagCriteria"
              rows={5}
              labelText={t('criteria', 'Criteria')}
              value={criteria}
              onChange={(event) => setCriteria(event.target.value)}
            />
          )}
          <Dropdown
            id="flagPriority"
            titleText={t('priority', 'Priority')}
            label={t('choosePriority', 'Choose a priority')}
            items={priorities}
            itemToString={(priority: FlagPriority) => priority?.name ?? ''}
            selectedItem={priorities.find((priority) => priority.uuid === priorityUuid) ?? null}
            onChange={({ selectedItem }) => setPriorityUuid(selectedItem?.uuid ?? '')}
          />
          <FilterableMultiSelect
            key={tags.length}
            id="flagTags"
            titleText={t('tags', 'Tags')}
            placeholder={t('chooseTags', 'Choose tags')}
            items={tags}
            itemToString={(tag: FlagTag) => tag?.name ?? ''}
            initialSelectedItems={tags.filter((tag) => tagUuids.includes(tag.uuid))}
            onChange={({ selectedItems }) => setTagUuids(selectedItems.map((tag: FlagTag) => tag.uuid))}
          />
          <Toggle
            id="flagEnabled"
            labelText={t('flagStatus', 'Show this flag')}
            labelA={t('disabled', 'Off')}
            labelB={t('enabled', 'On')}
            toggled={enabled}
            onToggle={(checked) => setEnabled(checked)}
          />
          {hasError && (
            <InlineNotification
              kind="error"
              lowContrast
              hideCloseButton
              title={t('error', 'Error')}
              subtitle={t(
                'flagSaveFailed',
                'The flag could not be saved. Check that its name is not already used.',
              )}
            />
          )}
        </Stack>
      </ModalBody>
      <ModalFooter>
        <Button kind="secondary" onClick={closeModal}>
          {getCoreTranslation('cancel', 'Cancel')}
        </Button>
        <Button disabled={!canSave} onClick={handleSave}>
          {isSaving ? <InlineLoading description={t('saving', 'Saving...')} /> : t('save', 'Save')}
        </Button>
      </ModalFooter>
    </>
  );
};

export default FlagFormModal;
