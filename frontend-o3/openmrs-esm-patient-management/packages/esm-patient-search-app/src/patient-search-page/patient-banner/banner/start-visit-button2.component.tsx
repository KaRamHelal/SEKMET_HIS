import React, { useCallback } from 'react';
import { useTranslation } from 'react-i18next';
import { Button } from '@carbon/react';
import { showSnackbar, type Visit, type Workspace2DefinitionProps } from '@openmrs/esm-framework';

interface StartVisitButtonProps {
  patientUuid: string;
  patient: fhir.Patient;
  openedFrom?: string;
  onVisitStarted?: (visit: Visit) => void;
  startVisitWorkspaceName: string;
  launchChildWorkspace: Workspace2DefinitionProps['launchChildWorkspace'];
}

/**
 * This button shows up in search results patient cards for patients with no active visit
 */
const StartVisitButton2 = ({
  patientUuid,
  patient,
  openedFrom = 'patient-search-results',
  onVisitStarted,
  startVisitWorkspaceName,
  launchChildWorkspace,
}: StartVisitButtonProps) => {
  const { t } = useTranslation();

  const handleStartVisit = useCallback(async () => {
    try {
      await launchChildWorkspace(startVisitWorkspaceName, {
        openedFrom,
        onVisitStarted,
        patient,
        patientUuid,
        showPatientHeader: openedFrom === 'service-queues-add-patient',
      });
    } catch (error) {
      console.error('Error launching visit form workspace:', error);

      showSnackbar({
        isLowContrast: false,
        kind: 'error',
        title: t('errorStartingVisit', 'Error starting visit'),
        subtitle: error.message ?? t('errorStartingVisitDescription', 'An error occurred while starting the visit'),
      });
    }
  }, [patientUuid, t, launchChildWorkspace, openedFrom, onVisitStarted, patient, startVisitWorkspaceName]);

  const isQueueCheckIn = openedFrom === 'service-queues-add-patient';
  const label = isQueueCheckIn ? t('checkInPatient', 'Check in patient') : t('startVisit', 'Start visit');

  return (
    <Button aria-label={label} kind="primary" onClick={handleStartVisit}>
      {label}
    </Button>
  );
};

export default StartVisitButton2;
