import { useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import { type Location } from '@openmrs/esm-framework';
import { createAndGetWardPatientGrouping } from '../ward-view/ward-view.resource';
import { useAdmissionLocation } from './useAdmissionLocation';
import { useInpatientAdmission } from './useInpatientAdmission';
import { useInpatientRequest } from './useInpatientRequest';
import { useInpatientAdmissionByPatients } from './useInpatientAdmissionByPatients';
import useWardLocation from './useWardLocation';

export function useWardPatientGrouping(locationOverride?: Location) {
  const { t } = useTranslation();
  const admissionLocationResponse = useAdmissionLocation(undefined, locationOverride);
  const inpatientAdmissionAtCurrentLocationResponse = useInpatientAdmission(locationOverride);
  const inpatientRequestResponse = useInpatientRequest(undefined, undefined, locationOverride);
  const { location: currentLocation } = useWardLocation(locationOverride);

  const { data: admissionData } = inpatientAdmissionAtCurrentLocationResponse;
  const { admissionLocation } = admissionLocationResponse;
  const { inpatientRequests: requestData } = inpatientRequestResponse;
  // emrapi can return an authorization exception body with HTTP 200. The
  // pagination hook then yields an undefined row instead of an SWR error.
  const invalidAdmissions = admissionData?.some((item) => !item?.patient?.uuid);
  const invalidRequests = requestData?.some((item) => !item?.patient?.uuid);
  const inpatientAdmissions = invalidAdmissions ? undefined : admissionData;
  const inpatientRequests = invalidRequests ? undefined : requestData;

  // set of patients that are not in current ward, that we still
  // need to fetch info about their current location because they either:
  // - have a pending admission request to the current ward, or
  // - have a bed assignment in current ward but somehow not admitted (edge case)
  const patientsNotInCurrentWard = useMemo(() => {
    if (admissionLocation && inpatientAdmissions && inpatientRequests) {
      const _patientsNotInCurrentWard = new Set<string>();

      for (const bedLayout of admissionLocation.bedLayouts) {
        for (const bedPatient of bedLayout.patients) {
          _patientsNotInCurrentWard.add(bedPatient.uuid);
        }
      }
      for (const inpatientRequest of inpatientRequests) {
        _patientsNotInCurrentWard.add(inpatientRequest.patient.uuid);
      }

      for (const admission of inpatientAdmissions) {
        _patientsNotInCurrentWard.delete(admission.patient.uuid);
      }

      return _patientsNotInCurrentWard;
    } else {
      return null;
    }
  }, [admissionLocation, inpatientAdmissions, inpatientRequests]);

  const inpatientAdmissionsAtOtherLocationsResponse = useInpatientAdmissionByPatients(
    patientsNotInCurrentWard ? Array.from(patientsNotInCurrentWard) : null,
  );
  const { data: otherAdmissionData } = inpatientAdmissionsAtOtherLocationsResponse;
  const invalidOtherAdmissions = otherAdmissionData?.some((item) => !item?.patient?.uuid);
  const inpatientAdmissionsAtOtherLocations = invalidOtherAdmissions ? undefined : otherAdmissionData;

  const groupings = useMemo(() => {
    return {
      ...createAndGetWardPatientGrouping(
        inpatientAdmissions,
        admissionLocation,
        inpatientRequests,
        inpatientAdmissionsAtOtherLocations,
        currentLocation,
      ),
    };
  }, [
    admissionLocation,
    inpatientAdmissions,
    inpatientRequests,
    inpatientAdmissionsAtOtherLocations,
    currentLocation,
  ]) as ReturnType<typeof createAndGetWardPatientGrouping>;
  return {
    ...groupings,
    admissionLocationResponse,
    inpatientAdmissionResponse: {
      ...inpatientAdmissionAtCurrentLocationResponse,
      error:
        inpatientAdmissionAtCurrentLocationResponse.error ||
        ((invalidAdmissions || invalidOtherAdmissions) &&
          new Error(t('wardAccessError', 'The server rejected Ward patient data. Check inpatient access.'))),
    },
    inpatientRequestResponse: {
      ...inpatientRequestResponse,
      inpatientRequests,
      error:
        inpatientRequestResponse.error ||
        (invalidRequests && new Error(t('wardAccessError', 'The server rejected Ward patient data. Check inpatient access.'))),
    },
    isLoading:
      admissionLocationResponse.isLoading ||
      inpatientAdmissionAtCurrentLocationResponse.isLoading ||
      inpatientRequestResponse.isLoading ||
      inpatientAdmissionsAtOtherLocationsResponse.isLoading,
    async mutate() {
      // Run all mutations in parallel and wait for them to complete
      await Promise.all([
        admissionLocationResponse?.mutate?.(),
        inpatientAdmissionAtCurrentLocationResponse?.mutate?.(),
        inpatientRequestResponse?.mutate?.(),
        inpatientAdmissionsAtOtherLocationsResponse?.mutate?.(),
      ]);
    },
  };
}
