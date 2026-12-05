import React from 'react';
import { useTranslation } from 'react-i18next';
import {
  Button,
  InlineLoading,
  Link,
  ModalBody,
  ModalFooter,
  ModalHeader,
  StructuredListBody,
  StructuredListCell,
  StructuredListRow,
  StructuredListWrapper,
} from '@carbon/react';
import { getCoreTranslation } from '@openmrs/esm-framework';
import { useFlaggedPatients, type FlagDefinition } from './flags-admin.resource';

interface FlaggedPatientsModalProps {
  closeModal: () => void;
  flag: FlagDefinition;
}

const FlaggedPatientsModal: React.FC<FlaggedPatientsModalProps> = ({ closeModal, flag }) => {
  const { t } = useTranslation();
  const { items, isLoading, error } = useFlaggedPatients(flag.uuid);

  return (
    <>
      <ModalHeader
        closeModal={closeModal}
        title={t('flaggedPatientsFor', 'Patients flagged {{flag}}', { flag: flag.name })}
      />
      <ModalBody hasScrollingContent>
        {isLoading ? (
          <InlineLoading description={t('loading', 'Loading')} />
        ) : error ? (
          <p>{t('flaggedPatientsLoadFailed', 'The flagged patients could not be loaded.')}</p>
        ) : items.length === 0 ? (
          <p>{t('noFlaggedPatients', 'No patient currently matches this flag.')}</p>
        ) : (
          <StructuredListWrapper isCondensed>
            <StructuredListBody>
              {items.map((item) => (
                <StructuredListRow key={item.uuid}>
                  <StructuredListCell>
                    <Link href={`${window.getOpenmrsSpaBase()}patient/${item.patient.uuid}/chart`}>
                      {item.patient.display}
                    </Link>
                  </StructuredListCell>
                  <StructuredListCell>
                    {item.voided ? t('hiddenForPatient', 'Switched off for this patient') : t('shown', 'Shown')}
                  </StructuredListCell>
                </StructuredListRow>
              ))}
            </StructuredListBody>
          </StructuredListWrapper>
        )}
      </ModalBody>
      <ModalFooter>
        <Button kind="secondary" onClick={closeModal}>
          {getCoreTranslation('close', 'Close')}
        </Button>
      </ModalFooter>
    </>
  );
};

export default FlaggedPatientsModal;
