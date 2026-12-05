import { type Location, useAppContext, useSession } from '@openmrs/esm-framework';
import { useParams } from 'react-router-dom';
import { type WardViewContext } from '../types';
import useLocation from './useLocation';

export default function useWardLocation(locationOverride?: Location): {
  location: Location;
  isLoadingLocation: boolean;
  errorFetchingLocation: Error | undefined;
  invalidLocation: boolean;
} {
  const { locationUuid: locationUuidFromUrl } = useParams();
  const { sessionLocation } = useSession();
  const { wardLocation } = useAppContext<WardViewContext>('ward-view-context') ?? {};
  const {
    data: locationResponse,
    isLoading: isLoadingLocation,
    error: errorFetchingLocation,
  } = useLocation(locationUuidFromUrl ? locationUuidFromUrl : null);
  const invalidLocation = locationUuidFromUrl && errorFetchingLocation;

  return {
    location: locationUuidFromUrl ? locationResponse?.data : (locationOverride ?? wardLocation ?? sessionLocation),
    isLoadingLocation,
    errorFetchingLocation,
    invalidLocation,
  };
}
