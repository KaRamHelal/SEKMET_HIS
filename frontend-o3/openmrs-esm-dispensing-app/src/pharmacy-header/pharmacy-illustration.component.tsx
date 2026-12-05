import React from 'react';
import sekmetPharmacyIcon from '../assets/sekmet_pharmacy_icon.svg';

// The O3 rspack config loads *.svg as asset/source, so the import is SVG markup.
const sekmetPharmacyIconUrl = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(sekmetPharmacyIcon)}`;

const PharmacyIllustration: React.FC = () => {
  return <img src={sekmetPharmacyIconUrl} width="72" height="72" alt="" aria-hidden="true" />;
};

export default PharmacyIllustration;
