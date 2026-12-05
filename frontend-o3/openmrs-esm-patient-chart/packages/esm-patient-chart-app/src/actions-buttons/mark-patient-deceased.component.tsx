import React, { useCallback } from 'react';
import { useTranslation } from 'react-i18next';
import { OverflowMenuItem } from '@carbon/react';
import { launchWorkspace2, UserHasAccess } from '@openmrs/esm-framework';
import styles from './action-button.scss';

interface MarkPatientDeceasedOverflowMenuItemProps {
  patientUuid?: string;
  patient?: fhir.Patient;
  closeMenu?: () => void;
}

const MarkPatientDeceasedOverflowMenuItem: React.FC<MarkPatientDeceasedOverflowMenuItemProps> = ({
  patient,
  closeMenu,
}) => {
  const { t } = useTranslation();
  const isDead = patient.deceasedBoolean ?? Boolean(patient.deceasedDateTime);

  const handleLaunchModal = useCallback(() => launchWorkspace2('mark-patient-deceased-workspace-form'), []);

  return (
    patient &&
    !isDead && (
      <UserHasAccess privilege="Edit Patients">
        <OverflowMenuItem
          className={styles.menuitem}
          itemText={t('markPatientDeceased', 'Mark patient deceased')}
          onClick={handleLaunchModal}
          closeMenu={closeMenu}
        />
      </UserHasAccess>
    )
  );
};

export default MarkPatientDeceasedOverflowMenuItem;
