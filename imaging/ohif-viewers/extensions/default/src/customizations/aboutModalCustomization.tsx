import React from 'react';
import { AboutModal } from '@ohif/ui-next';
import detect from 'browser-detect';
import { useTranslation } from 'react-i18next';

function AboutModalDefault() {
  const { t } = useTranslation('AboutModal');
  const { os, version, name } = detect();
  const browser = `${name[0].toUpperCase()}${name.substr(1)} ${version}`;
  const versionNumber = process.env.VERSION_NUMBER || '';
  const commitHash = process.env.COMMIT_HASH || '';

  const [main, beta] = versionNumber.split('-');

  return (
    <AboutModal className="w-[400px]">
      <AboutModal.ProductName>SEKMET Radiology (OHIF Viewer)</AboutModal.ProductName>
      {main && <AboutModal.ProductVersion>{main}</AboutModal.ProductVersion>}
      {beta && <AboutModal.ProductBeta>{beta}</AboutModal.ProductBeta>}
      <AboutModal.Body>
        {commitHash && (
          <AboutModal.DetailItem
            label={t('Commit Hash')}
            value={commitHash}
          />
        )}
        <AboutModal.DetailItem
          label={t('Current Browser & OS')}
          value={`${browser}, ${os}`}
        />
        <AboutModal.SocialItem
          icon="SocialGithub"
          url="OHIF/Viewers"
          text="github.com/OHIF/Viewers"
        />
        <a
          className="text-primary-active py-4 underline"
          href="/legal_sources#radiology-components"
        >
          Legal, versions, licences and sources
        </a>
      </AboutModal.Body>
    </AboutModal>
  );
}

export default {
  'ohif.aboutModal': AboutModalDefault,
};
