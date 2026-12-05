import React from 'react';
import { useTranslation } from 'react-i18next';
import { type ServiceFulfillmentSelection, useServiceLocations } from './fulfillment';
import styles from './service-fulfillment.scss';

export function ServiceFulfillmentSummary({ selection }: { selection?: ServiceFulfillmentSelection }) {
  const { t } = useTranslation();
  const onSiteLocation = selection?.serviceLocation?.startsWith('on-site:')
    ? selection.serviceLocation.slice('on-site:'.length)
    : undefined;
  const { locations } = useServiceLocations(
    '',
    Boolean(onSiteLocation || selection?.specimenCollectionLocation),
  );
  const locationName = (uuid: string) => locations.find((location) => location.uuid === uuid)?.display ?? uuid;

  if (!selection) {
    return <span>{t('historicalFulfillmentNotRecorded', 'Not recorded for this historical order')}</span>;
  }

  const location = onSiteLocation
    ? `${t('onSite', 'On site')} (${locationName(onSiteLocation)})`
    : selection.serviceLocation?.startsWith('off-site:')
      ? `${t('offSite', 'Off site')}: ${selection.serviceLocation.slice(9)}`
      : selection.serviceLocation;
  const destination =
    selection.fulfillmentDestination === 'internal'
      ? t('fulfillmentInternal', 'Internal')
      : selection.fulfillmentDestination === 'external'
        ? t('fulfillmentExternal', 'External')
        : '—';
  const billing =
    selection.billingResponsibility === 'hospital'
      ? t('hospitalPaysProvider', 'Hospital pays provider')
      : selection.billingResponsibility === 'patient-pays-provider'
        ? t('patientPaysProvider', 'Patient pays provider directly')
        : '—';

  return (
    <dl className={styles.summary}>
      <dt>{t('fulfillmentDestination', 'Fulfillment destination')}</dt>
      <dd>{destination}</dd>
      <dt>{t('serviceLocation', 'Service location')}</dt>
      <dd>{location ?? '—'}</dd>
      <dt>{t('billingResponsibility', 'Billing responsibility')}</dt>
      <dd>{billing}</dd>
      {selection.operatingOrganization && (
        <>
          <dt>{t('performingSupplier', 'Performing supplier')}</dt>
          <dd>#{selection.operatingOrganization}</dd>
        </>
      )}
      {selection.specimenCollectionLocation && (
        <>
          <dt>{t('specimenCollectionLocation', 'Specimen collection location')}</dt>
          <dd>{locationName(selection.specimenCollectionLocation)}</dd>
        </>
      )}
    </dl>
  );
}
