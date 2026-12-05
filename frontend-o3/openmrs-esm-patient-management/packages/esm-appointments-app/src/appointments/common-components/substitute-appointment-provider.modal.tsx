import React, { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  Button,
  Dropdown,
  InlineLoading,
  InlineNotification,
  ModalBody,
  ModalFooter,
  ModalHeader,
  Stack,
  TextArea,
} from '@carbon/react';
import { getCoreTranslation, showSnackbar } from '@openmrs/esm-framework';
import { useProviders } from '../../hooks/useProviders';
import { useMutateAppointments } from '../../hooks/useMutateAppointments';
import { substituteAppointmentProvider } from '../../patient-appointments/patient-appointments.resource';
import { type Appointment, type Provider } from '../../types';

interface SubstituteAppointmentProviderModalProps {
  appointments: Array<Appointment>;
  closeModal: () => void;
}

const providerLabel = (provider: Provider) => provider.display ?? provider.name ?? provider.uuid;

const SubstituteAppointmentProviderModal: React.FC<SubstituteAppointmentProviderModalProps> = ({
  appointments,
  closeModal,
}) => {
  const { t } = useTranslation();
  const { providers, isLoading } = useProviders();
  const { mutateAppointments } = useMutateAppointments();
  const [sourceProvider, setSourceProvider] = useState<Provider>();
  const [replacementProvider, setReplacementProvider] = useState<Provider>();
  const [reason, setReason] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  const commonSourceProviders = useMemo(() => {
    if (!appointments.length) {
      return [];
    }

    const common = new Map<string, Provider>(
      (appointments[0].providers ?? []).map((provider) => [provider.uuid, provider as Provider] as const),
    );
    appointments.slice(1).forEach((appointment) => {
      const providerUuids = new Set((appointment.providers ?? []).map((provider) => provider.uuid));
      common.forEach((_, uuid) => {
        if (!providerUuids.has(uuid)) {
          common.delete(uuid);
        }
      });
    });
    return [...common.values()];
  }, [appointments]);

  const replacementProviders = providers.filter((provider) => provider.uuid !== sourceProvider?.uuid);
  const trimmedReason = reason.trim();
  const cannotSubmit =
    isSubmitting ||
    !sourceProvider ||
    !replacementProvider ||
    !trimmedReason ||
    trimmedReason.length > 700 ||
    commonSourceProviders.length === 0;

  const submit = async () => {
    if (cannotSubmit || !sourceProvider || !replacementProvider) {
      return;
    }

    setIsSubmitting(true);
    try {
      await substituteAppointmentProvider({
        appointmentUuids: appointments.map((appointment) => appointment.uuid),
        sourceProviderUuid: sourceProvider.uuid,
        replacementProviderUuid: replacementProvider.uuid,
        reason: trimmedReason,
      });
      await mutateAppointments();
      showSnackbar({
        kind: 'success',
        title: t('providerSubstituted', 'Provider substituted'),
        subtitle: t('providerSubstitutedMessage', 'The selected appointments now use the replacement provider.'),
      });
      closeModal();
    } catch (error) {
      showSnackbar({
        kind: 'error',
        title: t('providerSubstitutionFailed', 'Provider substitution failed'),
        subtitle: error instanceof Error ? error.message : t('unexpectedError', 'An unexpected error occurred'),
      });
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <>
      <ModalHeader closeModal={closeModal} title={t('substituteProvider', 'Substitute provider')} />
      <ModalBody>
        <Stack gap={5}>
          <p>
            {t('substituteProviderForSelectedAppointments', 'Change the provider for {{count}} selected appointment(s).', {
              count: appointments.length,
            })}
          </p>
          {commonSourceProviders.length === 0 && (
            <InlineNotification
              hideCloseButton
              kind="warning"
              lowContrast
              title={t(
                'noCommonProviderForSelectedAppointments',
                'The selected appointments do not share an active provider.',
              )}
            />
          )}
          <Dropdown
            id="sourceProvider"
            disabled={commonSourceProviders.length === 0}
            items={commonSourceProviders}
            itemToString={(provider) => (provider ? providerLabel(provider) : '')}
            label={t('chooseSourceProvider', 'Choose current provider')}
            titleText={t('sourceProvider', 'Current provider')}
            onChange={({ selectedItem }) => {
              setSourceProvider(selectedItem);
              setReplacementProvider(undefined);
            }}
          />
          <Dropdown
            id="replacementProvider"
            disabled={isLoading || !sourceProvider}
            items={replacementProviders}
            itemToString={(provider) => (provider ? providerLabel(provider) : '')}
            label={t('chooseReplacementProvider', 'Choose replacement provider')}
            titleText={t('replacementProvider', 'Replacement provider')}
            onChange={({ selectedItem }) => setReplacementProvider(selectedItem)}
          />
          <TextArea
            id="providerSubstitutionReason"
            invalid={reason.length > 700}
            invalidText={t('providerSubstitutionReasonTooLong', 'Reason must not exceed 700 characters')}
            labelText={t('providerSubstitutionReason', 'Reason for substitution')}
            maxCount={700}
            enableCounter
            value={reason}
            onChange={(event) => setReason(event.target.value)}
          />
        </Stack>
      </ModalBody>
      <ModalFooter>
        <Button kind="secondary" onClick={closeModal}>
          {getCoreTranslation('cancel')}
        </Button>
        <Button kind="primary" disabled={cannotSubmit} onClick={submit}>
          {isSubmitting ? <InlineLoading description={t('saving', 'Saving') + '...'} /> : t('saveAndClose', 'Save and close')}
        </Button>
      </ModalFooter>
    </>
  );
};

export default SubstituteAppointmentProviderModal;
