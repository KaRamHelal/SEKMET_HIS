import { useTranslation } from 'react-i18next';
import { metadataClasses } from './metadata-mapping.resource';

/**
 * Metadata class labels are looked up by key at runtime; keep them for the translation extractor.
 * t('classPatientIdentifierType', 'Patient identifier type')
 * t('classVisitType', 'Visit type')
 * t('classEncounterType', 'Encounter type')
 * t('classEncounterRole', 'Encounter role')
 * t('classLocation', 'Location')
 * t('classLocationTag', 'Location tag')
 * t('classConcept', 'Concept')
 * t('classConceptSource', 'Concept source')
 * t('classPersonAttributeType', 'Person attribute type')
 * t('classRelationshipType', 'Relationship type')
 * t('classOrderType', 'Order type')
 * t('classCareSetting', 'Care setting')
 * t('classProgram', 'Program')
 * t('classForm', 'Form')
 * t('classRole', 'Role')
 */
export function useMetadataClassLabel() {
  const { t } = useTranslation();
  return (className: string) => {
    const known = metadataClasses.find((metadataClass) => metadataClass.className === className);
    return known ? t(known.labelKey, known.label) : className;
  };
}
