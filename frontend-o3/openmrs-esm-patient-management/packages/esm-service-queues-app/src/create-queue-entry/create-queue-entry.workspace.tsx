import React, { useCallback, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Button, DataTableSkeleton, InlineNotification, Stack } from '@carbon/react';
import {
  ArrowLeftIcon,
  ErrorState,
  getPatientName,
  PatientBannerContactDetails,
  PatientBannerPatientInfo,
  PatientBannerToggleContactDetailsButton,
  PatientPhoto,
  showSnackbar,
  usePatient,
  useVisit,
  Workspace2,
  type Workspace2DefinitionProps,
} from '@openmrs/esm-framework';
import { AddPatientToQueueContextProvider } from './add-patient-to-queue-context';
import ExistingVisitFormComponent from './existing-visit-form/existing-visit-form.component';
import styles from './create-queue-entry.scss';

interface CreateQueueEntryWorkspaceProps {
  selectedPatientUuid: string;
  currentServiceQueueUuid?: string;
}

/**
 *
 * This is the component that appears when clicking on a search result in the "Add patient to queue" workspace,
 */
const CreateQueueEntryWorkspace: React.FC<
  Workspace2DefinitionProps<
    CreateQueueEntryWorkspaceProps,
    {
      startVisitWorkspaceName: string;
    },
    {}
  >
> = ({
  closeWorkspace,
  workspaceProps: { selectedPatientUuid, currentServiceQueueUuid },
  windowProps: { startVisitWorkspaceName },
  launchChildWorkspace,
}) => {
  const { t } = useTranslation();
  const { patient } = usePatient(selectedPatientUuid);
  const { activeVisit, isLoading, error } = useVisit(selectedPatientUuid);

  const [showContactDetails, setShowContactDetails] = useState(false);

  const handleToggleContactDetails = useCallback(() => {
    setShowContactDetails((value) => !value);
  }, []);

  const handleStartVisit = useCallback(async () => {
    if (!patient) {
      return;
    }

    try {
      await launchChildWorkspace(startVisitWorkspaceName, {
        openedFrom: 'service-queues-add-patient',
        onVisitStarted: () => closeWorkspace({ closeWindow: true, discardUnsavedChanges: true }),
        patient,
        patientUuid: patient.id,
        showPatientHeader: true,
      });
    } catch (error) {
      showSnackbar({
        isLowContrast: false,
        kind: 'error',
        subtitle: error instanceof Error ? error.message : t('unknownError', 'An unknown error occurred'),
        title: t('errorStartingVisit', 'Error starting visit'),
      });
    }
  }, [closeWorkspace, launchChildWorkspace, patient, startVisitWorkspaceName, t]);

  const patientName = patient && getPatientName(patient);

  if (!patient) {
    return null;
  }

  return (
    <Workspace2 title={t('checkInPatient', 'Check in patient')}>
      <div className={styles.patientSearchContainer}>
        <AddPatientToQueueContextProvider value={{ currentServiceQueueUuid }}>
          <div className={styles.patientBannerContainer}>
            <div className={styles.patientBanner}>
              <div className={styles.patientPhoto}>
                <PatientPhoto patientUuid={patient.id} patientName={patientName} />
              </div>
              <PatientBannerPatientInfo patient={patient} />
              <PatientBannerToggleContactDetailsButton
                className={styles.toggleContactDetailsButton}
                showContactDetails={showContactDetails}
                toggleContactDetails={handleToggleContactDetails}
              />
            </div>
            {showContactDetails ? (
              <PatientBannerContactDetails deceased={patient.deceasedBoolean} patientId={patient.id} />
            ) : null}
          </div>
          <div className={styles.backButton}>
            <Button
              className={styles.backButton}
              kind="ghost"
              renderIcon={(props) => <ArrowLeftIcon size={24} {...props} />}
              iconDescription={t('backToSearchResults', 'Back to search results')}
              size="sm"
              onClick={() => closeWorkspace()}>
              <span>{t('backToSearchResults', 'Back to search results')}</span>
            </Button>
          </div>
          {isLoading ? (
            <DataTableSkeleton role="progressbar" />
          ) : error ? (
            <ErrorState headerTitle={t('errorFetchingVisit', 'Error fetching patient visit')} error={error} />
          ) : activeVisit ? (
            <ExistingVisitFormComponent closeWorkspace={closeWorkspace} visit={activeVisit} />
          ) : (
            <Stack className={styles.noVisitContainer} gap={4}>
              <InlineNotification
                hideCloseButton
                kind="info"
                lowContrast
                title={t('visitHandledAutomatically', 'Visit handled automatically')}
                subtitle={t(
                  'visitCreatedDuringCheckIn',
                  'No active visit was found. A new visit will be created when you check in this patient.',
                )}
              />
              <Button kind="primary" onClick={handleStartVisit}>
                {t('checkInPatient', 'Check in patient')}
              </Button>
            </Stack>
          )}
        </AddPatientToQueueContextProvider>
      </div>
    </Workspace2>
  );
};

export default CreateQueueEntryWorkspace;
