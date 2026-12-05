import React, { useEffect, useMemo, useState } from 'react';
import { ComboBox, InlineLoading, InlineNotification, Select, SelectItem, Stack, TextInput } from '@carbon/react';
import { useDebounce } from '@openmrs/esm-framework';
import { useTranslation } from 'react-i18next';
import {
  type ErpSupplier,
  type ServiceFulfillmentSelection,
  type ServiceLocation,
  useErpSuppliers,
  useServiceFulfillmentPolicy,
  useServiceLocations,
  validateServiceFulfillmentSelection,
} from './fulfillment';
import styles from './service-fulfillment.scss';

interface ServiceFulfillmentFieldsProps {
  conceptUuid?: string;
  value?: ServiceFulfillmentSelection;
  onChange: (value: ServiceFulfillmentSelection) => void;
  onValidityChange?: (valid: boolean) => void;
}

export function ServiceFulfillmentFields({
  conceptUuid,
  value,
  onChange,
  onValidityChange,
}: ServiceFulfillmentFieldsProps) {
  const { t } = useTranslation();
  const { policy, error: policyError, isLoading: isPolicyLoading } = useServiceFulfillmentPolicy(conceptUuid);
  const [supplierQuery, setSupplierQuery] = useState('');
  const [locationQuery, setLocationQuery] = useState('');
  const [specimenLocationQuery, setSpecimenLocationQuery] = useState('');
  // Locations picked in this form, so a selection keeps its name after the search text changes
  const [chosenLocations, setChosenLocations] = useState<Record<string, ServiceLocation>>({});
  const rememberLocation = (location?: ServiceLocation) =>
    location && setChosenLocations((chosen) => ({ ...chosen, [location.uuid]: location }));
  const [externalLocationKind, setExternalLocationKind] = useState<'on-site' | 'off-site'>(() =>
    value?.serviceLocation?.startsWith('on-site:') ? 'on-site' : 'off-site',
  );
  const debouncedSupplierQuery = useDebounce(supplierQuery, 300);
  const debouncedLocationQuery = useDebounce(locationQuery, 300);
  const supplierRequired =
    value?.fulfillmentDestination === 'external' && value?.billingResponsibility === 'hospital';
  const onSiteRequired =
    value?.fulfillmentDestination === 'internal' ||
    (value?.fulfillmentDestination === 'external' &&
      value?.billingResponsibility === 'hospital' &&
      externalLocationKind === 'on-site');
  const specimenCollectionApplicable =
    value?.fulfillmentDestination === 'external' && value?.billingResponsibility === 'hospital';
  const { suppliers, error: suppliersError, isLoading: suppliersLoading } = useErpSuppliers(
    debouncedSupplierQuery,
    supplierRequired,
  );
  const { locations, error: locationsError, isLoading: locationsLoading } = useServiceLocations(
    debouncedLocationQuery,
    onSiteRequired,
  );
  const debouncedSpecimenLocationQuery = useDebounce(specimenLocationQuery, 300);
  const {
    locations: specimenLocations,
    error: specimenLocationsError,
    isLoading: specimenLocationsLoading,
  } = useServiceLocations(debouncedSpecimenLocationQuery, specimenCollectionApplicable);
  const validationErrors = useMemo(
    () => validateServiceFulfillmentSelection(policy, value),
    [policy, value],
  );
  const hasRequiredReadFailure =
    Boolean(policyError) ||
    isPolicyLoading ||
    (supplierRequired && (suppliersLoading || Boolean(suppliersError))) ||
    (onSiteRequired && (locationsLoading || Boolean(locationsError))) ||
    (specimenCollectionApplicable && (specimenLocationsLoading || Boolean(specimenLocationsError)));
  const valid = Boolean(policy) && !hasRequiredReadFailure && validationErrors.length === 0;

  useEffect(() => onValidityChange?.(valid), [onValidityChange, valid]);

  useEffect(() => {
    if (!value?.fulfillmentDestination && (policy === 'internal' || policy === 'external')) {
      onChange({
        ...value,
        fulfillmentDestination: policy,
        billingResponsibility: policy === 'internal' ? 'hospital' : undefined,
      });
    }
  }, [onChange, policy, value]);

  useEffect(() => {
    if (value?.serviceLocation?.startsWith('on-site:')) {
      setExternalLocationKind('on-site');
    } else if (value?.serviceLocation?.startsWith('off-site:')) {
      setExternalLocationKind('off-site');
    }
  }, [value?.serviceLocation]);

  const update = (patch: Partial<ServiceFulfillmentSelection>) => onChange({ ...value, ...patch });
  const selectedSupplier = value?.operatingOrganization
    ? suppliers.find((supplier) => String(supplier.id) === value.operatingOrganization) ?? {
        id: Number(value.operatingOrganization),
        name: `${t('supplierIdentifier', 'Supplier')} #${value.operatingOrganization}`,
      }
    : null;
  const selectedLocationUuid = value?.serviceLocation?.startsWith('on-site:')
    ? value.serviceLocation.slice('on-site:'.length)
    : undefined;
  const selectedLocation = selectedLocationUuid
    ? locations.find((location) => location.uuid === selectedLocationUuid) ??
      chosenLocations[selectedLocationUuid] ?? {
        uuid: selectedLocationUuid,
        display: selectedLocationUuid,
      }
    : null;
  const selectedSpecimenLocation = value?.specimenCollectionLocation
    ? specimenLocations.find((location) => location.uuid === value.specimenCollectionLocation) ??
      chosenLocations[value.specimenCollectionLocation] ?? {
        uuid: value.specimenCollectionLocation,
        display: value.specimenCollectionLocation,
      }
    : null;

  if (isPolicyLoading) {
    return <InlineLoading description={t('loadingFulfillmentPolicy', 'Loading service fulfillment policy')} />;
  }
  if (policyError || !policy) {
    return (
      <InlineNotification
        kind="error"
        lowContrast
        hideCloseButton
        title={t('fulfillmentUnavailable', 'This service cannot be ordered')}
        subtitle={t(
          'fulfillmentPolicyUnavailable',
          'Its fulfillment policy is unavailable or invalid. Ask an administrator to configure the service.',
        )}
      />
    );
  }

  const locationKind = value?.fulfillmentDestination === 'internal' ? 'on-site' : externalLocationKind;

  return (
    <section className={styles.container} aria-label={t('serviceFulfillment', 'Service fulfillment')}>
      <h3 className={styles.heading}>{t('serviceFulfillment', 'Service fulfillment')}</h3>
      <Stack gap={5}>
        <Select
          id={`fulfillment-destination-${conceptUuid}`}
          labelText={t('fulfillmentDestination', 'Fulfillment destination')}
          value={value?.fulfillmentDestination ?? ''}
          disabled={policy !== 'internal,external'}
          invalid={validationErrors.includes('fulfillmentDestination')}
          invalidText={t('fulfillmentDestinationRequired', 'Select an allowed fulfillment destination')}
          onChange={(event) => {
            const destination = event.target.value as 'internal' | 'external';
            setExternalLocationKind('off-site');
            onChange(
              destination === 'internal'
                ? { fulfillmentDestination: 'internal', billingResponsibility: 'hospital' }
                : { fulfillmentDestination: 'external' },
            );
          }}
        >
          {policy === 'internal,external' && (
            <SelectItem disabled hidden value="" text={t('selectFulfillmentDestination', 'Select destination')} />
          )}
          {policy.split(',').map((destination) => (
            <SelectItem
              key={destination}
              value={destination}
              text={
                destination === 'internal'
                  ? t('fulfillmentInternal', 'Internal')
                  : t('fulfillmentExternal', 'External')
              }
            />
          ))}
        </Select>

        {value?.fulfillmentDestination === 'external' && (
          <Select
            id={`fulfillment-billing-${conceptUuid}`}
            labelText={t('billingResponsibility', 'Billing responsibility')}
            value={value.billingResponsibility ?? ''}
            invalid={validationErrors.includes('billingResponsibility')}
            invalidText={t('billingResponsibilityRequired', 'Select who pays the external provider')}
            onChange={(event) => {
              const billingResponsibility = event.target.value as ServiceFulfillmentSelection['billingResponsibility'];
              if (billingResponsibility === 'patient-pays-provider') {
                setExternalLocationKind('off-site');
                update({
                  billingResponsibility,
                  operatingOrganization: undefined,
                  serviceLocation: value.serviceLocation?.startsWith('off-site:') ? value.serviceLocation : undefined,
                  specimenCollectionLocation: undefined,
                });
              } else {
                update({ billingResponsibility });
              }
            }}
          >
            <SelectItem disabled hidden value="" text={t('selectBillingResponsibility', 'Select payment route')} />
            <SelectItem value="hospital" text={t('hospitalPaysProvider', 'Hospital pays provider')} />
            <SelectItem
              value="patient-pays-provider"
              text={t('patientPaysProvider', 'Patient pays provider directly')}
            />
          </Select>
        )}

        {supplierRequired && (
          <ComboBox
            id={`fulfillment-supplier-${conceptUuid}`}
            titleText={t('performingSupplier', 'Performing supplier')}
            items={suppliers}
            selectedItem={selectedSupplier}
            itemToString={(item: ErpSupplier) => item?.name ?? ''}
            onInputChange={setSupplierQuery}
            onChange={({ selectedItem }) =>
              update({ operatingOrganization: selectedItem ? String(selectedItem.id) : undefined })
            }
            invalid={validationErrors.includes('operatingOrganization') || Boolean(suppliersError)}
            invalidText={
              suppliersError
                ? t('supplierDirectoryUnavailable', 'Supplier directory is unavailable')
                : t('performingSupplierRequired', 'Select the supplier the hospital will pay')
            }
          />
        )}

        {value?.fulfillmentDestination === 'external' && value.billingResponsibility === 'hospital' && (
          <Select
            id={`fulfillment-location-kind-${conceptUuid}`}
            labelText={t('serviceLocationKind', 'Service location type')}
            value={externalLocationKind}
            onChange={(event) => {
              const nextKind = event.target.value as 'on-site' | 'off-site';
              setExternalLocationKind(nextKind);
              update({ serviceLocation: undefined });
            }}
          >
            <SelectItem value="on-site" text={t('onSite', 'On site')} />
            <SelectItem value="off-site" text={t('offSite', 'Off site')} />
          </Select>
        )}

        {onSiteRequired && (
          <ComboBox
            id={`fulfillment-location-${conceptUuid}`}
            titleText={t('serviceLocation', 'Service location')}
            items={locations}
            selectedItem={selectedLocation}
            itemToString={(item: ServiceLocation) => item?.display ?? item?.name ?? ''}
            onInputChange={setLocationQuery}
            onChange={({ selectedItem }) => {
              rememberLocation(selectedItem);
              update({ serviceLocation: selectedItem ? `on-site:${selectedItem.uuid}` : undefined });
            }}
            invalid={validationErrors.includes('serviceLocation') || Boolean(locationsError)}
            invalidText={
              locationsError
                ? t('locationDirectoryUnavailable', 'Location directory is unavailable')
                : t('serviceLocationRequired', 'Select the service location')
            }
          />
        )}

        {specimenCollectionApplicable && (
          <ComboBox
            id={`fulfillment-specimen-location-${conceptUuid}`}
            titleText={t('specimenCollectionLocationOptional', 'Specimen collection location (optional)')}
            items={specimenLocations}
            selectedItem={selectedSpecimenLocation}
            itemToString={(item: ServiceLocation) => item?.display ?? item?.name ?? ''}
            onInputChange={setSpecimenLocationQuery}
            onChange={({ selectedItem }) => {
              rememberLocation(selectedItem);
              update({ specimenCollectionLocation: selectedItem?.uuid });
            }}
            invalid={Boolean(specimenLocationsError)}
            invalidText={t('locationDirectoryUnavailable', 'Location directory is unavailable')}
          />
        )}

        {value?.fulfillmentDestination === 'external' && locationKind === 'off-site' && (
          <TextInput
            id={`fulfillment-off-site-location-${conceptUuid}`}
            labelText={t('externalServiceLocation', 'External service location')}
            value={value.serviceLocation?.startsWith('off-site:') ? value.serviceLocation.slice(9) : ''}
            invalid={validationErrors.includes('serviceLocation')}
            invalidText={t('externalServiceLocationRequired', 'Enter the external service location without spaces at the ends')}
            onChange={(event) =>
              update({ serviceLocation: event.target.value ? `off-site:${event.target.value}` : undefined })
            }
          />
        )}
      </Stack>
    </section>
  );
}
