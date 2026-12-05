import React from 'react';
import { BrowserRouter } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { DashboardExtension } from '@openmrs/esm-framework';

// The home dashboard name `cashier-desk` is the Billing Cashier's default dashboard (HIS-0020 D218).
const CashierDeskDashboardLink: React.FC = () => {
  const { t } = useTranslation();
  return (
    <BrowserRouter>
      <DashboardExtension path="cashier-desk" title={t('cashierDesk', 'Cashier desk')} basePath={window.getOpenmrsSpaBase() + 'home'} />
    </BrowserRouter>
  );
};

export default CashierDeskDashboardLink;
