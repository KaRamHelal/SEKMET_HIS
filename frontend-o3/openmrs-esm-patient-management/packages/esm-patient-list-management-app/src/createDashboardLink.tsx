import React from 'react';
import { BrowserRouter } from 'react-router-dom';
import { DashboardExtension, UserHasAccess, type DashboardExtensionProps, type IconId } from '@openmrs/esm-framework';

export const createDashboardLink = (config: Omit<DashboardExtensionProps, 'icon'> & { icon?: IconId }) => () => (
  <BrowserRouter>
    <UserHasAccess privilege="View Cohorts In Cohort Module">
      <DashboardExtension path={config.path} title={config.title} basePath={config.basePath} icon={config.icon} />
    </UserHasAccess>
  </BrowserRouter>
);
