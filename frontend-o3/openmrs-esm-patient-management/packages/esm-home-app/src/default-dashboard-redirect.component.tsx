import React from 'react';
import { Navigate } from 'react-router-dom';
import useSWRImmutable from 'swr/immutable';
import { fhirBaseUrl, openmrsFetch, useAssignedExtensions, useConfig, useSession } from '@openmrs/esm-framework';
import { type DashboardConfig } from './types/index';
import { type HomeConfig } from './config-schema';

import { DashboardNotFound } from './dashboard-container/dashboard-not-found.component';

// The ward dashboard shows the session location's beds, and the ward app treats a location as a
// ward through emrapi's admission location tag. At any other location (a bedless clinic, the
// pharmacy) it would open empty, so the next role's dashboard applies instead.
const wardDashboardName = 'ward';
const admissionLocationTag = 'Admission Location';

function useSessionLocationIsWard(locationUuid?: string) {
  const url = locationUuid
    ? `${fhirBaseUrl}/Location?_id=${locationUuid}&_tag=${encodeURIComponent(admissionLocationTag)}`
    : null;
  const { data, error, isLoading } = useSWRImmutable<{ data: { entry?: Array<unknown> } }>(url, openmrsFetch);
  return { isWard: Boolean(data?.data?.entry?.length), isLoading: Boolean(url) && isLoading && !error };
}

export function DefaultDashboardRedirect() {
  const assignedExtensions = useAssignedExtensions('homepage-dashboard-slot');
  const { defaultDashboardPerRole } = useConfig<HomeConfig>();
  const session = useSession();
  const roles = session?.user?.roles;
  const { isWard, isLoading } = useSessionLocationIsWard(session?.sessionLocation?.uuid);

  if (isLoading) {
    return null;
  }

  const defaultDashboard =
    roles
      ?.map((role) => defaultDashboardPerRole[role.display])
      .filter((dashboard) => Boolean(dashboard) && (dashboard !== wardDashboardName || isWard))[0] ??
    'service-queues';

  const ungroupedDashboards = assignedExtensions.map((e) => e.meta).filter((e) => Object.keys(e).length) || [];
  const dashboards = ungroupedDashboards as Array<DashboardConfig>;
  const activeDashboard =
    dashboards.find((dashboard) => dashboard.name === defaultDashboard) ??
    dashboards.find((dashboard) => dashboard.name !== wardDashboardName || isWard);

  if (activeDashboard) {
    return <Navigate to={`/home/${activeDashboard.name}`} />;
  }

  return <DashboardNotFound />;
}
