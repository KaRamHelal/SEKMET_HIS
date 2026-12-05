import React from 'react';
import { useTranslation } from 'react-i18next';
import { LinkCard } from '../dashboard/card.component';

const MetadataMappingCardLink: React.FC = () => {
  const { t } = useTranslation();
  return (
    <LinkCard
      header={t('metadataMapping', 'Metadata mapping')}
      viewLink={`${window.getOpenmrsSpaBase()}system-administration/metadata-mapping`}
      openInNewTab={false}>
      {t('metadataMappingCardDescription', 'Choose which records the system uses for named purposes')}
    </LinkCard>
  );
};

export default MetadataMappingCardLink;
