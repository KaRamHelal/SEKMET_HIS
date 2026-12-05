import React from 'react';
import { useTranslation } from 'react-i18next';
import { ClickableTile, Layer } from '@carbon/react';
import { ArrowRight } from '@carbon/react/icons';

const FlagsAdminCardLink: React.FC = () => {
  const { t } = useTranslation();
  return (
    <Layer>
      <ClickableTile href={`${window.getOpenmrsSpaBase()}patient-flags-admin`}>
        <div>
          <div className="heading">{t('manageFlags', 'Manage flags')}</div>
          <div className="content">{t('patientFlags', 'Patient flags')}</div>
        </div>
        <div className="iconWrapper">
          <ArrowRight size={16} />
        </div>
      </ClickableTile>
    </Layer>
  );
};

export default FlagsAdminCardLink;
