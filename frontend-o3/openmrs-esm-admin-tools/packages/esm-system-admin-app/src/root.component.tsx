import React from 'react';
import { BrowserRouter, Route, Routes } from 'react-router-dom';
import { SystemAdministrationDashboard } from './dashboard/index.component';
import MetadataMappingPage from './metadata-mapping/metadata-mapping.component';

const RootComponent: React.FC = () => {
  return (
    <BrowserRouter basename={`${window.spaBase}/system-administration`}>
      <Routes>
        <Route path="/" element={<SystemAdministrationDashboard />} />
        <Route path="/metadata-mapping" element={<MetadataMappingPage />} />
      </Routes>
    </BrowserRouter>
  );
};

export default RootComponent;
