import React from 'react';
import { HeaderGlobalAction } from '@carbon/react';
import { useTranslation } from 'react-i18next';
import { LocationIcon, navigate, useSession } from '@openmrs/esm-framework';
import { useValidateLocationUuid } from '../login.resource';
import styles from './change-location-link.scss';

const ChangeLocationLink: React.FC = () => {
  const { t } = useTranslation();
  const session = useSession();
  const { defaultLocation } = useValidateLocationUuid(
    session?.sessionLocation?.uuid ?? '',
  );
  const currentLocation = defaultLocation?.[0]?.resource?.name ?? session?.sessionLocation?.display;

  const changeLocation = () => {
    // update=true is passed as a query param for updating the location preference,
    // The location picker won't redirect with default location on finding the update=true param.
    navigate({
      to: `\${openmrsSpaBase}/login/location?returnToUrl=${encodeURIComponent(window.location.pathname)}&update=true`,
    });
  };

  return (
    <HeaderGlobalAction
      aria-label={t('changeLocation', 'Change location')}
      className={styles.changeLocationButton}
      onClick={changeLocation}
    >
      <LocationIcon size={16} />
      <span className={styles.currentLocationText}>{currentLocation}</span>
    </HeaderGlobalAction>
  );
};

export default ChangeLocationLink;
