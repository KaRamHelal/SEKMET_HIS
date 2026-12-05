import { type FC, useCallback, useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { showModal, navigate } from '@openmrs/esm-framework';

function getUrlWithoutPrefix(url: string) {
  const spaBase = window['getOpenmrsSpaBase']();
  const normalizedBase = spaBase === '/' ? '' : spaBase.replace(/\/$/, '');
  const parsedUrl = new URL(url, window.location.origin);
  const target = `${parsedUrl.pathname}${parsedUrl.search}${parsedUrl.hash}`;

  return normalizedBase && target.startsWith(normalizedBase)
    ? target.slice(normalizedBase.length).replace(/^\//, '')
    : target.replace(/^\//, '');
}

interface BeforeSavePromptProps {
  when: boolean;
  redirect?: string;
}

const BeforeSavePrompt: FC<BeforeSavePromptProps> = ({ when, redirect }) => {
  const { t } = useTranslation();
  const ref = useRef<boolean>(false);
  const [localTarget, setTarget] = useState<string | undefined>();
  const target = localTarget || redirect;
  const cancelUnload = useCallback(
    (e: BeforeUnloadEvent) => {
      const message = t(
        'discardModalBody',
        "The changes you made to this patient's details have not been saved. Discard changes?",
      );
      e.preventDefault();
      e.returnValue = message;
      return message;
    },
    [t],
  );

  const cancelNavigation = useCallback((evt: CustomEvent) => {
    if (!evt.detail.navigationIsCanceled && !ref.current) {
      ref.current = true;
      evt.detail.cancelNavigation();
      const dispose = showModal(
        'cancel-patient-edit-modal',
        {
          onConfirm: () => {
            setTarget(evt.detail.newUrl);
            dispose();
          },
        },
        () => {
          ref.current = false;
        },
      );
    }
  }, []);

  useEffect(() => {
    if (when && typeof target === 'undefined') {
      window.addEventListener('single-spa:before-routing-event', cancelNavigation);
      window.addEventListener('beforeunload', cancelUnload);

      return () => {
        window.removeEventListener('beforeunload', cancelUnload);
        window.removeEventListener('single-spa:before-routing-event', cancelNavigation);
      };
    }
  }, [target, when, cancelUnload, cancelNavigation]);

  useEffect(() => {
    if (typeof target === 'string') {
      navigate({ to: `\${openmrsSpaBase}/${getUrlWithoutPrefix(target)}` });
    }
  }, [target]);

  return null;
};

export default BeforeSavePrompt;
